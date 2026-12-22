"""Move the clock of this (throwaway) machine day by day and watch when each ACME client renews.

usage: run.py <last day> [comma-separated days instead of every day]
Day 0: every row of combos.py gets a certificate from the local CA (ca64.sh). Then, for each day, the machine's clock is set
to "day 0 + N days + 3 hours" and every row runs its normal renew command once. The certificate files, not the clients'
messages, say who renewed. Writes $RESULTS/rows.json, $RESULTS/controls.json and one log per row.
"""
import base64
import concurrent.futures as cf
import glob
import json
import os
import re
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import combos  # noqa: E402

W, RESULTS = os.environ["WORK"], os.environ["RESULTS"]
SUFFIX, DIR = "boulder-bench.com", "https://localhost:14443/directory"
LIFETIME = int(os.environ.get("LIFETIME_DAYS", "64"))
DAY = 86400
os.environ["REQUESTS_CA_BUNDLE"] = "/etc/ssl/certs/ca-certificates.crt"   # Certbot from PyPI brings its own list of CAs
OFFSET = 3 * 3600   # the daily job runs 3 hours after the time of day of the first issue


def domain(r):
    return f"r64-{r['id']}-{SUFFIX}"   # each row has its own registered domain


def fill(text, r):
    names = {"H": f"{W}/c/{r['id']}", "D": domain(r), "DIR": DIR, "WR": f"{W}/webroot", "W": W}
    return re.sub(r"\{(H|DIR|D|WR|W)\}", lambda m: names[m.group(1)], text)


def command(text, r):   # combos.py doubles the braces that belong to awk or dpkg-query
    return fill(text, r).replace("{{", "{").replace("}}", "}")


def shell(r, cmd):
    return ["bash", "-c", cmd] if r["where"] == "vm" else ["docker", "exec", r["where"], "bash", "-c", cmd]


def log(r, text):
    with open(f"{RESULTS}/row--{r['id']}.log", "a", encoding="utf-8") as f:
        f.write(text if text.endswith("\n") else text + "\n")


def run(r, cmd, title):
    t = time.time()
    try:
        p = subprocess.run(shell(r, f"cd {W}/c/{r['id']} && {cmd}"), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT, timeout=240, env={**os.environ, "HOME": f"{W}/c/{r['id']}"})
        out, rc = p.stdout.decode("utf-8", "replace"), p.returncode
    except subprocess.TimeoutExpired as e:
        out, rc = (e.stdout or b"").decode("utf-8", "replace"), 124
    log(r, f"\n===== {title} | clock {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(t))} | exit {rc}\n+ {cmd}\n{out}")
    return rc, out


