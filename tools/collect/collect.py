#!/usr/bin/env python3
"""Turns the artifacts of a full bench run into data/ and rewrites the matrix block in README.md.

  usage: collect.py <artifactsdir> [--data data] [--readme README.md] [--run-url URL] [--now ISO]

<artifactsdir> is what actions/download-artifact gives: results-<ca>/results.jsonl plus the logs it names.
Writes (standard library only):
  results.json   every record of the newest run: outcome, public error line, command, end of the log
  matrix.json    one entry per component, with its cells per CA
  history.csv    one row per record per full run
  changes.json   a cell that flips, a first sighting, a new version (newest first)
  errors.json    every error text ever seen; nothing is removed, so error pages never disappear

Outcomes: exit 0 = pass, 77 = n/a, 124 = timeout, anything else = fail.
A bench fault (a CA that did not start, a component that could not be installed) is not a result: the previous cells
stay, marked stale, with the date they were tested.

Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import argparse
import csv
import datetime
import json
import os
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import errorline  # noqa: E402
import facts  # noqa: E402
import readme  # noqa: E402

KINDS = ["client", "server", "verifier", "scenario"]
CAS = ["boulder", "cactus"]
HISTORY_FIELDS = ["date", "ca", "kind", "id", "step", "outcome", "version", "error_slug", "run"]
TAIL_LINES, TAIL_CHARS = 40, 4000


def outcome(code):
    return {0: "pass", 77: "n/a", 124: "timeout"}.get(code, "fail")


def ident(value):
    """Ids become paths and links, so only a safe alphabet gets through."""
    return re.sub(r"[^a-z0-9._-]+", "-", str(value or "").lower()).strip("-.")


def cell_id(r):
    if r["kind"] == "server":
        return str(r.get("variant") or r.get("step") or "default")
    if r["kind"] == "verifier":
        return f"{r.get('server') or '?'}/{r.get('variant') or 'default'}"
    return str(r.get("step") or "run")


def log_tail(lines):
    text = "\n".join(lines).strip("\n")
    keep = text.splitlines()[-TAIL_LINES:]
    out = "\n".join(x[:400] for x in keep)
    return out[-TAIL_CHARS:]


def ca_version(tail):
    """The last line of the CA's start log. A directory answer without a line end can stick to its front; commits are cut to 7 characters."""
    last = errorline.tidy(tail.splitlines()[-1]).lstrip("}] ")
    return re.sub(r"\b([0-9a-f]{7})[0-9a-f]{33}\b", r"\1", last)[:120]


def not_applicable(lines):
    """The one line a component prints to say why a step does not apply."""
    lines = [errorline.tidy(x) for x in lines if x.strip()]
    return lines[-1] if lines else None


def load(root):
    """{ca: [record]} from every results.jsonl below root. Unreadable lines are skipped with a warning."""
    out = {}
    for f in sorted(Path(root).rglob("results.jsonl")):
        for n, line in enumerate(f.read_text(errors="replace").splitlines(), 1):
            if not line.strip():
                continue
            try:
                r = json.loads(line)
                ca, kind = ident(r["ca"]), str(r["kind"])
                r["id"] = ident(r["id"])
            except (ValueError, KeyError, TypeError) as e:
                print(f"warning: {f}:{n}: skipped ({e!r})", file=sys.stderr)
                continue
            if not ca or not r["id"]:
                continue
            r["ca"] = ca
            if "exit" in r:
                name = Path(str(r.get("log") or "")).name            # never outside the artifact folder
                p = f.parent / name
                text = p.read_text(errors="replace") if name and p.is_file() else ""
                command, lines = errorline.split_log(text)
                r["outcome"] = outcome(r["exit"])
                r["cell"] = cell_id(r)
                if r["outcome"] in ("fail", "timeout"):
                    r["error"] = errorline.pick(text)
                    r["error_core"] = errorline.core(r["error"]) or None
                    r["error_slug"] = errorline.slug(r["error_core"]) or None
                elif r["outcome"] == "n/a":
                    r["reason"] = not_applicable(lines)
                own = [x[7:].strip() for x in lines if x.startswith("bench: ")]      # our script's words, never shown as the program's error
                if own and r["outcome"] == "fail":
                    r["note"] = errorline.tidy(own[-1])
                    if r["kind"] == "client" and "not a Merkle Tree Certificate" in own[-1]:
                        r["got"], r["error"], r["error_core"], r["error_slug"] = "not-mtc", None, None, None
                served = [x[7:].strip() for x in lines if x.startswith("served: ")]  # which certificate a two-certificate server sent
                served = str(r.get("served") or (served[-1] if served else ""))
                r["served"] = errorline.tidy(served) if r["kind"] == "scenario" and served in ("MTC", "ECDSA") else ""      # other set-ups put a fingerprint here
                if r["kind"] == "scenario" and r.get("expect") == "fail" and r["outcome"] in ("pass", "fail"):
                    # a check inside a set-up that must fail: a refusal is the good result, and no error page is made of it
                    r["note"] = "This check must fail" + (", and it did" if r["outcome"] == "fail" else ", but it did not")
                    r["outcome"] = "pass" if r["outcome"] == "fail" else "fail"
                    r["error"] = r["error_core"] = r["error_slug"] = None
                r["command"], r["log_tail"] = errorline.tidy(command), log_tail(lines)
            out.setdefault(ca, []).append(r)
    return out


