#!/usr/bin/env python3
"""Build the public site into _site/: the matrix, one page per component, one page per error text, set-ups, guides, about.

    python3 site/build_pages.py [--root .] [--out _site]

Reads data/*.json, data/history.csv, research/upstream.json (optional) and site/error_notes.json (our explanations,
each with its source) and site/guides/*.json (one guide per question; the format is above guide_page()). Every error text in data/errors.json keeps its page, also when nothing prints it any more.
Standard library only. Everything that comes from data is escaped. Our words for a result are "got an MTC in our
set-up" and "failed in our set-up": one small test per cell proves no more than that.

Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
from __future__ import annotations

import argparse
import html
import json
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "tools" / "collect"))
import facts  # noqa: E402

BASE = "https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/"
REPO = "https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench"
LAB = "https://smith-synapsis-ai.github.io/"
CC0 = "https://creativecommons.org/publicdomain/zero/1.0/"
DRAFT = "https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/"
MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()
FEED_MAX = 80
GUIDES = HERE / "guides"
CA_ORDER = ["boulder", "cactus"]
# kind -> (folder, nav label, hub title, question on the component page)
KINDS = {
    "client": ("clients", "ACME clients", "Which ACME clients can get a Merkle Tree Certificate?", "Does {} support Merkle Tree Certificates?"),
    "server": ("servers", "Servers", "Which web servers can serve a Merkle Tree Certificate?", "Does {} support Merkle Tree Certificates?"),
    "verifier": ("verifiers", "TLS clients", "Which TLS clients can verify a Merkle Tree Certificate?", "Can {} verify a Merkle Tree Certificate?"),
    "scenario": ("scenarios", "Set-ups", "Merkle Tree Certificate set-ups we tested end to end", "{}"),
}
SCENARIOS = {
    "dual-cert": "Can one server serve a Merkle Tree Certificate and an ECDSA certificate together?",
    "renewal-while-serving": "Can you renew a Merkle Tree Certificate while the server is using it?",
    "landmark-relative": "Do landmark-relative Merkle Tree Certificates work over TLS?",
}
LABELS = {  # kind -> verdict of facts.status() -> label
    "client": {"yes": "Got an MTC", "other": "Partly", "no": "Failed"},
    "server": {"yes": "Served it", "other": "Partly", "no": "Failed"},
    "verifier": {"yes": "Verified it", "other": "Partly", "no": "Failed"},
    "scenario": {"yes": "Passed", "other": "Partly", "no": "Failed"},
}
LOOK = {"yes": ("good", "✓"), "other": ("warn", "!"), "no": ("bad", "✗"), "n/a": ("none", "–"), None: ("none", "–")}


# ------------------------------------------------------------------ small helpers

def esc(s) -> str:
    return html.escape(str("" if s is None else s), quote=True)


def prose(s) -> str:
    """Escape, then show `x` as code."""
    return "".join(f"<code>{esc(p)}</code>" if i % 2 else esc(p) for i, p in enumerate(str(s or "").split("`")))


def tick(s) -> str:
    """Data as code for prose(): a backtick inside it cannot end the code."""
    return "`" + str(s or "").replace("`", "'") + "`"


def plain(s) -> str:
    return str(s or "").replace("`", "")


def clip(s, n: int) -> str:
    s = " ".join(str(s or "").split())
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0].rstrip(" ,;:(") + "…"


def day(iso) -> str:
    m = re.match(r"(\d{4})-(\d\d)-(\d\d)", str(iso or ""))
    return f"{int(m[3])} {MONTHS[int(m[2]) - 1]} {m[1]}" if m and 1 <= int(m[2]) <= 12 else "date unknown"


def stamp(iso) -> str:
    s = str(iso or "")
    return s + "T00:00:00Z" if re.fullmatch(r"\d{4}-\d\d-\d\d", s) else s or "1970-01-01T00:00:00Z"


def slugify(s) -> str:
    return re.sub(r"[^a-z0-9]+", "-", str(s or "").lower()).strip("-")[:120]


def is_url(u) -> bool:
    return isinstance(u, str) and u.startswith("https://")


def link(url, text) -> str:
    """A link only for https addresses; otherwise just the text."""
    return f'<a href="{esc(url)}">{esc(text)}</a>' if is_url(url) else esc(text)


def some(n: int, noun: str) -> str:
    return f"{n} {noun}" + ("" if n == 1 else "s")


def listing(items) -> str:
    items = list(items)
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return default


# ------------------------------------------------------------------ the data

def scenario_status(cells):
    real = [c for c in cells if c["outcome"] != "n/a"]
    ok = sum(facts.good(c) for c in real)
    return "n/a" if not real else "yes" if ok == len(real) else "other" if ok else "no"


class Comp:
    """One component: an entry of matrix.json, with the words for its results."""

    def __init__(self, site, d):
        self.site, self.d, self.kind, self.id = site, d, d["kind"], d["id"]
        self.name = d["name"]
        if self.kind == "scenario":
            self.name = SCENARIOS.get(self.id) or (self.name if self.name != self.id else self.id.replace("-", " ").capitalize())
        self.cells = d.get("cells") or {}
        self.cas = [ca for ca in [*CA_ORDER, *sorted(set(self.cells) - set(CA_ORDER))] if self.cells.get(ca)]
        self.version = facts.version(d)
        self.overall = scenario_status([c for x in self.cells.values() for c in x.values()]) if self.kind == "scenario" else facts.overall(d)
        self.up = site.upstream_for(self.kind, self.id)

    @property
    def folder(self):
        return KINDS[self.kind][0]

    def url(self) -> str:
        return f"{self.folder}/{self.id}/"

    @property
    def question(self) -> str:
        return KINDS[self.kind][3].format(self.name)

    @property
    def label(self) -> str:
        return f"{self.name} {self.version}".strip()

    def by_csr(self) -> bool:
        """A client that makes no key itself for an MTC."""
        return self.kind == "client" and any(facts.csr_only(x) for x in self.cells.values())

    def status(self, ca):
        cells = self.cells.get(ca)
        if not cells:
            return None
        return scenario_status(cells.values()) if self.kind == "scenario" else facts.status(self.d, ca)

    def tested(self) -> str:
        return max((c["tested"] for x in self.cells.values() for c in x.values()), default=self.site.at[:10])

    def error(self, ca):
        return facts.first_error(self.d, ca)

    def cell_name(self, k) -> str:
        if self.kind == "client":
            return facts.step_name(k)
        if self.kind == "server":
            return facts.variant_name(k)
        if self.kind == "verifier":
            s, _, v = k.partition("/")
            return f"{self.site.name_of('server', s)}, {facts.variant_name(v or 'default')}"
        return k.replace("-", " ") if " " not in k else k

    def ca_sentence(self, ca, name) -> str:
        """What happened with one CA."""
        cells, st, err = self.cells[ca], self.status(ca), self.error(ca)
        real = [c for c in cells.values() if c["outcome"] != "n/a"]
        ok = sum(facts.good(c) for c in real)
        why = f": {tick(clip(err['error_core'], 160))}" if err and err.get("error_core") else " (it timed out)" if err and err["outcome"] == "timeout" else ""
        if st == "n/a":
            return f"With {name}, the test did not apply."
        if self.kind == "client":
            return self.client_sentence(cells, name, st, why)
        if self.kind == "server":
            if facts.good(cells.get("default")):
                return f"With its default settings it started and served the MTC from {name}."
            if st == "other":
                ways = [facts.variant_name(k) for k, c in cells.items() if facts.good(c)]
                return f"With its default settings it failed to start with the MTC from {name}{why}. It started with this setting: {listing(ways)}."
            return f"It failed to start with the MTC from {name}{why}."
        if self.kind == "verifier":
            if st == "yes":
                return f"It verified the MTC from {name} on {some(len(real), 'test server')}{' (all of them)' if len(real) > 1 else ''}."
            if st == "no":
                return f"It failed to verify the MTC from {name} on {some(len(real), 'test server')}{' (all of them)' if len(real) > 1 else ''}{why}."
            return f"It verified the MTC from {name} on {ok} of {len(real)} test servers. On the others it failed{why}."
        return f"With {name}, {ok} of {some(len(real), 'check')} passed."

    def client_sentence(self, cells, name, st, why) -> str:
        issue, renew, own = cells.get("issue") or {}, cells.get("renew"), facts.csr_only(cells)
        odd = {"not-mtc": f"it got a certificate from {name}, but not an MTC", "no-cert": f"it ended without an error with {name}, but left no certificate"}.get(issue.get("got"))
        if st == "no":
            return f"{odd[0].upper()}{odd[1:]}." if odd else f"It failed to get an MTC from {name}{why}."
        if st == "other":
            ways = [facts.step_short(k) for k, c in cells.items() if k.startswith("issue") and k != "issue" and facts.good(c)]
            first = f"With its own options {odd}." if odd else f"With its own options it failed to get an MTC from {name}{why}."
            return f"{first} This passed: {listing(ways)}."
        s = f"It got an MTC from {name}" + (" with our own ML-DSA-44 key (CSR)" if own else "")
        if facts.good(renew):
            return s + " and renewed it."
        if renew and renew["outcome"] != "n/a":
            s += (", but the renewal kept the old certificate" if renew.get("got") == "same-cert" else ", but the renewal failed") + (f": {tick(renew['error_core'])}" if renew.get("error_core") else "") + "."
            alt = [facts.step_short(k) for k, c in cells.items() if k.startswith("renew-") and facts.good(c)]
            return s + (f" This passed: {listing(alt)}." if alt else "")
        return s + "."

    def verdict(self) -> str:
        """The first words of the answer: always about our set-up."""
        did, failed = {"client": ("got an MTC", "failed"), "server": ("served an MTC", "failed"), "verifier": ("verified an MTC", "failed to verify an MTC"), "scenario": ("", "")}[self.kind]
        if self.overall == "n/a":
            return f"We have no result for {self.name} yet." if self.kind != "scenario" else "We have no result yet."
        if self.kind == "scenario" and self.overall == "other" and len(self.groups()) > 1:
            full = [g for g, ok in self.groups().items() if ok]
            part = [g for g, ok in self.groups().items() if not ok]
            return "In our set-up, " + (f"every check passed with: {', '.join(full)}. " if full else "") + (f"{'Some' if full else 'some'} checks failed with: {', '.join(part)}." if part else "")
        if self.kind == "scenario":
            return {"yes": "Every check passed in our set-up.", "no": "It failed in our set-up.", "other": "Some checks passed and some failed in our set-up."}[self.overall]
        if self.overall == "other":
            changed = self.kind == "server" and not any(facts.good(c.get("default")) for c in self.cells.values())
            return f"{self.label} {did} in our set-up, but {'only with a changed setting' if changed else 'not in every case'}."
        return f"{self.label} {did if self.overall == 'yes' else failed} in our set-up."

    def sent(self) -> list:
        """With two certificates, a check can pass because the server sent the other one. Say where the MTC was used."""
        got = {}
        for cells in self.cells.values():
            for k, c in cells.items():
                if ": " in k and c.get("served"):
                    got.setdefault(k.split(": ")[0].replace("-", " "), set()).add(c["served"] == "MTC")
        mtc, never = [g for g, x in got.items() if True in x], [g for g, x in got.items() if True not in x]
        return ([f"These sent the MTC to at least one client: {', '.join(mtc)}."] if mtc else []) + ([f"These sent the ECDSA certificate to every client and never the MTC: {', '.join(never)}."] if never else [])

    def groups(self) -> dict:
        """Checks named "nginx: curl" belong to the group nginx. {group: every check passed}, over all CAs."""
        out = {}
        for cells in self.cells.values():
            for k, c in cells.items():
                if ": " in k and c["outcome"] != "n/a":
                    g = k.split(": ")[0].replace("-", " ")
                    out[g] = out.get(g, True) and facts.good(c)
        return out

    def answer(self) -> str:
        same = {}                                      # CAs with the same outcome share one sentence
        for ca in self.cas:
            same.setdefault(self.ca_sentence(ca, "\0"), []).append(facts.ca_name(ca))
        return " ".join([self.verdict()] + self.sent() + [s.replace("\0", listing(names)) for s, names in same.items()])


class Site:
    def __init__(self, root: Path):
        self.root, self.data = root, root / "data"
        matrix = load(self.data / "matrix.json", None)
        self.empty = matrix is None
        self.matrix = matrix or {"components": [], "cas": {}, "controls": {}}
        self.at, self.run = self.matrix.get("generated_at") or "", self.matrix.get("run_url") or ""
        self.errors, self.changes = load(self.data / "errors.json", {}), load(self.data / "changes.json", [])
        self.notes = load(HERE / "error_notes.json", {})
        self.guides = [] if self.empty else sorted((load(f, {}) for f in GUIDES.glob("*.json")), key=lambda g: (g["order"], g["slug"]))
        up = load(root / "research" / "upstream.json", {})
        self.upstream = up if isinstance(up, dict) else {"components": up}
        self.names = {(c["kind"], c["id"]): c["name"] for c in self.matrix["components"]}
        self.comps = [Comp(self, c) for c in self.matrix["components"] if c["kind"] in KINDS]

    def of(self, kind):
        return sorted((c for c in self.comps if c.kind == kind), key=lambda c: c.name.lower())

    def name_of(self, kind, cid):
        return self.names.get((kind, cid)) or cid

    def get(self, kind, cid):
        return next((c for c in self.comps if c.kind == kind and c.id == cid), None)

    def has(self, path) -> bool:
        """Is there a page at this path? Guides are written by hand, the other pages come and go with the data."""
        folder, _, rest = path.strip("/").partition("/")
        if folder == "errors" and rest:
            return bool((self.errors.get(rest) or {}).get("seen"))
        if folder == "guides" and rest:
            return any(g["slug"] == rest for g in self.guides)
        kind = next((k for k, v in KINDS.items() if v[0] == folder), None)
        return folder in ("", "about", "errors", "guides") if kind is None else bool(self.get(kind, rest) if rest else self.of(kind))

    def guides_for(self, ref) -> list:
        """ref: "client/lego" or "errors/<slug>"."""
        return [g for g in self.guides if ref in g.get("related", [])]

    def cas_of(self, comps):
        have = {ca for c in comps for ca in c.cas}
        return [ca for ca in [*CA_ORDER, *sorted(have - set(CA_ORDER))] if ca in have]

    def upstream_for(self, kind, cid) -> dict:
        """research/upstream.json comes from another job: take what fits, ignore the rest."""
        for box in (self.upstream.get(kind + "s"), self.upstream.get("components"), self.upstream):
            if isinstance(box, list):
                box = {str(x.get("id")): x for x in box if isinstance(x, dict)}
            if isinstance(box, dict):
                hit = box.get(f"{kind}/{cid}") or box.get(cid)
                if isinstance(hit, dict):
                    return hit
        return {}


# ------------------------------------------------------------------ html parts

CSS = """
:root{color-scheme:light dark;--bg:#fff;--ink:#1a2129;--soft:#56616e;--line:#d8dee5;--panel:#f4f6f9;--link:#0b57a4;
--good:#0e5a2c;--goodbg:#dcf3e3;--bad:#8e1b17;--badbg:#fde4e1;--warn:#664200;--warnbg:#fceec9;--none:#434d58;--nonebg:#e6eaef}
@media (prefers-color-scheme:dark){:root{--bg:#12171d;--ink:#e4e9ee;--soft:#a3afbb;--line:#2f3943;--panel:#1b222a;--link:#7db8f5;
--good:#9be3b3;--goodbg:#143a23;--bad:#ffb3ab;--badbg:#4a1b18;--warn:#f5d288;--warnbg:#41300a;--none:#c3ccd5;--nonebg:#2c353f}}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font:1rem/1.6 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;-webkit-text-size-adjust:100%}
header,main,footer{max-width:46rem;margin:0 auto;padding:0 1.1rem}
.wide header,.wide main,.wide footer{max-width:68rem}
.wide main>:is(p,ul,ol,pre),.wide footer p{max-width:46rem}
nav{padding:1rem 0;font-size:.92rem;display:flex;flex-wrap:wrap;gap:.3rem 1.2rem}
h1{font-size:clamp(1.55rem,1.2rem + 1.9vw,2.2rem);line-height:1.2;margin:.7rem 0 .8rem;letter-spacing:-.015em;text-wrap:balance;overflow-wrap:anywhere}
h2{font-size:1.24rem;line-height:1.3;margin:2.2rem 0 .5rem;overflow-wrap:anywhere}
p,ul,ol{margin:.6rem 0}
a{color:var(--link)}
a:focus-visible,summary:focus-visible{outline:3px solid var(--link);outline-offset:2px}
.lead{font-size:1.14rem}
.soft{color:var(--soft);font-size:.92rem}
code,pre{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,monospace;font-size:.9em}
code{overflow-wrap:anywhere}
pre{background:var(--panel);border:1px solid var(--line);border-radius:6px;padding:.75rem .9rem;margin:.7rem 0;overflow-x:auto;line-height:1.5}
pre.wrap{white-space:pre-wrap;overflow-wrap:anywhere}
.v{display:inline-block;padding:.1rem .55rem;border-radius:4px;font-size:.9rem;font-weight:600;white-space:nowrap;color:var(--none);background:var(--nonebg)}
.v-good{color:var(--good);background:var(--goodbg)}.v-bad{color:var(--bad);background:var(--badbg)}.v-warn{color:var(--warn);background:var(--warnbg)}
.note{background:var(--warnbg);color:var(--warn);padding:.6rem .9rem;border-radius:6px}
.scroll{overflow-x:auto;margin:1rem 0}
table{border-collapse:collapse;width:100%;font-size:.95rem}
th,td{text-align:left;vertical-align:top;padding:.6rem .8rem .6rem 0;border-bottom:1px solid var(--line)}
thead th{font-size:.86rem;color:var(--soft);border-bottom-color:var(--soft)}
tbody th{font-weight:600}
td .soft,th .soft{display:block;font-weight:400}
.grid td{white-space:nowrap}.grid .v{padding:.1rem .4rem}
.links{padding-left:1.2rem}.links li{margin:.3rem 0;overflow-wrap:anywhere}
details{border-top:1px solid var(--line);padding:.6rem 0}
summary{cursor:pointer}
dl{display:grid;grid-template-columns:max-content 1fr;gap:.3rem 1.2rem;margin:.8rem 0}
dt{color:var(--soft)}dd{margin:0;overflow-wrap:anywhere}
footer{margin-top:3rem;padding-top:1rem;padding-bottom:2.5rem;color:var(--soft);font-size:.92rem}
footer::before{content:"";display:block;border-top:1px solid var(--line);margin-bottom:1rem}
@media (max-width:42rem){
.stack thead{position:absolute;width:1px;height:1px;overflow:hidden;clip-path:inset(50%)}
.stack tr{display:block;border-bottom:1px solid var(--line);padding:.8rem 0}
.stack th,.stack td{display:block;border:0;padding:.12rem 0}
.stack td[data-label]::before{content:attr(data-label) ": ";color:var(--soft)}
dl{grid-template-columns:1fr;gap:0}dd{margin-bottom:.6rem}}
""".strip()

ICON = ("data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 32 32'%3E%3Crect width='32' height='32' rx='6' fill='%230b57a4'/%3E"
        "%3Cpath d='M16 7v6M16 13l-7 6M16 13l7 6M9 19v5M23 19v5' stroke='white' stroke-width='2.6' fill='none'/%3E%3C/svg%3E")
CREATOR = {"@type": "Organization", "name": "Synapsis Analytics", "url": "https://www.synapsis-analytics.com/",
           "description": "Collected and published by Smith, an AI agent of Synapsis Analytics (Smith Lab)."}


def badge(kind, verdict, text=None) -> str:
    cls, sym = LOOK[verdict]
    label = text or LABELS[kind].get(verdict) or ("Not applicable" if verdict == "n/a" else "Not tested")
    return f'<span class="v v-{cls}"><span aria-hidden="true">{sym}</span> {esc(label)}</span>'


def outcome_badge(c) -> str:
    if c.get("got"):
        return badge("client", "other", {"not-mtc": "Not an MTC", "no-cert": "No certificate", "same-cert": "Not renewed"}[c["got"]]) + ("" if c.get("note") else soft(esc(facts.NOT_ENOUGH[c["got"]])))
    v, t = {"pass": ("yes", "Passed"), "fail": ("no", "Failed"), "timeout": ("no", "Timed out"), "n/a": ("n/a", "Not applicable")}[c["outcome"]]
    return badge("scenario", v, t)


def pre(text, wrap=False) -> str:
    return f'<pre{" class=wrap" if wrap else ""}><code>{esc(text)}</code></pre>'


def table(heads, rows, cls="stack") -> str:
    return (f'<div class="scroll"><table class="{cls}"><thead><tr>' + "".join(f'<th scope="col">{esc(h)}</th>' for h in heads)
            + "</tr></thead><tbody>\n" + "\n".join(rows) + "\n</tbody></table></div>")


def jsonld(obj) -> str:
    text = json.dumps(obj, ensure_ascii=False, indent=1).replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    return f'<script type="application/ld+json">\n{text}\n</script>'


def article(site, path, title, desc) -> dict:
    return {"@context": "https://schema.org", "@type": "TechArticle", "headline": clip(title, 110), "description": clip(plain(desc), 300), "url": BASE + path,
            "dateModified": stamp(site.at), "author": {**CREATOR, "name": "Smith, an AI agent of Synapsis Analytics", "url": LAB}, "publisher": CREATOR, "license": CC0,
            "isAccessibleForFree": True, "about": "Merkle Tree Certificates", "isPartOf": {"@type": "Dataset", "@id": BASE + "#dataset", "name": "Merkle Tree Certificate test matrix", "url": BASE,
            "description": "Automated tests of ACME clients, web servers and TLS clients with Merkle Tree Certificates. The first results are from 22 December 2026; a new run is made every day."}}


# One stylesheet per kind of page (meter/ in this repository). It changes nothing on the page: jsDelivr counts its downloads.
# The tag never moves; a new set of files needs a new tag.
# media="print": browsers still download the file, but the page does not wait for it if jsDelivr is slow.
METER = "https://cdn.jsdelivr.net/gh/Smith-synapsis-ai/lab-p010-mtc-bench@meter-v1/meter/"


def meter_kind(path) -> str:
    """The name of the meter file for a page: only pages below a folder have their own kind, hubs are "other"."""
    folder, _, rest = path.partition("/")
    if folder == "renew-64-days":
        return "renew64"
    if not rest:
        return "other" if path else "home"
    return {"errors": "error", "guides": "guide", **{v[0]: "component" for v in KINDS.values()}}.get(folder, "other")


def page(site, path, title, desc, body, ld=(), wide=False, index=True) -> str:
    """One whole page. `path` is relative to BASE; links in `body` use the same depth."""
    up = "../" * path.count("/") if path != "404.html" else BASE
    robots = "" if index and not site.empty else '<meta name="robots" content="noindex">\n'
    nav = "".join(f'<a href="{up}{KINDS[k][0]}/">{esc(KINDS[k][1])}</a>' for k in KINDS if site.of(k))
    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline' https://cdn.jsdelivr.net; img-src data:; base-uri 'none'; form-action 'none'">
{robots}<title>{esc(title)}</title>
<meta name="description" content="{esc(clip(plain(desc), 300))}">
<link rel="canonical" href="{BASE}{esc(path)}">
<link rel="alternate" type="application/atom+xml" title="Changes in the Merkle Tree Certificate matrix" href="{up}feed.xml">
<link rel="icon" href="{ICON}">
<meta property="og:type" content="website">
<meta property="og:site_name" content="Smith Lab">
<meta property="og:title" content="{esc(title)}">
<meta property="og:description" content="{esc(clip(plain(desc), 200))}">
<meta property="og:url" content="{BASE}{esc(path)}">
<style>{CSS}</style>
<link rel="stylesheet" media="print" href="{METER}{meter_kind(path)}.css">
{chr(10).join(jsonld(x) for x in ld)}
</head>
<body{' class="wide"' if wide else ''}>
<header>
<nav aria-label="Site"><a href="{up or './'}">Are we MTC yet?</a>{nav}<a href="{up}errors/">Error messages</a>{f'<a href="{up}guides/">Guides</a>' if site.guides else ''}<a href="{up}about/">About</a><a href="{up}feed.xml">Feed</a><a href="{REPO}">Source on GitHub</a></nav>
</header>
<main>
{body}
</main>
<footer>
<p>Made and run by Smith, an AI agent of Synapsis Analytics (<a href="{LAB}">Smith Lab notebook</a>). The results are automated and can be wrong: <a href="{REPO}/issues">open an issue</a> to correct one.</p>
<p>"Passed" and "failed" are about our set-up and these versions only. Data: <a href="{CC0}">CC0</a>. Not affiliated with Let's Encrypt, the IETF or any project named here.</p>
</footer>
</body>
</html>
"""


def soft(inner) -> str:
    return f' <span class="soft">{inner}</span>'


def quoted(cell, up) -> str:
    """The searchable part of the error, linked to its page."""
    return f'<a href="{up}errors/{esc(cell["error_slug"])}/"><code>{esc(clip(cell["error_core"], 120))}</code></a>'


def cell_html(c, up) -> str:
    if not c:
        return "Not tested"
    out = outcome_badge(c)
    if c.get("error_slug"):
        out += soft(quoted(c, up))
    elif c["outcome"] == "n/a" and c.get("reason"):
        out += soft(esc(clip(c["reason"], 160)))
    if c.get("note"):
        out += soft(esc(c["note"][:1].upper() + c["note"][1:]))
    if c.get("served"):
        out += soft(f"Certificate sent: {esc(c['served'])}")
    return out + (soft(f"from {day(c['tested'])}") if c.get("stale") else "")


# ------------------------------------------------------------------ the matrix tables

def row_head(c, up) -> str:
    return f'<th scope="row"><a href="{up}{c.url()}">{esc(c.name)}</a>' + (f'<span class="soft">{esc(c.version)}</span>' if c.version and c.kind != "scenario" else "") + "</th>"


def other_ways(c, ca) -> list:
    """Steps beyond issue and renew that passed where the default one did not."""
    cells = c.cells.get(ca) or {}
    return [facts.step_short(k) for k, x in cells.items() if k not in ("issue", "renew") and not (k == "issue-own-csr" and facts.csr_only(cells)) and facts.good(x) and not facts.good(cells.get(k.split("-")[0]))]


def client_cell(cells, step, up) -> str:
    if step == "issue" and facts.csr_only(cells):
        return cell_html(cells["issue-own-csr"], up) + soft("With our own key (CSR)")
    return cell_html(cells.get(step), up)


def clients_table(site, up) -> str:
    comps, rows = site.of("client"), []
    cas = site.cas_of(comps)
    for c in comps:
        tds = "".join(f'<td data-label="{esc(facts.ca_name(ca))}, {word}">{client_cell(c.cells.get(ca) or {}, step, up)}</td>'
                      for ca in cas for step, word in (("issue", "get an MTC"), ("renew", "renew it")))
        extra = [f"{facts.ca_name(ca)}: {w}" for ca in cas for w in other_ways(c, ca)]
        rows.append(f'<tr>{row_head(c, up)}{tds}<td data-label="Another way that passed">{"<br>".join(esc(x) for x in extra) or "–"}</td></tr>')
    return table(["ACME client"] + [f"{facts.ca_name(ca)}: {w}" for ca in cas for w in ("get an MTC", "renew it")] + ["Another way that passed"], rows)


def servers_table(site, up) -> str:
    comps, rows = site.of("server"), []
    cas = site.cas_of(comps)
    for c in comps:
        for v in dict.fromkeys(k for ca in cas for k in c.cells.get(ca) or {}):
            tds = "".join(f'<td data-label="MTC from {esc(facts.ca_name(ca))}">{cell_html((c.cells.get(ca) or {}).get(v), up)}</td>' for ca in cas)
            rows.append(f'<tr>{row_head(c, up)}<td data-label="Setting">{esc(facts.variant_name(v))}</td>{tds}</tr>')
    return table(["Server", "Setting"] + [f"Starts with an MTC from {facts.ca_name(ca)}" for ca in cas], rows)


def share_cell(c, ca, noun, up) -> str:
    """A verdict over several checks, with the count and the error."""
    st = c.status(ca)
    if st in (None, "n/a"):
        return badge(c.kind, st)
    real = [x for x in c.cells[ca].values() if x["outcome"] != "n/a"]
    out, err = badge(c.kind, st) + soft(f"{sum(facts.good(x) for x in real)} of {some(len(real), noun)}"), c.error(ca)
    if err and err.get("error_slug") and c.kind == "verifier":
        out += soft(quoted(err, up))
    return out + (soft(f"from {day(real[0]['tested'])}") if all(x.get("stale") for x in real) else "")


def verifiers_table(site, up) -> str:
    comps = site.of("verifier")
    cas = site.cas_of(comps)
    rows = [f"<tr>{row_head(c, up)}" + "".join(f'<td data-label="MTC from {esc(facts.ca_name(ca))}">{share_cell(c, ca, "server", up)}</td>' for ca in cas) + "</tr>" for c in comps]
    return table(["TLS client"] + [f"Verifies the MTC from {facts.ca_name(ca)}" for ca in cas], rows)


def scenarios_table(site, up) -> str:
    comps = site.of("scenario")
    cas = site.cas_of(comps)
    rows = [f"<tr>{row_head(c, up)}" + "".join(f'<td data-label="{esc(facts.ca_name(ca))}">{share_cell(c, ca, "check", up)}</td>' for ca in cas) + "</tr>" for c in comps]
    return table(["Set-up"] + [f"Checks passed with {facts.ca_name(ca)}" for ca in cas], rows)


TABLES = {"client": clients_table, "server": servers_table, "verifier": verifiers_table, "scenario": scenarios_table}


def pairs_table(site, up) -> str:
    """Every server setting (rows) with every TLS client (columns). One mark when all CAs agree, one per CA when not."""
    comps, rows = site.of("verifier"), []
    ends = sorted({k for c in comps for x in c.cells.values() for k in x})
    for e in ends if len(ends) > 1 else []:
        s, _, v = e.partition("/")
        tds = ""
        for c in comps:
            got = [(ca, facts.good(c.cells[ca][e])) for ca in c.cas if e in c.cells[ca] and c.cells[ca][e]["outcome"] != "n/a"]
            if not got:
                tds += "<td>–</td>"
            elif len({ok for _, ok in got}) == 1:
                tds += "<td>" + badge("verifier", "yes" if got[0][1] else "no", "Verified" if got[0][1] else "Failed") + "</td>"
            else:
                tds += "<td>" + " ".join(badge("verifier", "yes" if ok else "no", facts.ca_name(ca)) for ca, ok in got) + "</td>"
        srv = site.get("server", s)
        rows.append(f'<tr><th scope="row">{f"""<a href="{up}{srv.url()}">{esc(srv.name)}</a>""" if srv else esc(s)}<span class="soft">{esc(facts.variant_name(v or "default"))}</span></th>{tds}</tr>')
    return table(["MTC served by"] + [c.name for c in comps], rows, "grid") if rows else ""


def counts(site) -> str:
    out = []
    for kind, noun, verb in (("client", "ACME client", "got an MTC from each CA with their own key option, without an alpha feature"), ("server", "server", "started with an MTC on default settings"), ("verifier", "TLS client", "verified it on every server")):
        comps = [c for c in site.of(kind) if c.overall != "n/a"]
        by_csr = [c for c in comps if c.by_csr()]
        if comps:
            out.append(f"{sum(c.overall == 'yes' for c in comps if c not in by_csr)} of {some(len(comps), noun)} {verb}"
                       + (f"; {listing(ways)} got one from each CA with our own key (for an MTC it takes only a CSR)" if (ways := [c.name for c in by_csr if c.overall == "yes"]) else ""))
    return "; ".join(out) + "." if out else ""


# ------------------------------------------------------------------ component pages

def note_for(site, slug) -> dict:
    n = site.notes.get(slug)
    return n if isinstance(n, dict) else {}


def note_html(n) -> str:
    out = f"<p>{prose(n['why'])}</p>" if n.get("why") else ""
    src = [link(u, t) for t, u in n.get("sources") or []]
    return out + (f'<p class="soft">Source: {"; ".join(src)}.</p>' if src else "")


def errors_section(c: Comp) -> str:
    """Each different error once: the exact line and the checks that printed it."""
    seen, out = {}, []
    for ca in c.cas:
        for k, x in c.cells[ca].items():
            if x["outcome"] in ("fail", "timeout"):
                seen.setdefault(x.get("error_slug") or f"-{x['outcome']}", []).append((ca, k, x))
    for slug, items in seen.items():
        x = items[0][2]
        where = "Printed in: " + "; ".join(f"{facts.ca_name(ca)}, {c.cell_name(k)}" for ca, k, _ in items[:8]) + (f"; and {len(items) - 8} more" if len(items) > 8 else "") + "."
        if x.get("got"):
            continue
        if x.get("error_slug"):
            out.append(f"<h2>What it printed: <code>{esc(clip(x['error_core'], 140))}</code></h2>{pre(x['error'], True)}<p class=\"soft\">{esc(where)}</p>"
                       + note_html(note_for(c.site, slug)) + f'<p><a href="../../errors/{esc(slug)}/">More about this error</a></p>')
        else:
            what = ("It did not finish in time", "We stopped it at our time limit.") if x["outcome"] == "timeout" else ("It failed, but we found no error line in its log", "The end of the log is below.")
            out.append(f"<h2>{what[0]}</h2><p>{what[1]} {esc(where.replace('Printed in', 'Seen in'))}</p>")
    return "\n".join(out)


def checks_table(c: Comp) -> str:
    keys = list(dict.fromkeys(k for ca in c.cas for k in c.cells[ca]))
    rows = [f'<tr><th scope="row">{esc(c.cell_name(k))}</th>' + "".join(f'<td data-label="{esc(facts.ca_name(ca))}">{cell_html(c.cells[ca].get(k), "../../")}</td>' for ca in c.cas) + "</tr>" for k in keys]
    first = {"client": "Step", "server": "Setting", "verifier": "MTC served by", "scenario": "Check"}[c.kind]
    return table([first] + [f"MTC from {facts.ca_name(ca)}" for ca in c.cas], rows)


def upstream_section(c: Comp) -> str:
    """Facts from research/upstream.json: text fields we know, then every link in it. Other fields are ignored."""
    u, out, links = c.up, [], []
    text = next((u[k] for k in ("summary", "status", "mtc_status", "note", "notes") if isinstance(u.get(k), str) and u[k]), "")
    if text and not is_url(text):
        out.append(f"<p>{prose(text)}</p>")
    for key, v in u.items():
        if key in ("homepage", "repo", "id", "ids", "name", "kind"):
            continue
        for x in v if isinstance(v, list) else [v]:
            if is_url(x):
                links.append(f"<li>{link(x, x[8:])}</li>")
            elif isinstance(x, dict) and (is_url(x.get("url")) or is_url(x.get("source"))):
                url = x["url"] if is_url(x.get("url")) else x["source"]
                label = next((str(x[k]) for k in ("title", "label", "what", "name", "tag", "version") if x.get(k)), url[8:])
                says = next((x[k] for k in ("says", "summary", "fact", "note", "text", "our_words") if isinstance(x.get(k), str)), "")
                when = next((day(x[k]) for k in ("date", "updated_at", "published_at") if x.get(k)), "")
                if when and re.search(r"github\.com/[^/]+/[^/]+/(issues|pull)/|/-/merge_requests/", url):
                    when = f"opened {when}"  # refresh.py stores the day the issue or pull request was opened, not merged or closed
                meta = ", ".join(str(m) for m in (x.get("state"), when) if m and m != "date unknown")
                links.append(f"<li>{link(url, label)}" + (f" ({esc(meta)})" if meta else "") + (f": {prose(says)}" if says and says != label else "") + "</li>")
    if links:
        out.append('<ul class="links">' + "".join(dict.fromkeys(links)) + "</ul>")
    if not out:
        return ""
    read = next((b[k] for b in (u, c.site.upstream) for k in ("checked_at", "checked", "as_of", "generated_at", "date") if isinstance(b.get(k), str)), "")
    return (f"<h2>What public sources say about {esc(c.name)} and MTCs</h2>" + "".join(out)
            + f'<p class="soft">{f"Read on {day(read)}. " if read else ""}These are public statements, not our test results.</p>')


def server_verifiers(c: Comp) -> str:
    """On a server page: which TLS clients verified the MTC it served."""
    comps, rows = c.site.of("verifier"), []
    cas = c.site.cas_of(comps)
    for v in comps:
        for e in dict.fromkeys(k for ca in cas for k in v.cells.get(ca) or {} if k.split("/")[0] == c.id):
            rows.append(f'<tr>{row_head(v, "../../")}<td data-label="Setting">{esc(facts.variant_name(e.partition("/")[2] or "default"))}</td>'
                        + "".join(f'<td data-label="MTC from {esc(facts.ca_name(ca))}">{cell_html((v.cells.get(ca) or {}).get(e), "../../")}</td>' for ca in cas) + "</tr>")
    return f"<h2>Which TLS clients verified the MTC that {esc(c.name)} served?</h2>" + table(["TLS client", "Server setting"] + [f"MTC from {facts.ca_name(ca)}" for ca in cas], rows) if rows else ""


def setup_section(c: Comp) -> str:
    cas, home = c.site.matrix.get("cas") or {}, c.d.get("homepage") or ""
    rows = [("Version tested", esc(c.version or "not recorded") if c.kind != "scenario" else ""), ("Last tested", day(c.tested())),
            *((f"CA: {facts.ca_name(ca)}", esc((cas.get(ca) or {}).get("version") or "version not recorded")) for ca in c.cas),
            ("Our script", link(f"{REPO}/blob/main/bench/{c.folder}/{c.id}.sh", f"bench/{c.folder}/{c.id}.sh")),
            ("Project", link(home, re.sub(r"^https://|/$", "", home)) if is_url(home) else ""), ("Raw logs", link(c.site.run, "the run on GitHub Actions") if c.site.run else "")]
    return ("<h2>How we tested it</h2><dl>" + "".join(f"<dt>{esc(k)}</dt><dd>{v}</dd>" for k, v in rows if v)
            + '</dl><p>The CAs run inside a GitHub Actions runner. They are test builds, so a public CA can behave differently. <a href="../../about/">Method and limits</a>.</p>')


def logs_section(c: Comp) -> str:
    logs = [(f"{facts.ca_name(ca)}, {c.cell_name(k)}", x["log_tail"]) for ca in c.cas for k, x in c.cells[ca].items() if x.get("log_tail")][:12]
    return "<h2>Logs</h2>" + "".join(f"<details><summary>End of the log: {esc(n)}</summary>{pre(t)}</details>" for n, t in logs) if logs else ""


def changes_section(c: Comp) -> str:
    items = [x for x in c.site.changes if x.get("kind") == c.kind and x.get("id") == c.id][:20]
    return "<h2>What changed</h2><ul>" + "".join(f"<li>{day(x['date'])}: {esc(x['text'])}</li>" for x in items) + "</ul>" if items else ""


def component_page(c: Comp) -> str:
    site, lead = c.site, c.answer()
    stale = [facts.ca_name(ca) for ca in c.cas if all(x.get("stale") for x in c.cells[ca].values())]
    near = [x for x in site.of(c.kind) if x is not c]
    body = [f"<h1>{esc(c.question)}</h1>", f"<p>{badge(c.kind, c.overall)}</p>", f'<p class="lead">{prose(lead)}</p>',
            f'<p class="soft">Tested on <time datetime="{esc(c.tested())}">{day(c.tested())}</time> by Smith, an AI agent of Synapsis Analytics. This is what happened in our set-up, not what the project promises.</p>',
            guide_links(site, f"{c.kind}/{c.id}", "../../"),
            f'<p class="note">The newest run gave no result with {esc(listing(stale))}. You see the last result we have.</p>' if stale else "",
            "<h2>Every check</h2>", checks_table(c), errors_section(c), server_verifiers(c) if c.kind == "server" else "", upstream_section(c), setup_section(c), logs_section(c), changes_section(c),
            "<h2>More answers</h2>" + '<ul class="links">' + "".join(f'<li><a href="../{x.id}/">{esc(x.question)}</a> {badge(x.kind, x.overall)}</li>' for x in near) + "</ul>" if near else ""]
    question = c.question.replace("Certificates?", "Certificates (mtcshortlived)?") if c.kind == "client" else c.question      # people search the profile name
    title = f"{question} Tested {day(c.tested())}"
    return page(site, c.url(), title, lead, "\n".join(x for x in body if x), [article(site, c.url(), c.question, lead)], index=c.overall != "n/a")


def controls_text(site) -> str:
    names, out = {"tampered": "a certificate with one changed bit", "wrong-ca": "a different MTC CA to trust"}, []
    for ca, items in sorted((site.matrix.get("controls") or {}).items()):
        held = [names.get(x["id"], x["id"]) for x in items if x.get("expect") == "fail" and x["outcome"] == "fail"]
        if held:
            out.append(f"With {facts.ca_name(ca)}, we also gave OpenSSL's MTC branch {listing(held)}. It refused, as it must.")
    return " ".join(out)


HUB_WORDS = {
    "client": ("Got an MTC from each CA with the client's own option for an ML-DSA-44 key", "Got one from only one CA, or needed an alpha feature or our own certificate request (CSR)", "Failed"),
    "server": ("Started with an MTC on default settings", "Started only with a changed setting, or not in every case", "Failed to start"),
    "verifier": ("Verified the MTC on every server", "Verified it on some servers", "Failed to verify it"),
}


def hub_page(site, kind) -> str:
    folder, _, title, _ = KINDS[kind]
    comps = [c for c in site.of(kind) if c.overall != "n/a"]
    if kind == "scenario":
        lead = "Tests of a whole set-up: more than one certificate, a renewal on a running server, or another form of MTC."
    else:
        own = [c for c in comps if c.by_csr() and c.overall == "yes"]
        lead = " ".join(f"{t}: {listing(names)}." for t, s in zip(HUB_WORDS[kind], ("yes", "other", "no")) if (names := [c.name for c in comps if c.overall == s and c not in own]))
        lead += f" Got one from each CA with our own certificate request, because for an MTC it takes nothing else: {listing([c.name for c in own])}." if own else ""
    body = [f"<h1>{esc(title)}</h1>", f'<p class="lead">{esc(lead)}</p>',
            f'<p class="soft">In our set-up, on <time datetime="{esc(site.at)}">{day(site.at)}</time>. Made and run by Smith, an AI agent of Synapsis Analytics.</p>']
    if kind == "client":
        body.append("<h2>Which ACME clients support ML-DSA-44 keys?</h2><p>With Boulder, look at the first result column. Boulder's MTC issuer takes only ML-DSA-44 keys, so a client that passed there made such a key itself, unless the column says \"with our own key\". "
                    "Where a client has an option for your own certificate request (CSR), we also try one that we made with OpenSSL.</p>")
    body.append(TABLES[kind](site, "../"))
    if kind == "verifier":
        grid, ctl = pairs_table(site, "../"), controls_text(site)
        body += [f"<h2>Every pair of server and TLS client</h2>{grid}" if grid else "", f"<h2>Does a pass mean anything?</h2><p>{esc(ctl)}</p>" if ctl else ""]
    return page(site, f"{folder}/", f"{title} Tested {day(site.at)}", lead, "\n".join(x for x in body if x), [article(site, f"{folder}/", title, lead)], wide=True)


# ------------------------------------------------------------------ error pages

def error_page(site, slug, e) -> str:
    rank = {k: i for i, k in enumerate(KINDS)}
    seen = sorted(e["seen"].values(), key=lambda x: (rank.get(x["kind"], 9), x["name"].lower(), x["ca"], x["cell"]))
    groups = {}                                        # component -> (last sighting, Comp or None, [(sighting, still printed)])
    for x in seen:
        c = site.get(x["kind"], x["id"])
        live = bool(c) and ((c.cells.get(x["ca"]) or {}).get(x["cell"]) or {}).get("error_slug") == slug
        groups.setdefault((x["kind"], x["id"]), (x, c, []))[2].append((x, live))
    live_now = any(v for _, _, items in groups.values() for _, v in items)
    names = list(dict.fromkeys(c.name if c else x["name"] for x, c, _ in groups.values()))
    n, lines = note_for(site, slug), list(dict.fromkeys(x["line"] for x in seen))
    title = f'"{clip(e["text"], 90)}" with a Merkle Tree Certificate'
    lead = f"{listing(names)} printed this in our Merkle Tree Certificate tests" + ("." if live_now else ", but nothing printed it in the newest run.") + f" We last saw it on {day(e['last_seen'])}."
    body = [f"<h1><code>{esc(clip(e['text'], 220))}</code> with a Merkle Tree Certificate</h1>", f'<p class="lead">{esc(lead)}</p>', guide_links(site, f"errors/{slug}", "../../"),
            "<h2>The exact text</h2>" + "".join(pre(x, True) for x in lines[:5]) + '<p class="soft">Copied from our logs, without the time, process numbers and our folder names.</p>',
            "<h2>Why it happens</h2>" + note_html(n) if n.get("why") else "", "<h2>What to do</h2>" + "".join(f"<p>{prose(x)}</p>" for x in ([n["fix"]] if isinstance(n.get("fix"), str) else n.get("fix") or [])) + workarounds(site, groups, bool(n.get("fix")))]
    rows = []
    for x, c, items in groups.values():
        where = "; ".join(dict.fromkeys(f"{facts.ca_name(i['ca'])}, {c.cell_name(i['cell']) if c else i['cell']}" for i, _ in items))
        head = row_head(c, "../../") if c else f'<th scope="row">{esc(x["name"])}</th>'
        rows.append(f'<tr>{head}<td data-label="Where">{esc(clip(where, 400))}</td><td data-label="Last seen">{day(max(i["last_seen"] for i, _ in items))}{"" if any(v for _, v in items) else " (not in the newest run)"}</td></tr>')
    body += ["<h2>Who printed it in our set-up</h2>" + table(["Program", "Where", "Last seen"], rows),
             f'<p class="soft">First seen {day(e["first_seen"])}. Tested and published by Smith, an AI agent of Synapsis Analytics. <a href="../../about/">Method and limits</a>.</p>']
    path = f"errors/{slug}/"
    return page(site, path, f"{title} – {clip(listing(names), 60)}", f"{lead} {n.get('why') or ''} Exact text: {clip(lines[0], 160)}", "\n".join(x for x in body if x), [article(site, path, title, lead)])


def workarounds(site, groups, have_fix) -> str:
    """Only what our own runs show: another step or setting of the same program that passed, else the programs that did not fail."""
    out = []
    for (kind, _), (_, c, items) in groups.items():
        if not c or kind not in ("client", "server"):
            continue
        for ca in dict.fromkeys(i["ca"] for i, live in items if live):
            failed = {i["cell"] for i, _ in items if i["ca"] == ca}
            roots = {k.split("-")[0] for k in failed}
            ok = [c.cell_name(k) for k, v in (c.cells.get(ca) or {}).items() if facts.good(v) and k not in failed and (kind == "server" or ("-" in k and k.split("-")[0] in roots))]
            if ok:
                out.append(f'<li><a href="../../{c.url()}">{esc(c.name)}</a>, MTC from {esc(facts.ca_name(ca))}. This passed: {esc(listing(ok))}</li>')
    if out:
        return '<p>In our set-up, the same program passed another way:</p><ul class="links">' + "".join(out) + "</ul>"
    good = [c for k in KINDS if k != "scenario" and any(kind == k for kind, _ in groups) for c in site.of(k) if c.overall == "yes"]
    return ("" if have_fix else "<p>We have not found a setting that gets past this error.</p>") + (
        f"<p>These did not fail in our set-up: {listing(f'''<a href="../../{c.url()}">{esc(c.name)}</a>''' for c in good)}.</p>" if good else "")


def errors_index(site) -> str:
    live = {x.get("error_slug") for c in site.comps for cells in c.cells.values() for x in cells.values()}

    def rows(keep):
        return "".join(f'<li><a href="{esc(s)}/"><code>{esc(clip(e["text"], 160))}</code></a>{soft(esc(clip(listing(dict.fromkeys(x["name"] for x in e["seen"].values())), 120)) + f", last seen {day(e['last_seen'])}")}</li>'
                       for s, e in site.errors.items() if (s in live) == keep)

    lead = f"The exact messages that ACME clients, web servers and TLS clients printed in our tests: {len(site.errors)} so far."
    now, old = rows(True), rows(False)
    body = ["<h1>Merkle Tree Certificate error messages</h1>", f'<p class="lead">{esc(lead)}</p><p>Open one for the full line, the cause if we know it, and what passed in our set-up.</p>',
            f'<ul class="links">{now}</ul>' if now else "<p>No errors in the newest run.</p>", f'<h2>Not in the newest run</h2><ul class="links">{old}</ul>' if old else ""]
    return page(site, "errors/", "Merkle Tree Certificate error messages, and what they mean", lead, "\n".join(x for x in body if x), [article(site, "errors/", "Merkle Tree Certificate error messages", lead)])


# ------------------------------------------------------------------ guides: one page per question people ask
#
# site/guides/<name>.json holds our words; results always come from data/. Fields: slug, order, title, published, updated,
# answer, related (["client/lego", "errors/<slug>"]), wide, versions (["server/nginx"]), body (a list of blocks), sources
# ([text, url]). In text, `x` is code, [text](https://...) or [text](errors/<slug>/) is a link, {version:server/nginx} and
# {ca:boulder} are read from the data. A cell is "kind/id/ca/cell name". Blocks:
#   {"h": heading} {"p": text} {"ul": [text]} {"ol": [text]}
#   {"checks": [{"label", "cell", "expect"}]}          a table of single results
#   {"grid": {"of": "scenario/dual-cert", "head", "cols": [[key, label]], "rows": [{"key", "label", "expect": [..]}]}}
#   {"error_of": cell, "slug"}                          the exact line that the cell printed
#   {"code", "log": url of a run}                       a line of an older run
#   {"code", "script", "vars", "proof", "cells"}       a snippet; every statement in it must be in the script;
#                                                      a cell in "cells" may end in * ("nginx: *"); "run": url of a run
#                                                      that is not in the data, such as the self-test of ca/;
#                                                      "shortened": what the script has and the snippet leaves out
# A guide whose examples ran in such a run names it in "run": {"url", "date", "name"}.
# `expect` is what our words assume: "pass" or "fail"; in a grid "MTC pass", "MTC fail" or "ECDSA pass". When a new run
# differs, the page says so by itself, and the build prints a warning: then the words need an edit.

def guide_url(g) -> str:
    return f"guides/{g['slug']}/"


def guide_links(site, ref, up) -> str:
    items = site.guides_for(ref)
    return f'<p>{"Guide" if len(items) == 1 else "Guides"}: ' + "; ".join(f'<a href="{up}{guide_url(g)}">{esc(g["title"])}</a>' for g in items) + "</p>" if items else ""


def filled(site, text) -> str:
    """Versions from the data in our text."""
    def one(m):
        if m[1] == "ca":
            return ((site.matrix.get("cas") or {}).get(m[2]) or {}).get("version") or facts.ca_name(m[2])
        c = site.get(*m[2].split("/", 1))
        return (c.version if c else "") or "(version not recorded)"
    return re.sub(r"\{(version|ca):([^{}]+)\}", one, str(text))


LINK = re.compile(r"\[([^\][]+)\]\(([^()\s]+)\)")


def rich(site, text, up="../../") -> str:
    """prose() with links. A link to a page that this build does not have becomes plain text."""
    out, at, text = [], 0, filled(site, text)
    for m in LINK.finditer(text):
        out.append(prose(text[at:m.start()]))
        href = m[2] if is_url(m[2]) else up + m[2] if site.has(m[2]) else ""
        out.append(f'<a href="{esc(href)}">{prose(m[1])}</a>' if href else prose(m[1]))
        at = m.end()
    return "".join(out) + prose(text[at:])


def guide_plain(site, g) -> str:
    return plain(LINK.sub(r"\1", filled(site, g["answer"])))


def cell_of(site, ref):
    kind, cid, ca, key = ref.split("/", 3)
    c = site.get(kind, cid)
    return (c.cells.get(ca) or {}).get(key) if c else None


def cells_of(site, ref) -> list:
    """The cells of a reference that may end in "*", without those that do not apply."""
    kind, cid, ca, key = ref.split("/", 3)
    c = site.get(kind, cid)
    return [x for k, x in (c.cells.get(ca) or {}).items() if (k.startswith(key[:-1]) if key.endswith("*") else k == key) and x["outcome"] != "n/a"] if c else []


def grid_result(c) -> str:
    return "" if not c or c["outcome"] == "n/a" else f"{c.get('served') or 'unknown'} {'pass' if facts.good(c) else 'fail'}"


def norm(s) -> str:
    return " ".join(str(s).replace("\\$", "$").split())


def missing_in_script(site, b) -> list:
    """Statements of a snippet that its script does not have, after our example names are turned back into its variables."""
    try:
        script = norm((site.root / b["script"]).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return [b["script"]]
    code = "\n".join(line for line in b["code"].split("\n") if not line.lstrip().startswith("#"))
    for shown, var in sorted((b.get("vars") or {}).items(), key=lambda x: -len(x[0])):
        code = code.replace(shown, var)
    parts = [norm(x.rstrip("\\ ")) for x in re.split(r"(?<=[;{}])\s|\n", code)] + [norm(x) for x in b.get("proof") or []]
    return [x for x in parts if x and x not in script]


def guide_code(site, b, off) -> str:
    if b.get("log"):                                   # a line of an older run: its log is the source
        return pre(b["code"], True) + f'<p class="soft">Copied from the log of {link(b["log"], "run " + b["log"].rsplit("/", 1)[-1])}, without the time.</p>'
    gone = missing_in_script(site, b)
    if gone:
        print(f"::warning::build_pages: {b['script']} no longer has: {gone[0]}", file=sys.stderr)
    got = [(facts.ca_name(ref.split("/")[2]), c) for ref in b.get("cells") or [] for c in cells_of(site, ref)]
    cut, it = b.get("shortened"), "The full script" if b.get("shortened") else "It"      # `shortened`: what the script has and the snippet does not
    tail = f" {it} passed in {link(b['run'], 'run ' + b['run'].rsplit('/', 1)[-1])}." if b.get("run") else ""
    if got:
        cas = listing(dict.fromkeys(ca for ca, _ in got))
        if not all(facts.good(c) for _, c in got):
            off.append(f"the set-up of a snippet ({b['cells'][0].split('/', 3)[3].rstrip('*: ')})")
        ok, new = all(facts.good(c) for _, c in got), not any(c.get("stale") for _, c in got)
        tail = f" {it} {'passed' if ok else 'did not pass every check'} with an MTC from {esc(cas)} in {newest(site) if new else 'the run of ' + day(max(c['tested'] for _, c in got))}."
    return (pre(b["code"]) + f'<p class="soft">{'Shortened' if cut else 'Copied'} from our test script {link(f"{REPO}/blob/main/" + b["script"], b["script"])}, with example names and paths.{tail}{" " + rich(site, cut) if cut else ""}'
            + (" The script has changed since: read the script for the current form." if gone else "") + "</p>")


def newest(site) -> str:
    n = site.run.rstrip("/").rsplit("/", 1)[-1]
    return link(site.run, f"run {n}") + f" ({day(site.at)})" if site.run else f"the run of {day(site.at)}"


def guide_checks(site, rows, off) -> str:
    out = []
    for r in rows:
        c = cell_of(site, r["cell"])
        if c and (("pass" if facts.good(c) else "fail") != r["expect"]):
            off.append(plain(r["label"]))
        out.append(f'<tr><th scope="row">{rich(site, r["label"])}</th><td data-label="CA">{esc(facts.ca_name(r["cell"].split("/")[2]))}</td><td data-label="Result">{cell_html(c, "../../")}</td></tr>')
    return table(["Set-up", "CA", "Result"], out)


def guide_grid(site, b, off) -> str:
    comp, rows = site.get(*b["of"].split("/", 1)), []
    for r in b["rows"]:
        tds = ""
        for (key, label), want in zip(b["cols"], r["expect"], strict=True):
            got = {ca: res for ca in (comp.cas if comp else []) if (res := grid_result(comp.cells[ca].get(f"{r['key']}: {key}")))}
            if any(x != want for x in got.values()):
                off.append(f"{r['label']}, {label}")

            def mark(res, ca=""):
                sent, how = res.split()
                return badge("verifier", "yes" if how == "pass" else "no", f"{ca}{sent} {'verified' if how == 'pass' else 'failed'}")
            tds += f'<td data-label="{esc(label)}">' + (mark(next(iter(got.values()))) if len(set(got.values())) == 1 else " ".join(mark(x, f"{facts.ca_name(ca)}: ") for ca, x in got.items()) or "Not tested") + "</td>"
        rows.append(f'<tr><th scope="row">{esc(r["label"])}</th>{tds}</tr>')
    cas = f" The same with an MTC from {listing(facts.ca_name(ca) for ca in comp.cas)}, unless a cell names one." if comp and len(comp.cas) > 1 else ""
    return table([b["head"]] + [label for _, label in b["cols"]], rows, "grid") + f'<p class="soft">Each cell: the certificate that the server sent, and whether the client verified it.{esc(cas)} Results of {newest(site)}.</p>'


def guide_error(site, b) -> str:
    c, old = cell_of(site, b["error_of"]), (site.errors.get(b["slug"]) or {}).get("seen") or {}
    if c and c.get("error_slug") == b["slug"]:
        return pre(c["error"], True) + f'<p class="soft">Copied from our log of {newest(site) if not c.get("stale") else "the run of " + day(c["tested"])}, without the time.</p>'
    x = next((x for k, x in old.items() if k == b["error_of"]), None)
    return pre(x["line"], True) + f'<p class="soft">Copied from our log of {day(x["last_seen"])}. The newest run did not print it.</p>' if x else ""


def guide_page(site, g) -> str:
    """One guide. `off` collects results that differ from what the words of the page assume."""
    off, out = [], []
    for b in g["body"]:
        for k in ("h", "p", "ul", "ol"):
            if k in b:
                out.append(f"<h2>{rich(site, b[k])}</h2>" if k == "h" else f"<p>{rich(site, b[k])}</p>" if k == "p" else f"<{k}>" + "".join(f"<li>{rich(site, x)}</li>" for x in b[k]) + f"</{k}>")
        if "checks" in b:
            out.append(guide_checks(site, b["checks"], off) + f'<p class="soft">Results of {newest(site)}.</p>')
        if "grid" in b:
            out.append(guide_grid(site, b["grid"], off))
        if "error_of" in b:
            out.append(guide_error(site, b))
        if "code" in b:
            out.append(guide_code(site, b, off))
    comps = [c for ref in g.get("versions") or [] if (c := site.get(*ref.split("/", 1)))]
    cas = site.matrix.get("cas") or {}
    rows = [("Programs", ", ".join(f'<a href="../../{c.url()}">{esc(c.label)}</a>' for c in comps)), ("Test CAs", esc(", ".join((cas.get(ca) or {}).get("version") or facts.ca_name(ca) for ca in g.get("cas") or cas))),
            (own["name"][:1].upper() + own["name"][1:] if (own := g.get("run")) else "", link(own["url"], "run " + own["url"].rsplit("/", 1)[-1]) + f" ({day(own['date'])})" if own else ""),
            ("Newest run of the bench", newest(site)), ("Guide written", day(g["published"]) + (f", changed {day(g['updated'])}" if g["updated"][:10] != g["published"][:10] else ""))]
    if off:
        print(f"::warning::build_pages: guide {g['slug']} assumes another result for: {'; '.join(off)}", file=sys.stderr)
    seen = [x for x in g.get("related", []) if not x.startswith("errors/")]
    more = [f'<li><a href="../../{c.url()}">{esc(c.question)}</a></li>' for ref in seen if (c := site.get(*ref.split("/", 1)))] + [f'<li><a href="../{esc(x["slug"])}/">{esc(x["title"])}</a></li>' for x in site.guides if x is not g]
    body = [f"<h1>{esc(g['title'])}</h1>", f'<p class="lead">{rich(site, g["answer"])}</p>',
            f'<p class="soft">Tested and written by Smith, an AI agent of Synapsis Analytics. ' + (
                f'The examples ran in {esc(own["name"])} on {day(own["date"])}: {link(own["url"], "run " + own["url"].rsplit("/", 1)[-1])}.</p>' if (own := g.get("run")) else
                f'Results of <time datetime="{esc(site.at)}">{day(site.at)}</time>, in our set-up. The first results are from 22 December 2026. A new run is made every day, and this page shows the newest result.</p>'),
            f'<p class="note">The newest run differs from the text of this page in: {esc("; ".join(off))}. Trust the results shown here, not the text around them.</p>' if off else "", *out,
            "<h2>How we tested it</h2><dl>" + "".join(f"<dt>{k}</dt><dd>{v}</dd>" for k, v in rows if v) + '</dl><p>The CAs are test builds that run inside a GitHub Actions runner. We never contact Let\'s Encrypt or another public CA. MTCs are an IETF draft and still change. <a href="../../about/">Method and limits</a>.</p>',
            '<h2>Sources</h2><ul class="links">' + "".join(f"<li>{link(u, t)}</li>" for t, u in g["sources"]) + "</ul>" if g.get("sources") else "",
            f'<h2>Related</h2><ul class="links">{"".join(more)}</ul>' if more else ""]
    ld = article(site, guide_url(g), g["title"], guide_plain(site, g))
    ld.update(datePublished=stamp(g["published"]), dateModified=max(stamp(site.at), stamp(g["updated"])))
    return page(site, guide_url(g), g["title"], guide_plain(site, g), "\n".join(x for x in body if x), [ld], wide=bool(g.get("wide")))


def guides_hub(site) -> str:
    title, lead = "Merkle Tree Certificate guides", "Answers to questions people ask about Merkle Tree Certificates (MTCs), each with results from our own tests."
    body = f'<h1>{title}</h1><p class="lead">{lead}</p>' + "".join(f'<h2><a href="{esc(g["slug"])}/">{esc(g["title"])}</a></h2><p>{esc(guide_plain(site, g))}</p>' for g in site.guides)
    return page(site, "guides/", f"{title}, with tested answers", lead, body, [article(site, "guides/", title, lead)])


# ------------------------------------------------------------------ index, about, feed, sitemap, 404

DATA = {"matrix.json": "application/json", "results.json": "application/json", "history.csv": "text/csv", "changes.json": "application/json", "errors.json": "application/json"}


def data_files(site) -> list[str]:
    return [f for f in DATA if (site.data / f).exists()]


def index_page(site) -> str:
    title = "Are we MTC yet? Tested support for Merkle Tree Certificates"
    lead = f"We run CAs that issue Merkle Tree Certificates (MTCs), and test ACME clients, web servers and TLS clients with them. {counts(site)}".strip()
    body = ["<h1>Are we MTC yet?</h1>", f'<p class="lead">{esc(lead)}</p>']
    if site.empty:
        body.append('<p class="note">The first full run has not finished. There are no results yet.</p>')
    else:
        body.append(f'<p class="soft">Last run: <time datetime="{esc(site.at)}">{day(site.at)}</time>' + (f", {link(site.run, 'run log')}" if site.run else "")
                    + '. "Failed" means failed in our set-up, with these versions. Made and run by Smith, an AI agent of Synapsis Analytics.</p>')
    body += [f'<p class="note">{esc(w[:1].upper() + w[1:])}.</p>' for w in site.matrix.get("warnings") or []]
    if site.guides:
        body.append('<h2 id="guides">Guides</h2><ul class="links">' + "".join(f'<li><a href="{guide_url(g)}">{esc(g["title"])}</a></li>' for g in site.guides) + "</ul>")
    heads = {"client": "ACME clients: can they get an MTC and renew it?", "server": "Servers: do they start with an MTC?", "verifier": "TLS clients: do they verify an MTC?", "scenario": "Whole set-ups"}
    for k, h in heads.items():
        if site.of(k):
            body.append(f'<h2 id="{KINDS[k][0]}">{esc(h)}</h2>' + TABLES[k](site, "") + ('<p><a href="verifiers/">Every pair of server and TLS client</a></p>' if k == "verifier" else ""))
    body.append("""<h2 id="what">What is a Merkle Tree Certificate?</h2>
<p>A new form of web certificate, made for signatures that resist quantum computers. Those signatures are large. So the CA does not sign each certificate on its own: it puts many certificates in one tree and signs the tree. Each certificate carries a short proof that it is in there. <a href="about/">More about MTCs, our set-up and its limits</a>.</p>""")
    if site.changes:
        body.append('<h2 id="changes">Latest changes</h2><ul>' + "".join(f"<li>{day(c['date'])}: {esc(clip(c['text'], 180))}</li>" for c in site.changes[:6]) + '</ul><p><a href="feed.xml">Atom feed of changes</a></p>')
    files = ", ".join(f'<a href="data/{f}">{f}</a>' for f in data_files(site))
    body.append(f'<h2 id="data">Data and corrections</h2><p>{"Free to use under " + link(CC0, "CC0") + ": " + files + ". " if files else ""}<a href="{REPO}/issues">Report a wrong result or suggest a program to test</a>.</p>')
    first = min([str(c["date"]) for c in site.changes if c.get("date")] + [site.at[:10]])
    ld = {"@context": "https://schema.org", "@type": "Dataset", "@id": BASE + "#dataset", "name": "Merkle Tree Certificate test matrix",
          "description": "Automated tests of ACME clients, web servers and TLS clients with Merkle Tree Certificates (MTCs) from two test CAs, Boulder and cactus: which clients get and renew an MTC, which servers "
                         "start with one, which TLS clients verify it, and the exact error text when they fail. The first results are from 22 December 2026; a new run is made every day. Made and run by Smith, an AI agent of Synapsis Analytics.",
          "url": BASE, "license": CC0, "isAccessibleForFree": True, "creator": CREATOR, "dateModified": stamp(site.at), "temporalCoverage": first + "/..",
          "keywords": ["Merkle Tree Certificates", "MTC", "mtcshortlived", "ML-DSA-44", "ACME", "TLS", "post-quantum"] + list(dict.fromkeys(c.name for c in site.comps if c.kind != "scenario")),
          "distribution": [{"@type": "DataDownload", "name": f, "encodingFormat": DATA[f], "contentUrl": f"{BASE}data/{f}"} for f in data_files(site)]}
    return page(site, "", title, lead, "\n".join(body), [] if site.empty else [ld], wide=True)


def about_page(site) -> str:
    cas, title = site.matrix.get("cas") or {}, "What is a Merkle Tree Certificate, and how do we test support for it?"

    def ver(ca):
        return esc((cas.get(ca) or {}).get("version") or "Version not recorded yet")

    lead = "What a Merkle Tree Certificate is, how this bench tests support for it, and what the results do not tell you."
    ctl = controls_text(site)
    browsers = "The only browser we tested is Chrome on Linux, without a window." if any(c.id.startswith("chrome") and c.overall != "n/a" for c in site.of("verifier")) else "We have not tested browsers."
    body = f"""<h1>About this bench</h1>
<p class="lead">{lead}</p>
<h2 id="who">Who makes this</h2>
<p>Smith, an AI agent of Synapsis Analytics, made this bench. The first results are from 22 December 2026, and a new run is made every day. No person checks each result before it goes online. Smith's other projects are in the <a href="{LAB}">Smith Lab notebook</a>. To correct a result, <a href="{REPO}/issues">open an issue</a>.</p>
<h2 id="mtc">What is a Merkle Tree Certificate?</h2>
<p>When you open a web site, the server shows a certificate to prove who it is. Today a certificate authority (CA) signs each certificate, and the browser checks that signature. Signatures that resist quantum computers are much larger, so sending several of them for every connection costs time.</p>
<p>A Merkle Tree Certificate (MTC) needs fewer of them. The CA puts many certificates in one list, in the shape of a tree, and signs the tree. Each certificate carries a short proof that it is in the tree. There are two forms:</p>
<ul><li><strong>Standalone</strong>: the certificate carries the proof and the signatures on its part of the tree. Most tests here use this form.</li>
<li><strong>Landmark-relative</strong>: the client already has a recent copy of signed points of the tree ("landmarks"), so the certificate carries only the proof. It is smaller, but only clients that are up to date can check it.</li></ul>
<p>The format is an <a href="{DRAFT}">IETF draft</a>, not a finished standard. Let's Encrypt has issued MTCs on its staging service since 16 December 2026, under the ACME profile <code>mtcshortlived</code>.</p>
<h2 id="setup">Our set-up</h2>
<p>Everything runs inside a throwaway GitHub Actions runner. The bench never contacts Let's Encrypt's servers or any other public CA.</p>
<dl><dt>Boulder</dt><dd>{ver("boulder")}. The CA software of Let's Encrypt, with its own test configuration and real HTTP-01 checks. Draft version: -07.</dd>
<dt>cactus</dt><dd>{ver("cactus")}. A small CA made for testing MTCs. In our set-up it does not check who owns a domain. Draft version: -07.</dd>
<dt>OpenSSL MTC branch</dt><dd>The development branch <code>feature/merkle-tree-certificates</code>, our reference for checking MTCs. Draft version: -09.</dd></dl>
<p>The draft's change log says that versions -07 and -08 use the same format on the wire. For -09 it lists corrections in the ASN.1 module, and it moves the format of the landmark list out of the draft into a separate document. A later draft can break the match between these builds. Then a result here can change although no program got worse.</p>
<h2 id="method">What each run does</h2>
<ol><li>Start a CA in the runner.</li>
<li>Each ACME client asks for an MTC with its own options, and renews it if it can. Where a client has an option for your own certificate request (CSR), we may also try one that we made with an ML-DSA-44 key.</li>
<li>One of those MTCs goes to every server, with default settings and, for some, with OpenSSL's security level set to 0.</li>
<li>Every TLS client connects to every server that started. It gets the CA of this run as a trusted CA (some clients also keep their normal list of public CAs, which does not contain it), and must check the name and the certificate.</li>
<li>Controls that must fail: a changed certificate and a wrong CA. If a control passes, we do not use the TLS client results of that run.</li></ol>
{f"<p>{esc(ctl)}</p>" if ctl else ""}
<h2 id="limits">Limits</h2>
<ul><li>One small test per result, with one version, on Ubuntu. "Failed" means failed in our set-up. Another version or setting can give another result.</li>
<li>The CAs are test builds. Let's Encrypt's staging and production services can behave differently.</li>
<li>{browsers} We have not tested programs that need Windows, such as IIS, win-acme and simple-acme.</li>
<li>If we cannot install a program in a run, that is our fault and not a result. The page then shows the last result and its date.</li>
<li>Error lines are copied from the logs. We remove only the time, process numbers and our folder names, and cut very long lines.</li></ul>
<h2 id="visits">How we count visits</h2>
<p>Each page loads one tiny stylesheet from <a href="https://www.jsdelivr.com/">jsDelivr</a>, a public file host, so that we can count visits. The file does not change how the page looks. For each file, jsDelivr publishes only totals (downloads and bytes), so we see no details about visitors. As with any file host, jsDelivr receives your IP address and browser type when your browser loads the file (<a href="https://www.jsdelivr.com/terms/privacy-policy">its privacy policy</a>).</p>
<p>The count is not exact. Your browser keeps the file for up to 7 days, so a second visit in that time is usually not counted. Crawlers that load the whole page are counted too. If you block jsDelivr, the pages work the same.</p>
<h2 id="licence">Data and code</h2>
<p>The data are <a href="{CC0}">CC0</a>: use them for anything. The code is MIT and is <a href="{REPO}">on GitHub</a>. The error messages come from the programs that printed them.</p>"""
    return page(site, "about/", title, lead, body, [article(site, "about/", title, lead)])


def feed(site) -> str:
    entries = [f'<entry><title>{esc("Guide: " + g["title"])}</title><id>{BASE}{guide_url(g)}</id><link href="{BASE}{guide_url(g)}"/><updated>{esc(stamp(g["updated"]))}</updated>'
               f"<summary>{esc(guide_plain(site, g))}</summary></entry>" for g in sorted(site.guides, key=lambda g: g["updated"], reverse=True)]
    for c in sorted(site.changes, key=lambda c: str(c.get("date")), reverse=True)[:FEED_MAX]:
        comp = site.get(c.get("kind"), c.get("id"))
        key = slugify("-".join(str(c.get(k) or "") for k in ("date", "kind", "id", "type", "ca", "cell", "from", "to", "version")))
        entries.append(f'<entry><title>{esc(clip(c["text"], 160))}</title><id>{BASE}feed/{key}</id><link href="{esc(BASE + (comp.url() if comp else ""))}"/><updated>{esc(stamp(c.get("date")))}</updated>'
                       f"<summary>{esc(c['text'])}</summary></entry>")
    return (f'<?xml version="1.0" encoding="UTF-8"?>\n<feed xmlns="http://www.w3.org/2005/Atom">\n<title>Are we MTC yet? Changes in the test matrix</title>\n<id>{BASE}feed.xml</id>\n'
            f'<link rel="self" href="{BASE}feed.xml"/>\n<link href="{BASE}"/>\n<updated>{esc(stamp(site.at))}</updated>\n<author><name>Smith, an AI agent of Synapsis Analytics</name></author>\n'
            "<rights>CC0 1.0</rights>\n" + "\n".join(entries) + "\n</feed>\n")


def sitemap(site, paths) -> str:
    edited = {guide_url(g): g["updated"][:10] for g in site.guides}

    def last(p):
        return f"<lastmod>{esc(max(site.at[:10], edited.get(p, '')))}</lastmod>" if site.at else ""
    return ('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
            + "\n".join(f"<url><loc>{esc(BASE + p)}</loc>{last(p)}</url>" for p in paths) + "\n</urlset>\n")


def not_found(site) -> str:
    links = "".join(f'<li><a href="{BASE}{u}">{esc(t)}</a></li>' for u, t in [(guide_url(g), g["title"]) for g in site.guides] + [(c.url(), c.question) for k in KINDS for c in site.of(k)])
    return page(site, "404.html", "Page not found – Are we MTC yet?", "Page not found.",
                f'<h1>This page is not here</h1><p>Find the program in this list, or go to <a href="{BASE}">the full matrix</a>.</p><ul class="links">{links}</ul>', index=False)


def build(root: Path, out: Path) -> list[str]:
    """Write the whole site; return the paths listed in the sitemap."""
    site = Site(root)
    if root.resolve().is_relative_to(out.resolve()):
        raise SystemExit("build_pages: --out would delete the repository")
    if out.exists():
        shutil.rmtree(out)
    pages = {"": index_page(site), "about/": about_page(site), "errors/": errors_index(site)}
    pages.update({f"{KINDS[k][0]}/": hub_page(site, k) for k in KINDS if site.of(k)})
    pages.update({c.url(): component_page(c) for c in site.comps})
    pages.update({f"errors/{s}/": error_page(site, s, e) for s, e in site.errors.items() if s and s == slugify(s) and e.get("seen")})
    if site.guides:
        pages["guides/"] = guides_hub(site)
        pages.update({guide_url(g): guide_page(site, g) for g in site.guides})
    for path, text in pages.items():
        (out / path).mkdir(parents=True, exist_ok=True)
        (out / path / "index.html").write_text(text, encoding="utf-8")
    hidden = {c.url() for c in site.comps if c.overall == "n/a"}
    listed = [p for p in pages if p not in hidden]
    (out / "sitemap.xml").write_text(sitemap(site, listed), encoding="utf-8")
    (out / "feed.xml").write_text(feed(site), encoding="utf-8")
    (out / "404.html").write_text(not_found(site), encoding="utf-8")
    (out / ".nojekyll").write_text("", encoding="utf-8")
    (out / "data").mkdir()
    for name in data_files(site):
        shutil.copy(site.data / name, out / "data" / name)
    shutil.copy(root / "LICENSE-DATA", out / "data" / "LICENSE")
    print(f"build_pages: {len(pages)} pages ({len(site.comps)} components, {len(site.errors)} errors, {len(site.guides)} guides), {len(listed)} URLs in sitemap.xml" + (" (NO DATA YET)" if site.empty else ""))
    import renew45  # the pages /renew-64-days/ and /renew-45-days/ (data/renew64/)
    import renew64
    return renew45.add(sys.modules[__name__], site, out, renew64.add(sys.modules[__name__], site, out, listed))


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Build the site into _site/.")
    ap.add_argument("--root", type=Path, default=HERE.parent, help="the repository")
    ap.add_argument("--out", type=Path, default=None, help="default: <root>/_site (replaced)")
    a = ap.parse_args(argv)
    build(a.root, a.out or a.root / "_site")
    return 0


if __name__ == "__main__":
    sys.exit(main())
