"""Tests for build_pages.py. Run: python3 -m unittest discover -s site -p 'test_*.py'

The data come from the collect step itself, so a change of its format breaks these tests, not the site.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import contextlib
import copy
import io
import json
import re
import sys
import tempfile
import unittest
import xml.etree.ElementTree as ET
from html.parser import HTMLParser
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "tools" / "collect")]
import build_pages as bp  # noqa: E402
import collect as co  # noqa: E402

VOID = {"meta", "link", "br", "img", "hr", "input"}
EVIL = "<script>alert(1)</script>\"'&`x`"
WEAK = "+ x\n2026/12/22 09:31:23 [emerg] 1#1: SSL_CTX_use_certificate(\"x\") failed (SSL: error:0A00018E:SSL routines::ca md too weak)\n"
CURL = "+ x\ncurl: (60) SSL certificate OpenSSL verify result: unable to get local issuer certificate (20)\n"


def records():
    """One small run: a client that fails and has a workaround, a client that passes, two servers, two verifiers, a scenario."""
    out = [
        ({"kind": "ca", "id": "boulder", "step": "start", "exit": 0}, "+ x\nBoulder v1 (test)\n"),
        ({"kind": "client", "id": "certbot", "step": "issue", "exit": 1}, "+ x\nError finalizing order :: invalid public key in CSR: ECDSA curve P-384 not allowed\n"),
        ({"kind": "client", "id": "certbot", "step": "issue-own-csr", "exit": 0}, "+ x\nok\n"),
        ({"kind": "client", "id": "lego", "step": "issue", "exit": 0}, "+ x\nok\n"),
        ({"kind": "client", "id": "lego", "step": "renew", "exit": 124}, "+ x\n...\n"),
        ({"kind": "client", "id": "old", "step": "issue", "exit": 77}, "+ x\nno certificate to serve\n"),
        ({"kind": "server", "id": "nginx", "variant": "default", "step": "start", "exit": 1}, WEAK),
        ({"kind": "server", "id": "nginx", "variant": "seclevel0", "step": "start", "exit": 0}, "+ x\n"),
        ({"kind": "server", "id": "ossl", "variant": "default", "step": "start", "exit": 0}, "+ x\n"),
        ({"kind": "control", "id": "tampered", "expect": "fail", "step": "verify", "exit": 1}, "+ x\nVerification error: no\n"),
        ({"kind": "scenario", "id": "dual-cert", "step": "nginx: curl", "exit": 60}, CURL + "served: MTC\n"),
        ({"kind": "scenario", "id": "dual-cert", "step": "haproxy: curl", "exit": 0}, "+ x\nserved: ECDSA\n"),
    ]
    for s, v in (("nginx", "seclevel0"), ("ossl", "default")):
        out += [({"kind": "verifier", "id": "curl", "server": s, "variant": v, "step": "verify", "exit": 60}, CURL), ({"kind": "verifier", "id": "ossl", "server": s, "variant": v, "step": "verify", "exit": 0}, "+ x\n")]
    for kind, cid, name in (("client", "certbot", "Certbot"), ("server", "nginx", "nginx"), ("verifier", "curl", "curl"), ("server", "ossl", "OpenSSL server"), ("verifier", "ossl", "OpenSSL client")):
        out += [({"kind": "meta", "of": kind, "id": cid, "meta": {"name": name, "homepage": "https://example.org/", "kind": kind}}, None), ({"kind": "version", "of": kind, "id": cid, "version": "1.2"}, None)]
    return out


class Page(HTMLParser):
    """Collects title, links, ids, JSON-LD and text; checks that tags are balanced."""

    def __init__(self, text):
        super().__init__()
        self.stack, self.links, self.ids, self.tags, self.ld, self.text, self.title = [], [], [], [], [], "", ""
        self.feed(text)
        assert not self.stack, f"unclosed tags: {self.stack}"

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tags.append((tag, a))
        if tag not in VOID:
            self.stack.append(tag)
        if tag == "a":
            self.links.append(a.get("href"))
        if a.get("id"):
            self.ids.append(a["id"])

    def handle_endtag(self, tag):
        assert self.stack and self.stack[-1] == tag, f"</{tag}> closes {self.stack[-1:]}"
        self.stack.pop()

    def handle_data(self, data):
        if self.stack[-1:] == ["title"]:
            self.title += data
        elif self.stack[-1:] == ["script"]:
            self.ld.append(json.loads(data))
        elif self.stack[-1:] != ["style"]:
            self.text += data


class Build(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.tmp = Path(t.name)
        self.root, self.out = self.tmp / "repo", self.tmp / "out"
        self.root.mkdir()
        (self.root / "LICENSE-DATA").write_text("CC0")
        self.runs = 0

    def collect(self, items, day="2026-12-22", cas=("boulder", "cactus")):
        self.runs += 1
        for ca in cas:
            d = self.tmp / f"art{self.runs}" / f"results-{ca}"
            d.mkdir(parents=True)
            with (d / "results.jsonl").open("w") as fh:
                for i, (r, log) in enumerate(items):
                    r = {"ca": ca, **r}
                    if r["kind"] == "ca":
                        r["id"] = ca
                    if log is not None:
                        r["log"] = f"{i}.log"
                        (d / f"{i}.log").write_text(log)
                    fh.write(json.dumps(r) + "\n")
        with contextlib.redirect_stderr(io.StringIO()):
            co.collect(self.tmp / f"art{self.runs}", self.root / "data", "https://github.com/x/y/actions/runs/1", f"{day}T09:00:00Z")

    def build(self):
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as self.warned:
            self.listed = bp.build(self.root, self.out)
        return {str(p.relative_to(self.out)): Page(p.read_text()) for p in self.out.rglob("*.html")}

    def upstream(self, value):
        (self.root / "research").mkdir(exist_ok=True)
        (self.root / "research" / "upstream.json").write_text(json.dumps(value))

    def test_pages_and_links(self):
        self.collect(records())
        pages = self.build()
        for want in ("index.html", "404.html", "about/index.html", "clients/certbot/index.html", "servers/nginx/index.html", "verifiers/curl/index.html", "scenarios/dual-cert/index.html",
                     "errors/ca-md-too-weak/index.html", "errors/ecdsa-curve-p-384-not-allowed/index.html", "clients/index.html", "errors/index.html"):
            self.assertIn(want, pages)
        titles = [p.title for p in pages.values()]
        self.assertEqual(len(titles), len(set(titles)))
        for name, p in pages.items():
            self.assertEqual(sum(t == "h1" for t, _ in p.tags), 1, name)
            self.assertEqual(len(p.ids), len(set(p.ids)), name)
            for href in p.links:
                if href.startswith(bp.BASE):
                    href = "/" + href[len(bp.BASE):]
                if href.startswith("https://"):
                    continue
                path, _, frag = href.partition("#")
                target = (self.out / path[1:]) if path.startswith("/") else (self.out / name).parent / path
                target = (target / "index.html" if target.is_dir() else target).resolve()
                self.assertTrue(target.exists(), f"{name}: broken link {href}")
                if frag:
                    self.assertIn(frag, Page(target.read_text()).ids)

    def test_every_page_says_who_made_it(self):
        self.collect(records())
        for name, p in self.build().items():
            self.assertIn("Smith, an AI agent of Synapsis Analytics", p.text, name)
            self.assertIn(bp.LAB, p.links, name)
            self.assertIn(bp.CC0, p.links, name)

    def test_every_page_loads_one_meter_file(self):
        self.collect(records())
        want = {"index.html": "home", "404.html": "other", "about/index.html": "other", "clients/index.html": "other", "errors/index.html": "other", "clients/certbot/index.html": "component",
                "servers/nginx/index.html": "component", "verifiers/curl/index.html": "component", "scenarios/dual-cert/index.html": "component", "errors/ca-md-too-weak/index.html": "error"}
        pages = self.build()
        for name, p in pages.items():
            sheets = [a["href"] for t, a in p.tags if t == "link" and a.get("rel") == "stylesheet"]
            self.assertEqual(len(sheets), 1, name)
            self.assertEqual([a.get("media") for t, a in p.tags if t == "link" and a.get("rel") == "stylesheet"], ["print"], name)     # must not hold back the page
            self.assertTrue(sheets[0].startswith(bp.METER) and (HERE.parent / "meter" / sheets[0][len(bp.METER):]).is_file(), sheets[0])
            if name in want:
                self.assertEqual(sheets[0], f"{bp.METER}{want[name]}.css", name)
            csp = next(a["content"] for t, a in p.tags if t == "meta" and a.get("http-equiv") == "Content-Security-Policy")
            self.assertEqual([d.strip().split()[0] for d in csp.split(";") if "jsdelivr" in d], ["style-src"], name)
        self.assertEqual((bp.meter_kind("guides/x/"), bp.meter_kind("guides/"), bp.meter_kind("renew-64-days/")), ("guide", "other", "renew64"))
        self.assertIn("one tiny stylesheet from jsDelivr", pages["about/index.html"].text)

    def test_a_client_that_takes_only_a_csr(self):
        """Boreal ACME makes no key for an MTC. The site must not say that its own options failed, nor count it as a client with a key option."""
        own = [({"kind": "client", "id": "boreal", "step": "issue", "exit": 77}, "+ x\nIt always takes a CSR\n"), ({"kind": "client", "id": "boreal", "step": "issue-own-csr", "exit": 0}, "+ x\nok\n"),
               ({"kind": "client", "id": "boreal", "step": "renew", "exit": 77}, "+ x\nIt needs a trust policy file\n"),
               ({"kind": "meta", "of": "client", "id": "boreal", "meta": {"name": "Boreal", "homepage": "https://example.org/", "kind": "client"}}, None)]
        self.collect(records() + own)
        pages = self.build()
        text = pages["clients/boreal/index.html"].text
        self.assertIn("Boreal got an MTC in our set-up.", text)
        self.assertIn("It got an MTC from Boulder and cactus with our own ML-DSA-44 key (CSR).", text)
        self.assertIn("It needs a trust policy file", text)
        self.assertNotIn("its own options it failed", text)
        self.assertIn("1 of 3 ACME clients got an MTC from each CA with their own key option, without an alpha feature; Boreal got one from each CA with our own key (for an MTC it takes only a CSR)", pages["index.html"].text)
        hub = pages["clients/index.html"].text
        self.assertIn("because for an MTC it takes nothing else: Boreal.", hub)
        self.assertNotIn("Boreal", hub.split("Got one from each CA with our own certificate request")[0].split("Which ACME clients")[-1])
        self.assertIn("With our own key (CSR)", hub)

    def test_words_of_the_verdicts(self):
        self.collect(records())
        pages = self.build()
        c = pages["clients/certbot/index.html"]
        self.assertTrue(c.title.startswith("Does Certbot support Merkle Tree Certificates (mtcshortlived)?"))
        self.assertIn("Certbot 1.2 got an MTC in our set-up, but not in every case.", c.text)
        self.assertIn("This passed: get an MTC with our own ML-DSA-44 key (CSR).", c.text)
        self.assertIn("served an MTC in our set-up, but only with a changed setting", pages["servers/nginx/index.html"].text)
        v = pages["verifiers/curl/index.html"]
        self.assertTrue(v.title.startswith("Can curl verify a Merkle Tree Certificate?"))
        self.assertIn("curl 1.2 failed to verify an MTC in our set-up.", v.text)
        for name, p in pages.items():
            low = p.text.lower()
            for word in (" is compatible", " is not compatible", " supports mtc", " supports merkle", "does not support merkle"):
                self.assertNotIn(word, low, name)

    def test_set_up_page_names_what_passed(self):
        self.collect(records())
        text = self.build()["scenarios/dual-cert/index.html"].text
        self.assertIn("every check passed with: haproxy. Some checks failed with: nginx.", text)
        self.assertIn("Certificate sent: ECDSA", text)
        self.assertIn("never the MTC: haproxy.", text)

    def test_same_result_on_both_cas_is_said_once(self):
        self.collect(records())
        text = self.build()["servers/nginx/index.html"].text
        self.assertEqual(text.count("With its default settings it failed to start with the MTC from"), 1)
        self.assertIn("from Boulder and cactus", text)

    def test_error_page_quotes_and_offers_what_passed(self):
        self.collect(records())
        p = self.build()["errors/ca-md-too-weak/index.html"]
        self.assertIn('[emerg] SSL_CTX_use_certificate("x") failed (SSL: error:0A00018E:SSL routines::ca md too weak)', p.text)
        self.assertIn("This passed: OpenSSL security level 0", p.text)

    def test_old_error_keeps_its_page(self):
        self.collect(records())
        fixed = [(dict(r, exit=0) if r.get("id") == "nginx" and "exit" in r else r, "+ x\n" if r.get("id") == "nginx" and log else log) for r, log in records()]
        self.collect(fixed, "2026-12-23")
        pages = self.build()
        self.assertIn("nothing printed it in the newest run", pages["errors/ca-md-too-weak/index.html"].text)
        self.assertIn("Not in the newest run", pages["errors/index.html"].text)
        self.assertIn("failed (ca md too weak), now passed", pages["servers/nginx/index.html"].text)

    def test_missing_ca_is_marked_old(self):
        self.collect(records())
        self.collect(records(), "2026-12-23", cas=("cactus",))
        text = self.build()["clients/certbot/index.html"].text
        self.assertIn("gave no result with Boulder", text)
        self.assertIn("from 22 Dec 2026", text)

    def test_json_ld_feed_sitemap(self):
        self.collect(records())
        pages = self.build()
        self.assertEqual(pages["index.html"].ld[0]["@type"], "Dataset")
        self.assertEqual(pages["index.html"].ld[0]["license"], bp.CC0)
        self.assertEqual(pages["clients/certbot/index.html"].ld[0]["@type"], "TechArticle")
        ns = {"a": "http://www.w3.org/2005/Atom", "s": "http://www.sitemaps.org/schemas/sitemap/0.9"}
        feed = ET.parse(self.out / "feed.xml").getroot()
        ids = [e.text for e in feed.findall("a:entry/a:id", ns)]
        self.assertTrue(ids)
        self.assertEqual(len(ids), len(set(ids)))
        locs = [e.text for e in ET.parse(self.out / "sitemap.xml").getroot().findall("s:url/s:loc", ns)]
        self.assertEqual(len(locs), len(self.listed))
        self.assertIn(bp.BASE + "clients/certbot/", locs)
        self.assertNotIn(bp.BASE + "clients/old/", locs)                       # no result: not listed
        for name in ("matrix.json", "results.json", "history.csv", "changes.json", "errors.json", "LICENSE"):
            self.assertTrue((self.out / "data" / name).exists(), name)

    def test_hostile_text_is_escaped(self):
        items = copy.deepcopy(records())
        items = [({**r, "version": EVIL} if r["kind"] == "version" else {**r, "meta": {**r["meta"], "name": EVIL + r["id"], "homepage": "javascript:alert(1)"}} if r["kind"] == "meta" else r,
                  f"+ x\nError: {EVIL}\n" if r["kind"] == "client" else log) for r, log in items]
        self.collect(items)
        self.upstream({"components": {"certbot": {"summary": EVIL, "issue": {"url": "javascript:alert(1)", "title": "bad"}, "links": [{"url": "https://ok.example/", "title": EVIL}]}}})
        for name, p in self.build().items():
            self.assertFalse([t for t, a in p.tags if t == "script" and a.get("type") != "application/ld+json"], name)
            self.assertFalse([h for h in p.links if h.startswith("javascript")], name)

    def test_upstream_facts_are_optional_and_tolerant(self):
        self.collect(records())
        self.assertNotIn("public sources", self.build()["clients/certbot/index.html"].text)
        for shape in ({"components": {"certbot": 1}}, {"certbot": {"x": 5, "y": None, "z": [1, None]}}, [], {"clients": [{"id": "certbot", "status": "An issue is open."}]}):
            self.upstream(shape)
            text = self.build()["clients/certbot/index.html"].text
        self.assertIn("An issue is open.", text)

    def guide(self, **change):
        """One guide with every kind of block, in place of the real ones."""
        d = self.tmp / "guides"
        d.mkdir(exist_ok=True)
        (self.root / "bench").mkdir(exist_ok=True)
        (self.root / "bench" / "s.sh").write_text('conf="server { listen $port ssl; server_name $dom; return 301 https://\\$host; }"\nlego run --server "$URL" \\\n  --http\n')
        g = {"slug": "a-question", "order": 1, "title": "Why does it fail?", "published": "2026-12-22T10:00:00Z", "updated": "2026-12-22T10:00:00Z", "answer": "See `x` and [this error](errors/ca-md-too-weak/).",
             "related": ["server/nginx", "errors/ca-md-too-weak"], "versions": ["server/nginx", "client/none"], "sources": [["A source", "https://example.org/a"]],
             "body": [{"h": "Head"}, {"p": "nginx {version:server/nginx}, {ca:boulder}, [no page](errors/none/), <b>"}, {"ul": ["one"]}, {"ol": ["two"]},
                      {"checks": [{"label": "nginx default", "cell": "server/nginx/boulder/default", "expect": "fail"}, {"label": "gone", "cell": "server/none/boulder/x", "expect": "pass"}]},
                      {"grid": {"of": "scenario/dual-cert", "head": "Server", "cols": [["curl", "curl"]], "rows": [{"key": "nginx", "label": "nginx", "expect": ["MTC fail"]}, {"key": "haproxy", "label": "HAProxy", "expect": ["ECDSA pass"]}]}},
                      {"error_of": "server/nginx/boulder/default", "slug": "ca-md-too-weak"}, {"code": "an old line", "log": "https://github.com/x/y/actions/runs/7"},
                      {"code": "server {\n  # ours\n  listen 443 ssl;\n  return 301 https://$host;\n}", "script": "bench/s.sh", "vars": {"443": "$port"}, "proof": ["--http"], "cells": ["scenario/dual-cert/boulder/haproxy: *"]}]}
        (d / "g.json").write_text(json.dumps({**g, **change}))
        old, bp.GUIDES = bp.GUIDES, d
        self.addCleanup(setattr, bp, "GUIDES", old)

    def test_guide_takes_results_from_the_data(self):
        self.collect(records())
        self.guide()
        pages = self.build()
        p = pages["guides/a-question/index.html"]
        for want in ("nginx 1.2, Boulder v1 (test), no page, <b>", "ca md too weak)", "MTC failed", "ECDSA verified", "Not tested", "Copied from the log of run 7", "It passed with an MTC from Boulder in run 1"):
            self.assertIn(want, p.text)
        self.assertNotIn("differs from the text", p.text)
        self.assertNotIn("has changed since", p.text)
        self.assertEqual(self.warned.getvalue(), "")
        self.assertEqual((p.ld[0]["@type"], p.ld[0]["headline"], p.ld[0]["datePublished"]), ("TechArticle", "Why does it fail?", "2026-12-22T10:00:00Z"))
        self.assertIn("../../errors/ca-md-too-weak/", p.links)
        for name in ("index.html", "404.html", "guides/index.html", "servers/nginx/index.html", "errors/ca-md-too-weak/index.html"):
            self.assertIn("Why does it fail?", pages[name].text, name)
        self.assertIn("guides/a-question/", self.listed)
        self.assertIn("<title>Guide: Why does it fail?</title>", (self.out / "feed.xml").read_text())
        ET.parse(self.out / "feed.xml")

    def test_guide_says_when_the_newest_run_differs(self):
        self.collect([(dict(r, exit=0) if r.get("id") == "nginx" and "exit" in r else dict(r, exit=1) if r.get("step") == "haproxy: curl" else r, log) for r, log in records()])
        self.guide()
        (self.root / "bench" / "s.sh").write_text("server {")
        text = self.build()["guides/a-question/index.html"].text
        self.assertIn("differs from the text of this page in: nginx default; HAProxy, curl; the set-up of a snippet (haproxy)", text)
        self.assertIn("The script has changed since", text)
        self.assertIn("::warning::", self.warned.getvalue())

    def test_the_real_guides(self):
        """Form only: a new result or a changed script must not stop the site, build_pages.py warns about those."""
        self.collect(records())
        pages, files = self.build(), sorted(bp.GUIDES.glob("*.json"))
        self.assertTrue(files)
        for f in files:
            g = json.loads(f.read_text())
            self.assertEqual((g["slug"], bp.slugify(g["slug"])), (f.stem, f.stem))
            self.assertIn(f"guides/{f.stem}/index.html", pages)
            self.assertRegex(g["published"] + g["updated"], r"^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ){2}$")
            self.assertTrue(all(bp.is_url(u) for _, u in g["sources"]))
            for ref in [x["cell"] for b in g["body"] for x in b.get("checks", [])] + [x for b in g["body"] for x in b.get("cells", [])] + [b["error_of"] for b in g["body"] if "error_of" in b]:
                self.assertIn(ref.split("/")[0], bp.KINDS, ref)
                self.assertEqual(len(ref.split("/", 3)), 4, ref)

    def test_sentences_that_a_fact_check_found_wrong_stay_out(self):
        """R0016: most clients that pass were given an ML-DSA-44 key option, the bench has no long daily history, and so on."""
        wrong = ["default options", "tested once, on", "tests them every day", "runs it every day", "runs these tests every day", "daily automated tests",
                 "-in cert.pem", "if it is 3.0.7, 3.1.1", "there is nothing to change", "soon meets",
                 # R0017: Google supports its test list only in Canary, acme.sh has MTC support on its main branch, no Stable user on macOS gets
                 # 160.0.8195.45, the bench started on 22 December 2026, some clients keep their list of public CAs, cactus copies the request
                 "chrome 152 or later with the two flags", "added on the development branch", "was on its development branch", "stable on macos",
                 "daily since 22 december 2026", "it trusts only the ca of this run", "as it makes them by default"]
        with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
            bp.build(HERE.parent, self.tmp / "real")
        texts = {str(f.relative_to(self.tmp / "real")): f.read_text(encoding="utf-8") for f in (self.tmp / "real").rglob("*") if f.suffix in (".html", ".xml")}
        self.assertIn("renew-45-days/index.html", texts)
        for name in ("README.md", "ca/README.md"):
            texts[name] = (HERE.parent / name).read_text(encoding="utf-8")
        for name, text in texts.items():
            low = " ".join(text.lower().split())
            for w in wrong:
                if (name, w) == ("ca/README.md", "-in cert.pem"):      # there it is the reader's own file, and that is right
                    continue
                self.assertNotIn(w, low, f"{name}: {w}")
            for m in re.finditer(r"chrome 152 or later|152 and later|152 or later", low):
                self.assertIn("canary", low[max(0, m.start() - 60):m.end() + 60], f"{name}: Chrome 152 without Canary")
        page = texts["errors/empty-subject-and-subjectaltname-is-not-critical/index.html"]
        self.assertNotIn("We have not found a setting that gets past this error", page)      # a critical subjectAltName gets past it
        self.assertNotRegex(texts["errors/error-curl-link-failed-with-3-and-returned/index.html"].split("The exact text")[0], r"order/[0-9a-f]{16}")

    def test_a_shortened_snippet_says_so(self):
        self.collect(records())
        self.guide(body=[{"code": "listen 443 ssl;", "script": "bench/s.sh", "vars": {"443": "$port"}, "shortened": "Our test also had `more`.", "run": "https://github.com/x/y/actions/runs/7"}])
        text = self.build()["guides/a-question/index.html"].text
        self.assertIn("Shortened from our test script bench/s.sh, with example names and paths. The full script passed in run 7. Our test also had more.", text)
        self.assertNotIn("Copied from our test script", text)

    def test_no_data_yet(self):
        pages = self.build()
        self.assertIn("The first full run has not finished", pages["index.html"].text)
        self.assertTrue(all(any(a.get("name") == "robots" for _, a in p.tags) for p in pages.values()))


if __name__ == "__main__":
    unittest.main()