def controls_hold(records):
    """A control says what must happen. If a tampered certificate is accepted, no verifier result of this run counts."""
    bad = [r for r in records if r["kind"] == "control" and "exit" in r
           and ((r.get("expect") == "fail") == (r["outcome"] == "pass")) and r["outcome"] != "n/a"]
    return bad


def public(r):
    keys = ("ca", "kind", "of", "id", "server", "variant", "step", "cell", "expect", "exit", "secs", "outcome", "error", "error_core", "error_slug", "reason", "command", "log_tail", "version", "meta",
            "name", "sha256", "sig_alg", "got", "new", "ref", "pem_blocks", "note", "served")
    return {k: r[k] for k in keys if r.get(k) not in (None, "")}


def cell_of(r, today, prev):
    c = {"outcome": r["outcome"], "exit": r["exit"], "tested": today}
    for k in ("secs", "error", "error_core", "error_slug", "reason", "command", "got", "sig_alg", "note", "served"):
        if r.get(k) not in (None, ""):
            c[k] = r[k]
    if facts.result(r) != "pass" and r["outcome"] != "n/a":
        c["log_tail"] = r["log_tail"]
    same = prev and facts.result(prev) == facts.result(c) and prev.get("error_slug") == c.get("error_slug")
    c["since"] = prev.get("since", today) if same else today
    return c


def label(comp, version=None):
    v = version if version is not None else newest_version(comp)
    name = comp["name"]
    return f"{name} {v}" if v and v.lower() not in name.lower() else name


def newest_version(comp):
    return next((comp["versions"][ca] for ca in CAS + sorted(comp["versions"]) if comp["versions"].get(ca)), "")


SAY = {"pass": "passed", "fail": "failed", "timeout": "timed out", "n/a": "not applicable"}


def cell_text(kind, cell):
    if kind == "server":
        return f"start with an MTC ({cell})"
    if kind == "verifier":
        return f"verify the MTC served by {cell}"
    return facts.step_short(cell) if kind == "client" else cell


def say(c):
    if c.get("got"):
        text = facts.NOT_ENOUGH[c["got"]]
        return text[0].lower() + text[1:]
    return SAY[c["outcome"]] + (f" ({c['error_core']})" if c.get("error_core") else "")


def diff(old, new, today):
    """changes.json entries for one component. `old` is None at the first sighting."""
    base = {"date": today, "kind": new["kind"], "id": new["id"]}
    fresh = [(ca, k, c) for ca, cells in new["cells"].items() for k, c in cells.items() if c["tested"] == today and not c.get("stale")]
    if not old:
        parts, count = {}, {}
        for ca, k, c in fresh:
            if c["outcome"] != "n/a":
                parts.setdefault(ca, []).append(f"{cell_text(new['kind'], k)}: {say(c)}")
                count.setdefault(ca, []).append(facts.good(c))
        parts = {ca: p if len(p) <= 4 else [f"{sum(count[ca])} of {len(p)} checks passed"] for ca, p in parts.items()}
        text = ". ".join(f"{facts.ca_name(ca)}: " + "; ".join(p) for ca, p in parts.items())
        return [{**base, "type": "first", "version": newest_version(new), "text": f"{label(new)}: first tested. {text}".strip() + ("." if text else "")}]
    out = []
    for ca, k, c in fresh:
        before = (old["cells"].get(ca) or {}).get(k)
        if before and facts.result(before) == facts.result(c) and before.get("error_slug") == c.get("error_slug"):
            continue
        kind = "flip" if before and facts.result(before) != facts.result(c) else "error" if before else "new-cell"
        was = f"was {say(before)}, now {say(c)}" if before else f"first tested, {say(c)}"
        out.append({**base, "type": kind, "ca": ca, "cell": k, "from": facts.result(before) if before else None, "to": facts.result(c), "version": new["versions"].get(ca, ""),
                    "text": f"{label(new, new['versions'].get(ca, ''))} on {facts.ca_name(ca)}, {cell_text(new['kind'], k)}: {was}."})
    moved = {ca: (old["versions"].get(ca), v) for ca, v in new["versions"].items() if old["versions"].get(ca) and v and old["versions"][ca] != v}
    if moved and not out:
        a, b = next(iter(moved.values()))
        out.append({**base, "type": "version", "from": a, "to": b, "version": b, "text": f"{new['name']} {a} -> {b}: results unchanged."})
    return out


