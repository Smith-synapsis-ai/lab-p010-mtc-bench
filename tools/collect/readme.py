#!/usr/bin/env python3
"""Rewrites the matrix block of README.md from data/matrix.json (collect.py calls it on every full run).

  usage: readme.py [--matrix data/matrix.json] [--readme README.md]

Only the text between the two marker comments changes. Python standard library only.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import facts  # noqa: E402

SITE = "https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/"
START, END = "<!-- matrix:start -->", "<!-- matrix:end -->"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
MARK = {"pass": "✅", "fail": "❌", "timeout": "⏱️", "n/a": "–"}


def cell(text):
    """Plain text for a table cell: data cannot add a column, a link or a tag."""
    text = " ".join(str(text or "").split())
    for a, b in (("&", "&amp;"), ("<", "&lt;"), (">", "&gt;"), ("|", "\\|"), ("[", "\\["), ("]", "\\]"), ("`", "\\`"), ("*", "\\*"), ("_", "\\_")):
        text = text.replace(a, b)
    return text


def code(text):
    return "`" + " ".join(str(text or "").split()).replace("`", "'").replace("|", "\\|") + "`"


def show(c):
    if not c:
        return "not tested"
    if c.get("got"):
        return "⚠️ " + facts.NOT_ENOUGH[c["got"]].lower().replace("mtc", "MTC")
    text = MARK[c["outcome"]] + (" failed" if c["outcome"] == "fail" else " timed out" if c["outcome"] == "timeout" else " n/a" if c["outcome"] == "n/a" else " yes")
    return text + (f": {code(c['error_core'][:90])}" if c.get("error_core") else "") + (" (older run)" if c.get("stale") else "")


def link(c):
    return f"[{cell(c['name'])}]({SITE}{c['kind']}s/{c['id']}/)"


def block(m):
    cas = [ca for ca in ("boulder", "cactus") if any(ca in c["cells"] for c in m["components"])]
    clients, servers, verifiers = (facts.of_kind(m, k) for k in ("client", "server", "verifier"))
    y, mo, d = m["generated_at"][:10].split("-")
    out = [f"**Last full run: {int(d)} {MONTHS[int(mo) - 1]} {y}.** {len(clients)} ACME clients, {len(servers)} servers, {len(verifiers)} TLS clients. "
           "\"Failed\" means failed in our set-up, with these versions."]
    if clients:
        head = [f"{facts.ca_name(ca)}: {w}" for ca in cas for w in ("get an MTC", "renew")]
        out += ["", "| ACME client | Version | " + " | ".join(head) + " | Another way that worked |", "|---|---|" + "---|" * (len(head) + 1)]
        for c in clients:
            row = []
            other = []
            for ca in cas:
                cells = c["cells"].get(ca) or {}
                own = facts.csr_only(cells)                  # its normal way is a key and CSR made by the user
                row += [show(cells["issue-own-csr"]) + ", with our own key (CSR)" if own else show(cells.get("issue")), show(cells.get("renew"))]
                other += [f"{facts.ca_name(ca)}: {facts.step_short(k)}" for k, x in cells.items() if k not in ("issue", "renew") and not (own and k == "issue-own-csr") and facts.good(x) and not facts.good(cells.get(k.split("-")[0]))]
            out.append(f"| {link(c)} | {cell(facts.version(c))} | " + " | ".join(row) + f" | {cell('; '.join(other)) or '–'} |")
    if servers:
        out += ["", "| Server | Version | " + " | ".join(f"Starts with an MTC from {facts.ca_name(ca)}" for ca in cas) + " |", "|---|---|" + "---|" * len(cas)]
        for c in servers:
            row = ["<br>".join(f"{cell(facts.variant_name(k))}: {show(x)}" for k, x in (c["cells"].get(ca) or {}).items()) or "not tested" for ca in cas]
            out.append(f"| {link(c)} | {cell(facts.version(c))} | " + " | ".join(row) + " |")
    if verifiers:
        out += ["", "| TLS client | Version | " + " | ".join(f"Verifies the MTC from {facts.ca_name(ca)}" for ca in cas) + " |", "|---|---|" + "---|" * len(cas)]
        for c in verifiers:
            row = []
            for ca in cas:
                cells = [x for x in (c["cells"].get(ca) or {}).values() if x["outcome"] != "n/a"]
                ok, bad = sum(facts.good(x) for x in cells), facts.first_error(c, ca)
                row.append(("✅" if ok == len(cells) else "❌" if not ok else "⚠️") + f" {ok} of {len(cells)} servers" + (f": {code(bad['error_core'][:90])}" if bad and bad.get("error_core") else "") if cells else "not tested")
            out.append(f"| {link(c)} | {cell(facts.version(c))} | " + " | ".join(row) + " |")
    setups = facts.of_kind(m, "scenario")
    if setups:
        out += ["", "| Whole set-up | " + " | ".join(f"Checks passed with {facts.ca_name(ca)}" for ca in cas) + " |", "|---|" + "---|" * len(cas)]
        for c in setups:
            row = [[x for x in (c["cells"].get(ca) or {}).values() if x["outcome"] != "n/a"] for ca in cas]
            out.append(f"| {link(c)} | " + " | ".join(f"{sum(facts.good(x) for x in r)} of {len(r)}" if r else "not tested" for r in row) + " |")
    return "\n".join(out)


def update(path, matrix):
    """Replace the block. Returns False (and changes nothing) when the markers are not there exactly once, in order."""
    path = Path(path)
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    if text.count(START) != 1 or text.count(END) != 1 or text.index(START) > text.index(END):
        print(f"warning: {path}: no matrix markers, README not changed", file=sys.stderr)
        return False
    head, rest = text.split(START)
    path.write_text(f"{head}{START}\n{block(matrix)}\n{END}{rest.split(END)[1]}", encoding="utf-8")
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--matrix", default="data/matrix.json")
    ap.add_argument("--readme", default="README.md")
    a = ap.parse_args(argv)
    return 0 if update(a.readme, json.loads(Path(a.matrix).read_text(encoding="utf-8"))) else 1


if __name__ == "__main__":
    sys.exit(main())
