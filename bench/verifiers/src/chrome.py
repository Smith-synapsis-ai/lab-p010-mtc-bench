#!/usr/bin/env python3
"""Asks a real Google Chrome whether it accepts the certificate of a server on this machine.

  usage: chrome.py --bin <chrome> --dir <workdir> [--flag <chrome flag>]... --self-check
         chrome.py --bin <chrome> --dir <workdir> [--flag <chrome flag>]... <port> <name> <ca.pem>

Our CA goes into Chrome's enterprise policy CACertificates (/etc/opt/chrome/policies/managed/), the way a company
adds its own CA. Chrome starts headless with an empty profile, maps the names under test to 127.0.0.1 and every
other name to "not found" (so it talks to nobody else), and opens https://<name>:<port>/. Chrome's own answer decides.

Controls, in the same browser process, before the server under test:
  1. a plain ECDSA certificate from a throwaway CA that is in the same policy must be accepted;
  2. the same kind of certificate from a CA that is not in the policy must be refused.
After a success, the same server under a wrong host name must be refused.

Exit codes: 0 Chrome accepted the certificate, 1 Chrome refused it (its net:: error is printed), 77 a control did not
hold, so this set-up says nothing about the certificate (a bench fault, never a Chrome result).
Lines that start with "# " are information. Python standard library only.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import argparse
import base64
import fcntl
import http.server
import json
import os
import re
import select
import shutil
import ssl
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

POLICY = "/etc/opt/chrome/policies/managed/mtc-bench.json"
GOOD, BAD = "control.chrome-bench.test", "untrusted.chrome-bench.test"
DEEP_TEXT = """(() => { const out = []; const walk = (n) => { for (const c of n.childNodes) {
  if (c.nodeType === 3) { const t = c.textContent.trim(); if (t) out.push(t); }
  if (c.nodeType === 1 && !['STYLE', 'SCRIPT', 'TEMPLATE'].includes(c.tagName)) { if (c.shadowRoot) walk(c.shadowRoot); walk(c); } } };
  walk(document); return out.join('\\n'); })()"""


def info(*a):
    print("#", *a, flush=True)


def der_b64(pem_file):
    m = re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END", Path(pem_file).read_text(), re.S)
    return "".join(m[1].split())


def make_controls(d):
    """Two throwaway ECDSA CAs, each with one server certificate. The keys stay in the work folder."""
    if (d / "bad.crt").exists():
        return

    def run(*a):
        subprocess.run(["openssl", *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

    for who, name in (("good", GOOD), ("bad", BAD)):
        ca, leaf = d / f"{who}-ca", d / who
        ec = ["-newkey", "ec", "-pkeyopt", "ec_paramgen_curve:P-256", "-noenc", "-days", "7"]
        run("req", "-x509", *ec, "-keyout", f"{ca}.key", "-out", f"{ca}.crt", "-subj", f"/CN=Throwaway control CA ({who})",
            "-addext", "basicConstraints=critical,CA:TRUE", "-addext", "keyUsage=critical,keyCertSign,cRLSign")
        run("req", "-x509", *ec, "-keyout", f"{leaf}.key", "-out", f"{leaf}.crt", "-subj", f"/CN={name}", "-CA", f"{ca}.crt", "-CAkey", f"{ca}.key",
            "-addext", f"subjectAltName=DNS:{name}", "-addext", "basicConstraints=critical,CA:FALSE",
            "-addext", "extendedKeyUsage=serverAuth")


class Quiet(http.server.BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.send_header("Content-Length", "3")
        self.end_headers()
        self.wfile.write(b"ok\n")

    def log_message(self, *a):
        pass


class Server(http.server.ThreadingHTTPServer):
    def handle_error(self, *a):      # Chrome hangs up on the untrusted one: expected
        pass


def serve(crt, key):
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
    ctx.load_cert_chain(crt, key)
    srv = Server(("127.0.0.1", 0), Quiet)
    srv.socket = ctx.wrap_socket(srv.socket, server_side=True, do_handshake_on_connect=False)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv.server_address[1]


class Chrome:
    """Chrome driven over --remote-debugging-pipe: JSON messages that end with a zero byte, on file descriptors 3 and 4."""

    def __init__(self, binary, flags, hosts, workdir):
        self.profile = Path(tempfile.mkdtemp(prefix="profile-", dir=workdir))
        self.netlog = self.profile / "netlog.json"
        rules = ", ".join([f"MAP {h} 127.0.0.1" for h in hosts] + ["MAP * ~NOTFOUND"])
        cmd = [binary, "--headless=new", "--remote-debugging-pipe", f"--user-data-dir={self.profile}", "--no-first-run",
               "--no-default-browser-check", "--disable-background-networking", "--disable-component-update", "--disable-sync",
               "--password-store=basic", f"--host-resolver-rules={rules}", f"--log-net-log={self.netlog}", *flags, "about:blank"]
        r_in, w_in = os.pipe()
        r_out, w_out = os.pipe()
        hi = [fcntl.fcntl(fd, fcntl.F_DUPFD, 60) for fd in (r_in, w_out)]      # away from 3 and 4
        self.err = open(self.profile / "stderr.log", "wb")
        self.p = subprocess.Popen(["bash", "-c", f'exec "$@" 3<&{hi[0]} 4>&{hi[1]}', "chrome", *cmd], pass_fds=hi,
                                  stdin=subprocess.DEVNULL, stdout=self.err, stderr=self.err)
        for fd in (r_in, w_out, *hi):
            os.close(fd)
        self.w, self.r, self.buf, self.n, self.events, self.session = w_in, r_out, b"", 0, [], None

    def _read(self, deadline):
        while b"\0" not in self.buf:
            left = deadline - time.monotonic()
            if left <= 0 or not select.select([self.r], [], [], left)[0]:
                return None
            data = os.read(self.r, 1 << 16)
            if not data:
                raise RuntimeError("Chrome closed the connection")
            self.buf += data
        msg, self.buf = self.buf.split(b"\0", 1)
        return json.loads(msg)

    def call(self, method, timeout=30, **params):
        self.n += 1
        msg = {"id": self.n, "method": method, "params": params}
        if self.session:
            msg["sessionId"] = self.session
        os.write(self.w, json.dumps(msg).encode() + b"\0")
        deadline = time.monotonic() + timeout
        while True:
            m = self._read(deadline)
            if m is None:
                raise TimeoutError(f"no answer from Chrome to {method} in {timeout} s")
            if m.get("id") == self.n:
                if "error" in m:
                    raise RuntimeError(f"{method}: {m['error']}")
                return m["result"]
            self.events.append(m)

    def pump(self, seconds):
        deadline = time.monotonic() + seconds
        while (m := self._read(deadline)) is not None:
            self.events.append(m)

    def open_tab(self):
        target = self.call("Target.createTarget", url="about:blank")["targetId"]
        self.session = self.call("Target.attachToTarget", targetId=target, flatten=True)["sessionId"]
        for domain in ("Page", "Security", "Runtime"):
            self.call(f"{domain}.enable")

    def visit(self, url):
        """(net error or None, what Chrome says about the connection)"""
        self.events.clear()
        err = self.call("Page.navigate", url=url).get("errorText")
        self.pump(0.7)
        state = {}
        for e in self.events:
            if e.get("method") == "Security.visibleSecurityStateChanged":
                v = e["params"]["visibleSecurityState"]
                if v.get("certificateSecurityState"):
                    state = {"securityState": v["securityState"], **v["certificateSecurityState"]}
        return err, state

    def policy_row(self):
        """What chrome://policy shows for CACertificates."""
        self.call("Page.navigate", url="chrome://policy")
        text = ""
        for _ in range(20):
            self.pump(0.4)
            text = self.call("Runtime.evaluate", expression=DEEP_TEXT, returnByValue=True)["result"].get("value") or ""
            if "CACertificates" in text:
                break
        return text.splitlines()

    def close(self):
        try:
            self.session = None
            self.call("Browser.close", timeout=10)
        except (RuntimeError, TimeoutError, OSError):
            pass
        try:
            self.p.wait(15)
        except subprocess.TimeoutExpired:
            self.p.kill()
        self.err.close()


