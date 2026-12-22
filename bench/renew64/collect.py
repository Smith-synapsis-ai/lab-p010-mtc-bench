"""Turn the artifact(s) of a renew64 run into data/renew64/results.json (the input of site/renew64.py).

usage: collect.py <folder with one renew64-<lifetime>/ per lifetime> <run url> [--out data/renew64/results.json]
Refuses a lifetime whose controls did not all pass. Verdicts:
  in time    the first renewal comes before the certificate expires, with half of its lifetime or less left
  late       the first renewal comes after the certificate expired, or never in the days we walked
  too often  the first renewal comes with more than half of the lifetime left
  n/a        the client got no certificate in our set-up
"""
import argparse
import json
import re
import sys
import time
from pathlib import Path

WHERE = {"vm": "", "debian12": "Debian 12", "debian13": "Debian 13", "ubuntu2204": "Ubuntu 22.04",
         "ubuntu2404": "Ubuntu 24.04", "ubuntu2604": "Ubuntu 26.04"}


def iso(epoch):
    return time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(epoch))


def day_logs(text):
    """day number -> what the client printed on that day (without our own header lines)"""
    out = {}
    for part in re.split(r"(?m)^===== ", text)[1:]:
        head, _, body = part.partition("\n")
        m = re.match(r"day (\d+) ", head)
        if m:
            body = re.sub(r"(?m)^(\+ .*|----- .*)\n?", "", body)
            out[int(m.group(1))] = body.strip()
    return out


def excerpt(text, keep=6):
    """The lines about renewing, or else the last lines. Our folder and host names are shortened."""
    text = re.sub(r"\x1b\[[0-9;]*m", "", text)
    lines = [x.rstrip() for x in text.splitlines() if x.strip(" -")]
    about = [x for x in lines if re.search(r"renew|skip|expir|valid|suggested|ARI\b|due", x, re.I)]
    chosen = (about or lines)[:keep]
    chosen = [re.sub(r"/srv/renew64/work", "/work", x) for x in chosen]
    return "\n".join(x if len(x) <= 260 else x[:257] + "..." for x in chosen)


def verdict(life, issued, renewals, days):
    if not issued:
        return "n/a"
    if not renewals:
        return "late" if days and max(days) > life else "n/a"
    left = renewals[0]["days_left"]
    return "late" if left < 0 else "too often" if left > life / 2 else "in time"


def collect(folder, run_url):
    run = json.loads((folder / "rows.json").read_text(encoding="utf-8"))
    controls = json.loads((folder / "controls.json").read_text(encoding="utf-8"))
    bad = [c["name"] for c in controls if not c["ok"]]
    if bad:
        sys.exit(f"collect: {folder.name}: controls failed: {', '.join(bad)}")
    life, days, out = run["lifetime_days"], run["days"], []
    for r in run["rows"]:
        logs = day_logs((folder / f"row--{r['id']}.log").read_text(encoding="utf-8"))
        ren = r["renewals"]
        first = ren[0]["day"] if ren else None
        asked = [d for d in r["ari_days"] if d >= 1]
        out.append({
            "id": r["id"], "client": r["client"], "version": r["version"], "from": WHERE[r["where"]], "setting": r["setting"],
            "control": r["control_days_left"] is not None, "lifetime_days": life, "command": r["renew_command"],
            "verdict": verdict(life, r["issued"], ren, days), "renew_day": first, "days_left": ren[0]["days_left"] if ren else None,
            "renewal_days": [x["day"] for x in ren], "ari": bool(asked), "ari_agent": r["ari_agent"],
            "every_run": bool(ren) and [x["day"] for x in ren] == days,
            "not_before": iso(r["issued"]["not_before"]) if r["issued"] else None,
            "not_after": iso(r["issued"]["not_after"]) if r["issued"] else None,
            "log_renewal": excerpt(logs.get(first, "")) if first else "",
            "log_day_before": excerpt(logs.get(first - 1, ""), 4) if first and first - 1 in logs and first > 1 else "",
            "log": f"renew64-{life}/row--{r['id']}.log", "run": run_url})
    return {"lifetime_days": life, "started": iso(run["t0"]), "days": days, "run": run_url, "controls": controls}, out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder", type=Path)
    ap.add_argument("run_url")
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "data" / "renew64" / "results.json")
    a = ap.parse_args()
    runs, rows = [], []
    for f in sorted(a.folder.glob("renew64-*"), key=lambda p: int(p.name.split("-")[1])):
        run, more = collect(f, a.run_url)
        runs.append(run)
        rows += more
    a.out.parent.mkdir(parents=True, exist_ok=True)
    a.out.write_text(json.dumps({"schema": 1, "runs": runs, "rows": rows}, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    for r in rows:
        print(f"{r['lifetime_days']:>3} {r['client']:<11}{r['version'][:18]:<19}{r['from']:<13}{r['setting']:<30}{r['verdict']:<10}"
              f"day {r['renew_day']}, {r['days_left']} left, ARI {'yes' if r['ari'] else 'no'}, renewals {r['renewal_days'][:6]}")


if __name__ == "__main__":
    main()