def cert(r):
    """serial, notBefore, notAfter (epoch) of the row's current certificate, or None"""
    files = sorted(glob.glob(fill(r["cert"], r)))
    if not files:
        return None
    raw = open(files[0], "rb").read()
    if files[0].endswith("acme.json"):   # Traefik
        try:
            certs = (json.loads(raw).get("le") or {}).get("Certificates") or []
        except ValueError:
            return None
        if not certs:
            return None
        raw = base64.b64decode(certs[0]["certificate"])
    p = subprocess.run(["openssl", "x509", "-noout", "-serial", "-dates"], input=raw, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    m = re.search(r"serial=(\w+)\s+notBefore=(.+?)\s+notAfter=(.+)", p.stdout.decode())
    if not m:
        return None
    when = [int(time.mktime(time.strptime(x.strip(), "%b %d %H:%M:%S %Y GMT")) - time.timezone) for x in m.groups()[1:]]
    return {"serial": m.group(1).lower().lstrip("0"), "not_before": when[0], "not_after": when[1]}


def daemon_day(r, title, seconds):
    """Start the server, wait until its certificate changed (or the time is up), stop it."""
    before, t = cert(r), time.time()
    cmd = fill(r["daemon"], r)
    out = open(f"{W}/c/{r['id']}/daemon.log", "wb")
    p = subprocess.Popen(shell(r, f"cd {W}/c/{r['id']} && exec {cmd}"), stdin=subprocess.DEVNULL, stdout=out,
                         stderr=subprocess.STDOUT, env={**os.environ, "HOME": f"{W}/c/{r['id']}"})
    for _ in range(seconds):
        time.sleep(1)
        now = cert(r)
        if now and (not before or now["serial"] != before["serial"]):
            time.sleep(2)
            break
    alive = p.poll() is None
    subprocess.run(["pkill", "-TERM", "-f", f"^[^ ]*(caddy|traefik) .*/c/{r['id']}/"])
    try:
        p.wait(15)
    except subprocess.TimeoutExpired:
        subprocess.run(["pkill", "-KILL", "-f", f"/c/{r['id']}/"])
        p.wait()
    out.close()
    text = open(f"{W}/c/{r['id']}/daemon.log", encoding="utf-8", errors="replace").read()
    log(r, f"\n===== {title} | clock {time.strftime('%Y-%m-%d %H:%M:%S UTC', time.gmtime(t))} | "
           f"{'running until stopped' if alive else 'ended by itself, exit ' + str(p.returncode)}\n+ {cmd}\n{text}")
    return 0 if alive else 1


def step(r, day):
    old, t = cert(r), time.time()
    title = f"day {day}"
    if r.get("daemon"):
        rc = daemon_day(r, title, 90 if day == 0 else 14)
    else:
        rc, _ = run(r, command(r["issue"] if day == 0 else r["renew"], r), title)
    new = cert(r)
    changed = bool(new) and (not old or new["serial"] != old["serial"])
    if day == 0:
        log(r, f"----- certificate: {json.dumps(new)}")
        return {"day": 0, "exit": rc, "cert": new}
    left = round((old["not_after"] - t) / DAY, 2)
    log(r, f"----- day {day}: {left} days left before this run; {'RENEWED ' + json.dumps(new) if changed else 'same certificate'}")
    return {"day": day, "exit": rc, "renewed": changed, "days_left": left, "at": round(t), "cert": new if changed else None}


def set_clock(epoch):
    subprocess.run(["date", "-u", "-s", f"@{int(epoch)}"], check=True, stdout=subprocess.DEVNULL)


def ari_requests():
    """serial -> list of times (epoch) at which a client asked the CA's renewalInfo for that certificate"""
    seen = {}
    for line in open(f"{RESULTS}/acme-access.log", encoding="utf-8", errors="replace"):
        msec, status, request, agent = line.rstrip("\n").split("|", 3)
        m = re.search(r"/renewal-info/[\w-]+\.([\w-]+)$", request)
        if m:
            raw = base64.urlsafe_b64decode(m.group(1) + "=" * (-len(m.group(1)) % 4))
            seen.setdefault(raw.hex().lstrip("0"), []).append((float(msec), status, agent))
    return seen


def main():
    last = int(sys.argv[1])
    days = [int(x) for x in sys.argv[2].split(",") if x] if len(sys.argv) > 2 and sys.argv[2] else list(range(1, last + 1))
    rows = combos.ROWS
    for r in rows:
        os.makedirs(f"{W}/c/{r['id']}", exist_ok=True)
        for name, text in r.get("files", {}).items():
            open(f"{W}/c/{r['id']}/{name}", "w", encoding="utf-8").write(fill(text, r))
        r["version_seen"] = run(r, command(r["version"], r), "version")[1].strip().split("\n")[-1]
        print(f"{r['id']:<24}{r['version_seen']}")
    pool = cf.ThreadPoolExecutor(10)
    history = {r["id"]: [] for r in rows}

    for r, h in zip(rows, pool.map(lambda r: step(r, 0), rows)):
        history[r["id"]].append(h)
        c = h["cert"]
        print(f"day 0  {r['id']:<24} exit {h['exit']}  " + (f"{(c['not_after'] - c['not_before'] + 1) / DAY:.3f} days" if c else "NO CERTIFICATE"))
    active = [r for r in rows if history[r["id"]][0]["cert"]]
    t0 = time.time()
    mono0 = time.monotonic()
    for day in days:
        set_clock(t0 + day * DAY + OFFSET)
        done = list(pool.map(lambda r: step(r, day), active))
        for r, h in zip(active, done):
            history[r["id"]].append(h)
        renewed = [f"{r['id']} ({h['days_left']} left)" for r, h in zip(active, done) if h["renewed"]]
        print(f"day {day:<3} {time.strftime('%Y-%m-%d %H:%M', time.gmtime())}  real +{time.monotonic() - mono0:.0f}s  "
              f"renewed: {', '.join(renewed) or '-'}", flush=True)

    ari = ari_requests()
    out = []
    for r in rows:
        h = history[r["id"]]
        first = h[0]["cert"]
        renewals = [x for x in h[1:] if x["renewed"]]
        asked = ari.get(first["serial"], []) if first else []
        out.append({"id": r["id"], "client": r["client"], "version": r["version_seen"], "where": r["where"], "setting": r["setting"],
                    "renew_command": command(r["renew"] or r["daemon"], r), "control_days_left": r.get("control_days_left"),
                    "issued": first, "history": h[1:],
                    "ari_days": sorted({round((t - t0) / DAY) for t, _, _ in asked}), "ari_agent": asked[0][2] if asked else None,
                    "renewals": [{k: x[k] for k in ("day", "days_left", "cert", "at")} for x in renewals]})
    json.dump({"lifetime_days": LIFETIME, "t0": round(t0), "days": days, "rows": out}, open(f"{RESULTS}/rows.json", "w"), indent=1)
    sys.exit(controls(out, days))


def controls(out, days):
    """What must be true before anyone may believe the table."""
    checks = []

    def check(name, ok, detail):
        checks.append({"name": name, "ok": bool(ok), "detail": detail})
        print(f"control {'ok  ' if ok else 'FAIL'} {name}: {detail}")

    issued = [r for r in out if r["issued"]]
    lives = sorted({r["issued"]["not_after"] - r["issued"]["not_before"] + 1 for r in issued} |
                   {x["cert"]["not_after"] - x["cert"]["not_before"] + 1 for r in issued for x in r["renewals"]})
    check("certificate lifetime", lives == [LIFETIME * DAY], f"{[x / DAY for x in lives]} days on every certificate, asked for {LIFETIME}")
    drift = [abs(x["cert"]["not_before"] + 3600 - x["at"]) for r in issued for x in r["renewals"]]
    check("the CA's clock moved too", drift and max(drift) < 900,
          f"{len(drift)} renewed certificates start within {max(drift, default=0)} s of the moved clock (after the CA's 1 hour backdate)")
    for r in issued:
        n = r["control_days_left"]
        if n is None:
            continue
        due = [x["day"] for x in r["history"] if x["days_left"] <= n]
        first = r["renewals"][0]["day"] if r["renewals"] else None
        check(f"{r['id']} ({r['client']} {r['version']}, {r['setting']})", first is not None and due and first == due[0] or (not due and first is None),
              f"first day with {n} days or less left: {due[0] if due else 'after the last day of this run'}; it renewed on day {first}")
    json.dump(checks, open(f"{RESULTS}/controls.json", "w"), indent=1)
    return 0 if all(c["ok"] for c in checks) else 1


if __name__ == "__main__":
    if sys.argv[1] == "proxied":   # for ca64.sh: the servers that answer HTTP-01 themselves
        print(*(f"{domain(r)}:{r.get('retry') or r['port']}" for r in combos.ROWS if r.get("port")))
    elif sys.argv[1] == "retry":   # for retryproxy.py
        print(*(f"{r['retry']} {r['port']}" for r in combos.ROWS if r.get("retry")))
    elif sys.argv[1] == "hosts":   # for /etc/hosts: getssl looks its own name up first
        print("127.0.0.1", *(domain(r) for r in combos.ROWS if r["client"] == "getssl"))
    else:
        main()