def verifier_notes(netlog, host):
    """The certificate verifier's own words about <host>, from Chrome's NetLog."""
    try:
        text = netlog.read_text(errors="replace")
        try:
            log = json.loads(text)
        except ValueError:                                  # Chrome was killed before it closed the file
            log = json.loads(text.rstrip().rstrip(",") + "]}")
    except (OSError, ValueError) as e:
        return [f"NetLog not readable: {e!r}"]
    names = {v: k for k, v in log["constants"]["logEventTypes"].items()}
    events = [(names.get(e["type"], "?"), e.get("params") or {}, e["source"]["id"]) for e in log["events"]]
    mine = {s for n, p, s in events if n.startswith("CERT_VERIF") and p.get("host") == host}
    out = []
    for n, p, s in events:
        text = p.get("errors") or p.get("reason") or (p.get("debug") if str(p.get("debug")).startswith("VerifyMTC") else None)
        if s in mine and text and n.startswith(("CERT_VERIFY_PROC", "CERT_MTC")):
            line = f"{n}: " + " / ".join(x.strip() for x in str(text).splitlines() if x.strip())[:600]
            if line not in out:
                out.append(line)
    return out


def describe(state):
    keys = ("securityState", "protocol", "keyExchangeGroup", "cipher", "serverSignatureAlgorithm", "subjectName", "issuer", "certificateNetworkError")
    return ", ".join(f"{k}={state[k]}" for k in keys if state.get(k) not in (None, "")) or "no security state"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--bin", required=True)
    ap.add_argument("--dir", required=True)
    ap.add_argument("--flag", action="append", default=[])
    ap.add_argument("--self-check", action="store_true")
    ap.add_argument("target", nargs="*")
    a = ap.parse_args()
    d = Path(a.dir)
    d.mkdir(parents=True, exist_ok=True)
    make_controls(d)
    port, name, ca = (a.target + [None] * 3)[:3]
    fault = 1 if a.self_check else 77

    policy = {"CACertificates": ([der_b64(ca)] if ca else []) + [der_b64(d / "good-ca.crt")]}
    subprocess.run(["sudo", "mkdir", "-p", os.path.dirname(POLICY)], check=True)
    subprocess.run(["sudo", "tee", POLICY], input=json.dumps(policy).encode(), stdout=subprocess.DEVNULL, check=True)
    subprocess.run(["sudo", "chmod", "644", POLICY], check=True)
    info(f"policy {POLICY}: CACertificates with {len(policy['CACertificates'])} certificate(s)" + (": the CA under test and the throwaway control CA" if ca else ": the throwaway control CA"))

    good, bad = serve(d / "good.crt", d / "good.key"), serve(d / "bad.crt", d / "bad.key")
    c = Chrome(a.bin, a.flag, [GOOD, BAD] + ([name, f"wrong.{name}"] if name else []), d)
    rc = fault
    try:
        c.open_tab()
        info("browser:", c.call("Browser.getVersion")["product"], "flags:", " ".join(a.flag) or "none")
        row = c.policy_row()
        i = next((i for i, x in enumerate(row) if x == "CACertificates"), None)
        info("chrome://policy:", "CACertificates is not listed" if i is None else " | ".join(x[:60] for x in row[i:i + 8]))

        err, state = c.visit(f"https://{GOOD}:{good}/")
        info(f"control, ECDSA certificate, CA in the policy: {err or 'accepted'} ({describe(state)})")
        err2, state2 = c.visit(f"https://{BAD}:{bad}/")
        info(f"control, ECDSA certificate, CA not in the policy: {err2 or 'accepted'} ({describe(state2)})")
        if err or err2 != "net::ERR_CERT_AUTHORITY_INVALID":
            print("bench fault: a control did not hold, so Chrome's answer about the certificate under test was not used")
            return fault
        if a.self_check:
            info("self-check passed")
            return 0

        err, state = c.visit(f"https://{name}:{port}/")
        if err:
            rc = 1
            print(f"{err} {{ navigation failed: {describe(state)} }}", flush=True)
        else:
            print(f"verified: yes ({describe(state)})", flush=True)
            err, _ = c.visit(f"https://wrong.{name}:{port}/")
            info(f"control, same server, wrong host name: {err or 'accepted'}")
            if err != "net::ERR_CERT_COMMON_NAME_INVALID":
                print("bench fault: Chrome was expected to refuse the wrong host name with net::ERR_CERT_COMMON_NAME_INVALID")
                return fault
            rc = 0
        return rc
    except (RuntimeError, TimeoutError, OSError) as e:
        print(f"bench fault: {e}")
        c.err.flush()
        for x in (c.profile / "stderr.log").read_text(errors="replace").splitlines()[-15:]:
            info("chrome:", x)
        return fault
    finally:
        c.close()
        if name:
            for x in verifier_notes(c.netlog, name):
                info("Chrome's NetLog:", x)
        shutil.rmtree(c.profile, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
