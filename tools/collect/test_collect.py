"""Tests for the collect step. Run: python3 -m unittest discover -s tools/collect -p 'test_*.py'

The log lines are copied from real runs (51014978330 and 51022106693).
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import contextlib
import csv
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parent))
import collect as co  # noqa: E402
import errorline as el  # noqa: E402
import facts  # noqa: E402
import readme  # noqa: E402

RUN = "/home/runner/work/lab-p010-mtc-bench/lab-p010-mtc-bench/"
NGINX = f'''+ {RUN}bench/servers/nginx.sh start default 9441
# variant default: distro defaults
2026/12/22 09:31:23 [emerg] 24043#24043: SSL_CTX_use_certificate("{RUN}work/certs/lego.crt") failed (SSL: error:0A00018E:SSL routines::ca md too weak)
'''
CERTBOT = f'''+ {RUN}bench/clients/certbot.sh issue
Saving debug log to {RUN}work/cb/letsencrypt.log
Account registered.
An unexpected error occurred:
Error finalizing order :: invalid public key in CSR: ECDSA curve P-384 not allowed
Ask for help or search for solutions at https://community.letsencrypt.org. See the logfile {RUN}work/cb/letsencrypt.log or re-run Certbot with -v for more details.
'''
LEGO = '''+ lego run
2026-12-22T08:54:17.490597076Z WARN  Calling renewal info endpoint error="acme: error: 404 :: GET :: https://localhost:14443/acme/renewal-info/x :: urn:lego:params:acme:error:unmarshal :: \\nunexpected end of JSON input"
2026-12-22T08:54:17.501897556Z ERROR Error error="renew certificate: acme: error: 404 :: POST :: https://localhost:14443/acme/new-order :: urn:ietf:params:acme:error:malformed :: Could not validate ARI 'replaces' field :: request included `replaces` field, but no current certificate with serial \\"000000000000000000000003000000000001\\" exists"
'''
CURL = "+ curl\n* closing connection #0\ncurl: (60) SSL certificate OpenSSL verify result: unable to get local issuer certificate (20)\nMore details here: https://curl.se/docs/sslcerts.html\n"
GO = "+ goclient\ngo: go1.27.5 | CA certificate added to pool: true\nverified: no: remote error: tls: handshake failure\nhandshake without verification: no: remote error: tls: handshake failure\n"
SCLIENT = ("+ openssl s_client\nConnecting to 127.0.0.1\ndepth=0 \nverify error:num=20:unable to get local issuer certificate\n"
           "40B7E9A05D7F0000:error:0A000086:SSL routines:tls_post_process_server_certificate:certificate verify failed:../ssl/statem/statem_clnt.c:2124:\n")
SSERVER = "+ s_server\nUsing default temp DH parameters\nerror setting certificate\n40A78EC7607F0000:error:0A00018E:SSL routines:SSL_CTX_use_certificate:ca md too weak:../ssl/ssl_rsa.c:252:\n"
TAMPERED = ("+ s_client\n809B374E677F0000:error:030000EA:digital envelope routines:EVP_DigestVerify:provider signature failure:crypto/evp/m_sigver.c:570:ML-DSA-44 digest_verify:\n"
            "Verification error: Merkle Tree Certificate subtree is not trusted\n    Verify return code: 110 (Merkle Tree Certificate subtree is not trusted)\n")


class ErrorLine(unittest.TestCase):
    def check(self, log, line, core, slug):
        got = el.pick(log)
        self.assertEqual(got, line)
        self.assertEqual(el.core(got), core)
        self.assertEqual(el.slug(core), slug)

    def test_nginx(self):
        self.check(NGINX, '[emerg] SSL_CTX_use_certificate("work/certs/lego.crt") failed (SSL: error:0A00018E:SSL routines::ca md too weak)', "ca md too weak", "ca-md-too-weak")

    def test_s_server_gives_the_same_slug(self):
        self.check(SSERVER, "error:0A00018E:SSL routines:SSL_CTX_use_certificate:ca md too weak:../ssl/ssl_rsa.c:252:", "ca md too weak", "ca-md-too-weak")

    def test_certbot(self):
        self.check(CERTBOT, "Error finalizing order :: invalid public key in CSR: ECDSA curve P-384 not allowed", "ECDSA curve P-384 not allowed", "ecdsa-curve-p-384-not-allowed")
        self.check("+ x\nRequesting a certificate\nfailed to parse fullchain into cert and chain: less than 2 certificates in chain\n",
                   "failed to parse fullchain into cert and chain: less than 2 certificates in chain", "less than 2 certificates in chain", "less-than-2-certificates-in-chain")

    def test_lego_takes_the_fatal_line_not_the_warning(self):
        line = el.pick(LEGO)
        self.assertTrue(line.startswith("ERROR Error error="))
        self.assertEqual(el.core(line), "Could not validate ARI 'replaces' field")
        self.assertEqual(el.slug(el.core(line)), "could-not-validate-ari-replaces-field")

    def test_tls_clients(self):
        self.check(CURL, "curl: (60) SSL certificate OpenSSL verify result: unable to get local issuer certificate (20)", "unable to get local issuer certificate", "unable-to-get-local-issuer-certificate")
        self.check(SCLIENT, "verify error:num=20:unable to get local issuer certificate", "unable to get local issuer certificate", "unable-to-get-local-issuer-certificate")
        self.check(GO, "verified: no: remote error: tls: handshake failure", "tls: handshake failure", "tls-handshake-failure")
        self.check(TAMPERED, "Verification error: Merkle Tree Certificate subtree is not trusted", "Merkle Tree Certificate subtree is not trusted", "merkle-tree-certificate-subtree-is-not-trusted")

    def test_apache_haproxy_python_node(self):
        self.assertEqual(el.core(el.pick("[Tue Dec 22 09:31:23.123456 2026] [ssl:emerg] [pid 11:tid 12] AH02562: Failed to configure certificate localhost:443:0 (with chain), check /x\n"
                                         "[Tue Dec 22 09:31:23.123456 2026] [ssl:emerg] [pid 11:tid 12] SSL Library Error: error:0A00018E:SSL routines::ca md too weak\n")), "ca md too weak")
        self.assertIn("ca md too weak", el.pick("[ALERT]    (1234) : config : parsing [/tmp/tmp.abc/h.cfg:9] : 'bind :9446' : unable to load certificate: ca md too weak.\n"))
        self.assertEqual(el.core(el.pick("Traceback (most recent call last):\n  File \"x.py\", line 3\nssl.SSLCertVerificationError: [SSL: CERTIFICATE_VERIFY_FAILED] certificate verify failed: unable to get local issuer certificate (_ssl.c:1081)\n")),
                         "unable to get local issuer certificate")
        self.assertEqual(el.pick("Error: self-signed certificate\n    at TLSSocket.x (node:_tls_wrap:1)\n"), "Error: self-signed certificate")

    def test_boringssl_prints_small_letters_in_the_code(self):
        self.assertEqual(el.core(el.pick("94039852176080:error:1000007d:SSL routines:OPENSSL_internal:CERTIFICATE_VERIFY_FAILED:/x/ssl/handshake.cc:319:\n")), "CERTIFICATE_VERIFY_FAILED")

    def test_problem_document_over_several_lines(self):
        log = '+ x\n  + ERROR: An error occurred while sending post-request to https://localhost:14443/acme/finalize/6/7 (Status 400)\n{\n  "type": "urn:ietf:params:acme:error:badCSR",\n  "detail": "Error finalizing order :: invalid public key in CSR: ECDSA curve P-384 not allowed",\n  "status": 400\n}\n'
        self.assertEqual(el.core(el.pick(log)), "ECDSA curve P-384 not allowed")
        self.assertEqual(el.core('"detail": "Error finalizing order :: invalid public key in CSR: key size not supported: 2048",'), "key size not supported: 2048")

    def test_json_log_lines(self):
        info = '{"level":"info","msg":"creating new account","error":"open x: no such file or directory"}\n'
        retry = '{"level":"error","logger":"tls.obtain","msg":"will retry","error":"[a.com] Obtain: attempt 1: HTTP 400 urn:ietf:params:acme:error:badCSR - Error finalizing order :: invalid public key in CSR: ECDSA curve P-256 not allowed (ca=https://localhost:14443/directory)","attempt":1}\n'
        self.assertEqual(el.core(el.pick(info + retry)), "ECDSA curve P-256 not allowed")
        self.assertEqual(el.core(el.pick(info + '{"level":"error","msg":"loading: provisioning automation policy 0: unrecognized key type: mldsa44"}\n')), "unrecognized key type: mldsa44")

    def test_go_rustls_node_powershell(self):
        self.assertEqual(el.core('verified: no: tls: failed to verify certificate: x509: certificate signed by unknown authority (possibly because of "x509: cannot verify signature: algorithm unimplemented" while trying to verify candidate authority certificate "serial:58")'),
                         "certificate signed by unknown authority")
        self.assertEqual(el.core(el.pick("xh: error: error sending request for url (https://a:1/)\n\nCaused by:\n    0: client error (Connect)\n    1: invalid peer certificate: UnsupportedSignatureAlgorithmContext { signature_algorithm_id: [6, 8] }\n")),
                         "invalid peer certificate: UnsupportedSignatureAlgorithmContext")
        self.assertEqual(el.core("Error [UNABLE_TO_VERIFY_LEAF_SIGNATURE]: unable to verify the first certificate; if the root CA is installed locally, try running Node.js with --use-system-ca"), "unable to verify the first certificate")
        self.assertEqual(el.core('ERROR: Exception calling "GetPublicKey" with "0" argument(s): "algorithm identifier in public key not recognised: 2.16.840.1.101.3.4.3.17"'),
                         "algorithm identifier in public key not recognised: 2.16.840.1.101.3.4.3.17")
        self.assertEqual(el.slug("Fetching http://a.com/.well-known/acme-challenge/F2RW: Connection refused"), "fetching-connection-refused")

    def test_never_invents_text(self):
        for log in (NGINX, CERTBOT, LEGO, CURL, GO, SCLIENT, SSERVER, TAMPERED):
            line = el.pick(log)
            self.assertIn(el.core(line), line)
            squeezed = " ".join(log.split())
            for word in line.split():
                self.assertIn(word.replace('("work/', '("' + RUN + "work/"), squeezed)

    def test_the_address_of_one_order_is_not_in_the_heading(self):
        line = 'getssl: ERROR curl "Link,https://localhost:14443/order/%s" failed with 3 and returned ""'
        slugs = set()
        for order in ("e436b4fe1375235ff9808a9787902ebe", "0e8bc18ef776968f51240129dca62e6c"):
            got = el.pick("+ x\n" + line % order + "\n")
            self.assertEqual(got, line % order)                                     # the exact text stays exact
            self.assertEqual(el.core(got), 'ERROR curl "Link,https://..." failed with 3 and returned')
            slugs.add(el.slug(el.core(got)))
        self.assertEqual(slugs, {"error-curl-link-failed-with-3-and-returned"})     # the address of the page did not change
        self.assertEqual(el.core("Error: cannot fetch https://a.com/order/0123456789abcdef0123: Connection refused by the server"), "Connection refused by the server")
        self.assertEqual(el.core("Fetching of https://a.com/order/0123456789abcdef0123, failed"), "Fetching of https://..., failed")
        self.assertEqual(el.core("cannot reach https://localhost:14443/directory at all"), "cannot reach https://localhost:14443/directory at all")

    def test_nothing_to_quote(self):
        self.assertIsNone(el.pick("+ cmd\nall quiet\n"))
        self.assertIsNone(el.pick(""))
        self.assertEqual(el.core(None), "")

    def test_a_command_line_is_never_the_error(self):
        self.assertIsNone(el.pick("+ tool --on-error failed\n+ openssl error: x\n"))

    def test_keys_and_certificates_are_removed(self):
        for kind in ("CERTIFICATE", "PRIVATE KEY", "EC PRIVATE KEY"):
            text = el.clean(f"a\n-----BEGIN {kind}-----\nSECRET\n-----END {kind}-----\nb")
            self.assertNotIn("SECRET", text)
            self.assertTrue(text.startswith("a\n") and text.endswith("\nb"))
        self.assertNotIn("SECRET", el.clean("-----BEGIN PRIVATE KEY-----\nSECRET"))      # cut off in the middle

    def test_session_secrets_are_removed(self):
        text = el.clean("Protocol  : TLSv1.2\n    Master-Key: 617231EE\n    TLS session ticket:\n    0000 - b3 d7 83 9e 62 03 9d ff-cb ea b4 90 7c 16 b0 a9   ....b\n    Start Time: 1\n")
        self.assertEqual(text, "Protocol  : TLSv1.2\n    Start Time: 1\n")

    def test_slug_ignores_what_changes_each_run(self):
        self.assertEqual(el.slug("no order for lego-boulder-bench.com 000000000000000000000003000000000001"), "no-order-for")
        self.assertNotIn("/", el.slug("../../etc/passwd"))


class Collect(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.dir = Path(t.name)
        self.n, self.url = 0, "https://github.com/x/y/actions/runs/1"

    def run_once(self, runs, day="2026-12-22", read=None):
        """runs: {ca: [(record, log)]}. Returns the matrix."""
        self.n += 1
        art = self.dir / f"art{self.n}"
        for ca, items in runs.items():
            d = art / f"results-{ca}"
            d.mkdir(parents=True)
            with (d / "results.jsonl").open("w") as fh:
                for i, (r, log) in enumerate(items):
                    r = {"ca": ca, **r}
                    if log is not None:
                        r["log"] = f"{i}.log"
                        (d / f"{i}.log").write_text(log)
                    fh.write(json.dumps(r) + "\n")
        with contextlib.redirect_stderr(io.StringIO()) as self.err:
            return co.collect(art, self.dir / "data", self.url, f"{day}T09:00:00Z", read)

    def data(self, name):
        return json.loads((self.dir / "data" / name).read_text())

    def history(self):
        return list(csv.DictReader(io.StringIO((self.dir / "data" / "history.csv").read_text())))

    @staticmethod
    def client(cid="certbot", code=1, log=CERTBOT, step="issue"):
        return {"kind": "client", "id": cid, "step": step, "exit": code, "secs": 3}, log

    @staticmethod
    def server(code=1, variant="default", log=NGINX):
        return {"kind": "server", "id": "nginx", "variant": variant, "step": "start", "exit": code, "secs": 1}, log

    @staticmethod
    def verifier(cid="curl", code=60, log=CURL):
        return {"kind": "verifier", "id": cid, "server": "nginx", "variant": "seclevel0", "step": "verify", "exit": code}, log

    @staticmethod
    def cell(matrix, kind, cid, ca, key):
        return next(c for c in matrix["components"] if (c["kind"], c["id"]) == (kind, cid))["cells"][ca][key]

    def test_outcomes(self):
        self.assertEqual([co.outcome(x) for x in (0, 1, 60, 77, 124)], ["pass", "fail", "fail", "n/a", "timeout"])

    def test_first_run_writes_everything(self):
        m = self.run_once({"boulder": [self.client(), self.server(), self.server(0, "seclevel0", "+ x\n"), self.verifier(), ({"kind": "version", "of": "client", "id": "certbot", "version": "5.12.1"}, None),
                                       ({"kind": "meta", "of": "client", "id": "certbot", "meta": {"name": "Certbot", "homepage": "https://certbot.eff.org/", "kind": "client"}}, None)]})
        c = self.cell(m, "client", "certbot", "boulder", "issue")
        self.assertEqual((c["outcome"], c["error_slug"], c["since"]), ("fail", "ecdsa-curve-p-384-not-allowed", "2026-12-22"))
        self.assertEqual(self.cell(m, "verifier", "curl", "boulder", "nginx/seclevel0")["outcome"], "fail")
        self.assertEqual(len(self.data("results.json")["records"]), 6)
        self.assertEqual({x["type"] for x in self.data("changes.json")}, {"first"})
        self.assertEqual(set(self.data("errors.json")), {"ecdsa-curve-p-384-not-allowed", "ca-md-too-weak", "unable-to-get-local-issuer-certificate"})
        rows = self.history()
        self.assertEqual(len(rows), 4)
        self.assertEqual(rows[0]["version"], "5.12.1")
        self.assertEqual(self.data("matrix.json")["components"][0]["name"], "Certbot")
        self.assertNotIn("/home/runner", (self.dir / "data" / "results.json").read_text())

    def test_same_id_as_server_and_verifier(self):
        items = [({"kind": "server", "id": "openssl", "variant": "default", "step": "start", "exit": 0}, "+ x\n"), ({"kind": "verifier", "id": "openssl", "server": "openssl", "variant": "default", "step": "verify", "exit": 0}, "+ x\n")]
        for kind in ("server", "verifier"):
            items += [({"kind": "version", "of": kind, "id": "openssl", "version": f"1 {kind}"}, None), ({"kind": "meta", "of": kind, "id": "openssl", "meta": {"name": f"N {kind}", "kind": kind}}, None)]
        m = self.run_once({"boulder": items})
        self.assertEqual([(c["kind"], c["name"], c["versions"]["boulder"]) for c in m["components"]], [("server", "N server", "1 server"), ("verifier", "N verifier", "1 verifier")])

    def test_flip_keeps_the_error_and_reports_the_change(self):
        self.run_once({"boulder": [self.client()]})
        m = self.run_once({"boulder": [self.client(code=0, log="+ x\nok\n")]}, "2026-12-23")
        ch = self.data("changes.json")
        self.assertEqual((ch[0]["type"], ch[0]["from"], ch[0]["to"], ch[0]["date"]), ("flip", "fail", "pass", "2026-12-23"))
        self.assertEqual(ch[1]["type"], "first")
        e = self.data("errors.json")["ecdsa-curve-p-384-not-allowed"]
        self.assertEqual((e["first_seen"], e["last_seen"]), ("2026-12-22", "2026-12-22"))
        self.assertEqual(self.cell(m, "client", "certbot", "boulder", "issue")["since"], "2026-12-23")

    def test_no_change_no_entry(self):
        self.run_once({"boulder": [self.client()]})
        m = self.run_once({"boulder": [self.client()]}, "2026-12-23")
        self.assertEqual(len(self.data("changes.json")), 1)
        self.assertEqual(self.cell(m, "client", "certbot", "boulder", "issue")["since"], "2026-12-22")
        self.assertEqual(self.data("errors.json")["ecdsa-curve-p-384-not-allowed"]["last_seen"], "2026-12-23")

    def test_history_grows_by_run(self):
        self.run_once({"boulder": [self.client()]})
        self.run_once({"boulder": [self.client()]})                    # the same run again
        self.assertEqual(len(self.history()), 1)
        self.url = "https://github.com/x/y/actions/runs/2"
        self.run_once({"boulder": [self.client()]}, "2026-12-23")
        self.assertEqual([r["run"] for r in self.history()], ["1", "2"])

    def test_new_version_and_new_error_are_changes(self):
        ver = lambda v: ({"kind": "version", "of": "client", "id": "certbot", "version": v}, None)
        self.run_once({"boulder": [self.client(), ver("1")]})
        self.run_once({"boulder": [self.client(), ver("2")]}, "2026-12-23")
        self.assertEqual(self.data("changes.json")[0]["type"], "version")
        self.run_once({"boulder": [self.client(log="+ x\nError: something else broke\n"), ver("2")]}, "2026-12-24")
        self.assertEqual(self.data("changes.json")[0]["type"], "error")

    def test_failed_install_is_not_a_result(self):
        self.run_once({"boulder": [self.client(), self.server()]})
        m = self.run_once({"boulder": [({"kind": "install", "of": "client", "id": "certbot", "exit": 1}, "+ x\nno network\n"), self.server()]}, "2026-12-23")
        c = self.cell(m, "client", "certbot", "boulder", "issue")
        self.assertTrue(c["stale"])
        self.assertEqual(c["tested"], "2026-12-22")
        self.assertIn("could not be installed", m["warnings"][0])
        self.assertEqual(len(self.data("changes.json")), 2)
        self.assertEqual(self.data("errors.json")["ecdsa-curve-p-384-not-allowed"]["last_seen"], "2026-12-22")

    def test_install_that_does_not_apply_is_no_warning(self):
        m = self.run_once({"boulder": [({"kind": "install", "of": "scenario", "id": "landmark", "exit": 77}, "+ x\ncactus only\n"), self.server()]})
        self.assertEqual((m["warnings"], [c["id"] for c in m["components"]]), ([], ["nginx"]))

    def test_missing_ca_keeps_old_cells(self):
        self.run_once({"boulder": [self.client()], "cactus": [self.client()]})
        m = self.run_once({"cactus": [self.client()], "boulder": [({"kind": "ca", "id": "boulder", "step": "start", "exit": 1}, "+ x\nboom\n")]}, "2026-12-23")
        self.assertTrue(self.cell(m, "client", "certbot", "boulder", "issue")["stale"])
        self.assertNotIn("stale", self.cell(m, "client", "certbot", "cactus", "issue"))
        self.assertTrue(any("did not start" in w for w in m["warnings"]))

    def test_nothing_usable_writes_nothing(self):
        with self.assertRaises(SystemExit):
            self.run_once({"boulder": [({"kind": "ca", "id": "boulder", "step": "start", "exit": 1}, "+ x\n")]})
        self.assertFalse((self.dir / "data").exists())

    def test_control_that_passes_drops_verifier_results(self):
        control = lambda code: ({"kind": "control", "id": "tampered", "expect": "fail", "step": "verify", "exit": code}, TAMPERED)
        m = self.run_once({"boulder": [self.client(), self.verifier(code=0, log="+ x\n"), control(1)]})
        self.assertEqual(self.cell(m, "verifier", "curl", "boulder", "nginx/seclevel0")["outcome"], "pass")
        self.assertEqual(m["warnings"], [])
        m = self.run_once({"boulder": [self.client(), self.verifier(code=1), control(0)]}, "2026-12-23")
        c = self.cell(m, "verifier", "curl", "boulder", "nginx/seclevel0")
        self.assertEqual((c["outcome"], c["stale"]), ("pass", True))
        self.assertIn("control not met", m["warnings"][0])

    def test_a_certificate_that_is_not_an_mtc(self):
        m = self.run_once({"boulder": [self.client("a", 0, "+ x\n"), self.client("b", 0, "+ x\n"), ({"kind": "cert", "id": "a", "step": "issue", "sig_alg": "sha256WithRSAEncryption"}, None),
                                       ({"kind": "cert", "id": "b", "step": "issue", "new": "yes", "sig_alg": "1.3.6.1.5.5.7.6.67"}, None), ({"kind": "cert", "id": "b", "ref": "yes", "sig_alg": "1.3.6.1.5.5.7.6.67"}, None),
                                       self.client("b", 0, "+ x\n", "renew"), ({"kind": "cert", "id": "b", "step": "renew", "new": "no", "sig_alg": "1.3.6.1.5.5.7.6.67"}, None), self.client("c", 0, "+ x\n")]})
        a, b, c = m["components"]
        self.assertEqual([facts.overall(x) for x in (a, b, c)], ["no", "yes", "no"])
        self.assertEqual(facts.result(b["cells"]["boulder"]["renew"]), "same-cert")
        self.assertEqual(facts.result(c["cells"]["boulder"]["issue"]), "no-cert")
        self.assertIn("kept the old certificate", readme.block(m))
        self.assertEqual([r["outcome"] for r in self.history()], ["not-mtc", "pass", "same-cert", "no-cert"])
        self.assertIn("not an MTC", readme.block(m))

    def test_hostile_records(self):
        m = self.run_once({"boulder": [self.client("../../x<script>", 1, "+ x\nError: <script>alert(1)</script> | [a](b)\n"), ({"kind": "client", "id": "ok", "step": "issue", "exit": 0, }, None)]})
        self.assertEqual({c["id"] for c in m["components"]}, {"x-script", "ok"})
        self.assertNotIn("<script>", readme.block(m).replace("`", "").replace("<script>alert(1)</script>", ""))

    def test_only_mtc_or_ecdsa_counts_as_the_certificate_sent(self):
        s = lambda step, **k: ({"kind": "scenario", "id": "x", "step": step, "exit": 0, **k}, "+ x\nok\n")
        m = self.run_once({"boulder": [s("a", served="MTC"), s("b", served="66:0C:60"), s("c", served="unknown"), s("d"), s("e")]})
        cells = m["components"][0]["cells"]["boulder"]
        self.assertEqual([k for k in cells if "served" in cells[k]], ["a"])
        self.assertIn("5 of 5 checks passed", self.data("changes.json")[0]["text"])

    def test_words_of_our_own_script_are_not_an_error_line(self):
        m = self.run_once({"boulder": [self.client("a", 1, "+ x\nRESP 200\nbench: the client got a certificate, but not a Merkle Tree Certificate (signature algorithm: sha256WithRSAEncryption)\n")]})
        c = m["components"][0]["cells"]["boulder"]["issue"]
        self.assertEqual((c["got"], c.get("error"), facts.status(m["components"][0], "boulder")), ("not-mtc", None, "no"))
        self.assertIn("sha256WithRSAEncryption", c["note"])

    def test_a_check_that_must_fail(self):
        s = lambda step, code: ({"kind": "scenario", "id": "landmark", "step": step, "expect": "fail", "exit": code}, CURL)
        m = self.run_once({"cactus": [s("a", 1), s("b", 0)]})
        cells = m["components"][0]["cells"]["cactus"]
        self.assertEqual((cells["a"]["outcome"], cells["b"]["outcome"]), ("pass", "fail"))
        self.assertIn("must fail, and it did", cells["a"]["note"])
        self.assertEqual(self.data("errors.json"), {})

    def test_readme_block_is_replaced_and_repeatable(self):
        f = self.dir / "README.md"
        f.write_text("top\n<!-- matrix:start -->\nold\n<!-- matrix:end -->\nend\n")
        self.run_once({"boulder": [self.client(), self.server(), self.server(0, "seclevel0", "+ x\n"), self.verifier()]}, read=f)
        one = f.read_text()
        self.assertTrue(one.startswith("top\n") and one.endswith("end\n") and "old" not in one)
        self.assertIn("ECDSA curve P-384 not allowed", one)
        self.assertIn("0 of 1 servers", one.replace("server:", "servers:"))
        readme.update(f, self.data("matrix.json"))
        self.assertEqual(f.read_text(), one)
        g = self.dir / "none.md"
        g.write_text("no markers")
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertFalse(readme.update(g, self.data("matrix.json")))


class Facts(unittest.TestCase):
    def comp(self, kind, cells):
        return {"kind": kind, "id": "x", "name": "X", "cells": {"boulder": {k: {"outcome": v} for k, v in cells.items()}}}

    def test_status(self):
        s = lambda kind, **c: facts.status(self.comp(kind, {k.replace("_", "-"): v for k, v in c.items()}), "boulder")
        self.assertEqual(s("client", issue="pass", renew="fail"), "yes")
        self.assertEqual(s("client", issue="fail", issue_own_csr="pass"), "other")
        self.assertEqual(s("client", issue="fail", renew="n/a"), "no")
        self.assertEqual(s("client", issue="n/a", issue_own_csr="pass", renew="n/a"), "yes")       # it makes no key for an MTC: the CSR is its normal way
        self.assertEqual(s("client", issue="n/a", issue_own_csr="fail"), "no")
        self.assertEqual(s("server", default="fail", seclevel0="pass"), "other")
        self.assertEqual(s("server", default="n/a"), "n/a")
        self.assertEqual(s("verifier", a="pass", b="fail"), "other")
        self.assertIsNone(facts.status(self.comp("client", {}), "cactus"))


if __name__ == "__main__":
    unittest.main()