def read_json(path, default):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


def write_json(path, value):
    Path(path).write_text(json.dumps(value, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def update_errors(errors, comps, today):
    """errors.json: {slug: {text, lines, first_seen, last_seen, seen: {"kind/id/ca/cell": {...}}}}. Nothing is removed."""
    for comp in comps:
        for ca, cells in comp["cells"].items():
            for k, c in cells.items():
                s = c.get("error_slug")
                if not s or c.get("stale"):
                    continue
                e = errors.setdefault(s, {"text": c["error_core"], "first_seen": today, "last_seen": today, "seen": {}})
                e["last_seen"] = max(today, e["last_seen"])
                key = f"{comp['kind']}/{comp['id']}/{ca}/{k}"
                old = e["seen"].get(key) or {}
                e["seen"][key] = {"kind": comp["kind"], "id": comp["id"], "name": comp["name"], "ca": ca, "cell": k, "line": c["error"],
                                  "version": comp["versions"].get(ca, ""), "first_seen": old.get("first_seen", today), "last_seen": today}
    return dict(sorted(errors.items()))


def build_component(kind, cid, by_ca, prev, today):
    """by_ca: {ca: {"cells": [records], "version": str, "meta": {...}, "fault": bool}}"""
    old_cells = (prev or {}).get("cells") or {}
    metas = [v["meta"] for v in by_ca.values() if v.get("meta")]
    meta = metas[0] if metas else {}
    comp = {"kind": kind, "id": cid, "name": meta.get("name") or (prev or {}).get("name") or cid,
            "homepage": meta.get("homepage") or (prev or {}).get("homepage") or "", "versions": dict((prev or {}).get("versions") or {}), "cells": {}}
    for k in ("question", "note"):
        if meta.get(k):
            comp[k] = meta[k]
    for ca in dict.fromkeys(list(by_ca) + list(old_cells)):
        run = by_ca.get(ca) or {}
        records = [] if run.get("fault") else [r for r in run.get("cells") or []]
        if records:
            comp["cells"][ca] = {r["cell"]: cell_of(r, today, (old_cells.get(ca) or {}).get(r["cell"])) for r in records}
            if run.get("version"):
                comp["versions"][ca] = run["version"]
        elif old_cells.get(ca):
            comp["cells"][ca] = {k: dict(c, stale=True) for k, c in old_cells[ca].items()}
    return comp


def collect(artifacts, data_dir, run_url="", now=None, readme_file=None):
    now = now or datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    today, data = now[:10], Path(data_dir)
    prev_matrix = read_json(data / "matrix.json", {})
    prev = {(c["kind"], c["id"]): c for c in prev_matrix.get("components", [])}
    changes, errors = read_json(data / "changes.json", []), read_json(data / "errors.json", {})
    runs = load(artifacts)

    warnings, controls, cas = [], {}, dict(prev_matrix.get("cas") or {})
    for ca, records in runs.items():
        bad = controls_hold(records)
        controls[ca] = [{k: v for k, v in (("id", r["id"]), ("expect", r.get("expect")), ("outcome", r["outcome"]), ("error", r.get("error"))) if v}
                        for r in records if r["kind"] == "control" and "exit" in r]
        if bad:
            warnings.append(f"{ca}: control not met ({', '.join(r['id'] for r in bad)}): verifier results of this run are not used")
            for r in records:
                if r["kind"] == "verifier" and "exit" in r:
                    r["fault"] = True
        for r in records:
            if r["kind"] == "version" and r["id"] == ca and r.get("version"):
                cas[ca] = {"version": str(r["version"])[:80]}
            if r["kind"] == "ca" and r.get("exit"):
                warnings.append(f"{ca}: the CA did not start, no new result")
            elif r["kind"] == "ca" and r.get("log_tail"):                # ca/<ca>.sh prints its version last
                cas[ca] = {"version": ca_version(r["log_tail"])}
            elif r["kind"] in KINDS and "exit" in r:
                cas.setdefault(ca, {})["tested"] = today

    # Exit 0 only says that the client did not complain. run.sh records which certificate each step left behind.
    for ca, rs in runs.items():
        certs = {(r["id"], r["step"]): r for r in rs if r["kind"] == "cert" and r.get("step")}
        for r in rs:
            if r["kind"] != "client" or r.get("outcome") != "pass" or not certs:
                continue
            cert = certs.get((r["id"], r["step"])) or {}
            r["sig_alg"] = str(cert.get("sig_alg") or "")
            if not cert:
                r["got"] = "no-cert"
            elif not any(a in r["sig_alg"] for a in facts.MTC_ALGS):
                r["got"] = "not-mtc"
            elif r["step"].startswith("renew") and cert.get("new") == "no":
                r["got"] = "same-cert"

    parts = {}                                                      # (kind, id) -> ca -> what this run said
    versions, metas = {}, {}                                        # one id can be a client and a server (Caddy): `of` says which
    for ca, rs in runs.items():
        for r in rs:
            if r["kind"] == "version":
                v = " ".join(errorline.tidy(errorline.clean(str(r.get("version") or ""))).split())[:80]
                versions[(ca, str(r.get("of") or ""), r["id"])] = v
                versions.setdefault((ca, "", r["id"]), v)
            elif r["kind"] == "meta" and isinstance(r.get("meta"), dict):
                metas[(ca, str(r.get("of") or r["meta"].get("kind") or ""), r["id"])] = r["meta"]
                metas.setdefault((ca, "", r["id"]), r["meta"])
            elif r["kind"] == "install" and r.get("exit") not in (None, 0, 77):    # 77: does not apply with this CA
                kind = str(r.get("of") or "")
                if kind in KINDS:
                    warnings.append(f"{ca}: {kind} {r['id']}: could not be installed (exit {r['exit']}), no new result")
                    parts.setdefault((kind, r["id"]), {})[ca] = {"cells": [], "version": "", "meta": None, "fault": True}

    def find(table, ca, r):
        return table.get((ca, r["kind"], r["id"])) or table.get((ca, "", r["id"]))

    for ca, rs in runs.items():
        for r in rs:
            if r["kind"] not in KINDS or "exit" not in r:
                continue
            p = parts.setdefault((r["kind"], r["id"]), {}).setdefault(ca, {
                "cells": [], "version": r.get("version") or find(versions, ca, r) or "", "meta": find(metas, ca, r), "fault": False})
            if r.get("fault"):
                p["fault"] = True
                continue
            p["cells"] = [x for x in p["cells"] if x["cell"] != r["cell"]] + [r]     # the last record of a cell counts
    parts = {k: v for k, v in parts.items() if any(x["cells"] and not x["fault"] for x in v.values()) or k in prev}
    if not any(x["cells"] and not x["fault"] for v in parts.values() for x in v.values()):
        raise SystemExit("no usable results, nothing written")

    comps = [build_component(k, i, parts.get((k, i), {}), prev.get((k, i)), today)
             for k, i in sorted(set(parts) | set(prev), key=lambda x: (KINDS.index(x[0]), x[1]))]
    new_changes = [c for comp in comps for c in diff(prev.get((comp["kind"], comp["id"])), comp, today)]
    matrix = {"generated_at": now, "run_url": run_url, "cas": {ca: cas[ca] for ca in sorted(cas)}, "controls": controls or prev_matrix.get("controls") or {},
              "warnings": sorted(set(warnings)), "components": comps}

    data.mkdir(parents=True, exist_ok=True)
    write_json(data / "results.json", {"generated_at": now, "run_url": run_url, "records": [public(r) for ca in sorted(runs) for r in runs[ca]]})
    write_json(data / "matrix.json", matrix)
    write_json(data / "changes.json", new_changes + changes)
    write_json(data / "errors.json", update_errors(errors, comps, today))
    run_id = (re.search(r"/runs/(\d+)", run_url) or [run_url, run_url])[1]
    hist, rows = data / "history.csv", []
    if hist.exists():
        with hist.open(newline="", encoding="utf-8") as fh:            # collecting the same run twice replaces its rows
            rows = [r for r in csv.DictReader(fh) if not run_id or r.get("run") != run_id]
    for ca in sorted(runs):
        for r in runs[ca]:
            if "exit" in r and r["kind"] in (*KINDS, "control"):
                rows.append(dict(zip(HISTORY_FIELDS, [today, ca, r["kind"], r["id"], r["cell"], "bench-fault" if r.get("fault") else facts.result(r), find(versions, ca, r) or "", r.get("error_slug") or "", run_id])))
    with hist.open("w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, HISTORY_FIELDS, lineterminator="\n", extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    if readme_file:
        readme.update(readme_file, matrix)
    for x in matrix["warnings"]:
        print(f"warning: {x}", file=sys.stderr)
    return matrix


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("artifacts")
    ap.add_argument("--data", default="data")
    ap.add_argument("--readme", default="README.md")
    ap.add_argument("--run-url", default=os.environ.get("RUN_URL", ""))
    ap.add_argument("--now")
    a = ap.parse_args(argv)
    m = collect(a.artifacts, a.data, a.run_url, a.now, a.readme)
    for c in m["components"]:
        for ca, cells in c["cells"].items():
            for k, x in cells.items():
                print(f"{c['kind']:9}{c['id']:20}{ca:9}{k:32}{x['outcome']:8}{'(stale) ' if x.get('stale') else ''}{x.get('error_core') or ''}"[:200])


if __name__ == "__main__":
    main()
