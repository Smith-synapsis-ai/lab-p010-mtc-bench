"""Tests for renew64.py, renew45.py and bench/renew64/collect.py. Run: python3 -m unittest discover -s site -p 'test_*.py'

Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import importlib.util
import json
import shutil
import sys
import tempfile
import unittest
import unittest.mock
import xml.etree.ElementTree as ET
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
sys.path.insert(0, str(HERE))
import build_pages as bp  # noqa: E402
import renew45  # noqa: E402
import renew64  # noqa: E402
from test_build import Page  # noqa: E402

spec = importlib.util.spec_from_file_location("renew64_collect", ROOT / "bench" / "renew64" / "collect.py")
collect = importlib.util.module_from_spec(spec)
spec.loader.exec_module(collect)

T0 = 1798000000
EVIL = "<script>alert(1)</script>"


def raw_row(rid, client, setting, renewals, days, ari=(), control=None, life=64):
    issued = {"serial": "1", "not_before": T0 - 3600, "not_after": T0 - 3600 + life * 86400 - 1}
    return {"id": rid, "client": client, "version": "1.0", "where": "vm", "setting": setting, "renew_command": f"{client} renew {EVIL}",
            "control_days_left": control, "issued": issued, "ari_days": list(ari), "ari_agent": None,
            "renewals": [{"day": d, "days_left": round(life - d - 0.17, 2), "cert": issued, "at": T0 + d * 86400} for d in renewals]}


def artifact(folder, ok=True):
    d = folder / "renew64-64"
    d.mkdir(parents=True)
    days = list(range(1, 86))
    rows = [raw_row("good", "Certbot", "default", [43], days, [0, 1, 2]), raw_row("late", "acme.sh", "--days 80", [79], days),
            raw_row("often", "lego", "--days 80", days, days), raw_row("control-10", "Certbot", "10 days", [54], days, control=10)]
    (d / "rows.json").write_text(json.dumps({"lifetime_days": 64, "t0": T0, "days": days, "rows": rows}))
    (d / "controls.json").write_text(json.dumps([{"name": "lifetime", "ok": ok, "detail": "x"}]))
    for r in rows:
        first = r["renewals"][0]["day"]
        (d / f"row--{r['id']}.log").write_text(
            f"\n===== day {first - 1} | clock x | exit 0\n+ cmd\nnot due {EVIL}\n\n===== day {first} | clock x | exit 0\n+ cmd\nRenewing now\n----- day {first}: RENEWED\n")
    return folder


def rows45():
    """A 45-day run: one old version whose default is late, its repair, an early client, a control"""
    days = list(range(1, 86))
    raw = [raw_row("old", "acme.sh", "default", [59], days, life=45), raw_row("old-30", "acme.sh", "--days 30", [29, 58], days, life=45),
           raw_row("good", "Certbot", "default", [31], days, [1], life=45), raw_row("early", "getssl", "default", [15, 30, 45, 60, 75], days, life=45),
           raw_row("never", "acme.sh", "--days 80", [], days, life=45), raw_row("control-10", "Certbot", "10 days", [35], days, control=10, life=45)]
    return {"lifetime_days": 45, "t0": T0, "days": days, "rows": raw}


class Renew64(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.tmp)

    def rows(self):
        run, rows = collect.collect(artifact(self.tmp / "a") / "renew64-64", "https://example.org/run/1")
        return run, {r["id"]: r for r in rows}

    def test_verdicts_and_excerpts(self):
        _, rows = self.rows()
        self.assertEqual({k: r["verdict"] for k, r in rows.items()}, {"good": "in time", "late": "late", "often": "too often", "control-10": "in time"})
        self.assertTrue(rows["often"]["every_run"])
        self.assertTrue(rows["good"]["ari"])
        self.assertEqual(rows["good"]["log_renewal"], "Renewing now")
        self.assertIn("not due", rows["good"]["log_day_before"])

    def test_failed_control_stops_the_collection(self):
        with self.assertRaises(SystemExit):
            collect.collect(artifact(self.tmp / "b", ok=False) / "renew64-64", "u")

    def test_never_renewed_is_late_only_after_the_expiry(self):
        self.assertEqual(collect.verdict(64, {"x": 1}, [], [1, 70]), "late")
        self.assertEqual(collect.verdict(64, {"x": 1}, [], [1, 30]), "n/a")
        self.assertEqual(collect.verdict(64, None, [], [1, 70]), "n/a")

    def test_site(self):
        run, rows = self.rows()
        root = self.tmp / "repo"
        shutil.copytree(ROOT / "data", root / "data")
        shutil.copy(ROOT / "LICENSE-DATA", root)
        (root / "data" / "renew64").mkdir(exist_ok=True)
        (root / "data" / "renew64" / "results.json").write_text(json.dumps({"schema": 1, "runs": [run], "rows": list(rows.values())}))
        listed = bp.build(root, self.tmp / "out")
        self.assertIn(renew64.PATH, listed)
        text = (self.tmp / "out" / renew64.PATH / "index.html").read_text()
        p = Page(text)
        self.assertNotIn(EVIL, text)
        self.assertIn("Smith, an AI agent", p.text)
        self.assertTrue(p.title.startswith("Will my certificate renew in time"))
        for href in p.links:   # every link inside the page leads to an id
            if href.startswith("#"):
                self.assertIn(href[1:], p.ids)
        self.assertEqual(len(p.ids), len(set(p.ids)))
        locs = [e.text for e in ET.parse(self.tmp / "out" / "sitemap.xml").iter() if e.tag.endswith("loc")]
        self.assertEqual(locs.count(bp.BASE + renew64.PATH), 1)
        self.assertIn(f'href="{renew64.PATH}"', (self.tmp / "out" / "index.html").read_text())

    def site45(self):
        d = self.tmp / "a45" / "renew64-45"
        d.mkdir(parents=True)
        (d / "rows.json").write_text(json.dumps(rows45()))
        (d / "controls.json").write_text(json.dumps([{"name": "lifetime", "ok": True, "detail": "x"}]))
        for r in rows45()["rows"]:
            (d / f"row--{r['id']}.log").write_text(f"\n===== day 0 | clock x | exit 0\n+ cmd\nissued {EVIL}\n")
        run, rows = collect.collect(d, "https://example.org/run/2")
        root = self.tmp / "repo"
        shutil.copytree(ROOT / "data", root / "data")
        shutil.copy(ROOT / "LICENSE-DATA", root)
        run64, rows64 = self.rows()
        (root / "data" / "renew64" / "results.json").write_text(json.dumps({"schema": 1, "runs": [run64, run], "rows": [*rows64.values(), *rows]}))
        return rows, bp.build(root, self.tmp / "out")

    def test_45_days(self):
        rows, listed = self.site45()
        self.assertEqual({r["id"]: r["verdict"] for r in rows}, {"old": "late", "old-30": "in time", "good": "in time", "early": "early", "never": "late", "control-10": "in time"})
        self.assertEqual(listed.count(renew45.PATH), 1)
        text = (self.tmp / "out" / renew45.PATH / "index.html").read_text()
        p = Page(text)
        self.assertNotIn(EVIL, text)
        self.assertIn("Smith, an AI agent", p.text)
        self.assertIn("2 of the 3 set-ups we tested renewed before the certificate expired. acme.sh 1.0 did not: they renewed on day 59, 14 days after the expiry. With --days 30", p.text)
        for href in p.links:
            if href.startswith("#"):
                self.assertIn(href[1:], p.ids)
        self.assertEqual(len(p.ids), len(set(p.ids)))
        locs = [e.text for e in ET.parse(self.tmp / "out" / "sitemap.xml").iter() if e.tag.endswith("loc")]
        self.assertEqual((locs.count(bp.BASE + renew45.PATH), locs.count(bp.BASE + renew64.PATH)), (1, 1))
        home = (self.tmp / "out" / "index.html").read_text()
        self.assertEqual(home.count(f'href="{renew45.PATH}"'), 1)
        self.assertIn("../renew-45-days/", (self.tmp / "out" / renew64.PATH / "index.html").read_text())

    def test_collect_keeps_the_other_lifetimes(self):
        out = self.tmp / "r.json"
        out.write_text(json.dumps({"schema": 1, "runs": [{"lifetime_days": 90}, {"lifetime_days": 64}], "rows": [{"id": "x", "lifetime_days": 90}, {"id": "gone", "lifetime_days": 64}]}))
        argv = ["collect.py", str(artifact(self.tmp / "c")), "https://example.org/run/3", "--out", str(out)]
        with unittest.mock.patch.object(sys, "argv", argv), unittest.mock.patch.object(collect, "print", lambda *a, **k: None, create=True):
            collect.main()
        d = json.loads(out.read_text())
        self.assertEqual([r["lifetime_days"] for r in d["runs"]], [64, 90])
        self.assertIn(("x", 90), {(r["id"], r["lifetime_days"]) for r in d["rows"]})
        self.assertNotIn("gone", {r["id"] for r in d["rows"]})

    def test_no_data_no_page(self):
        root = self.tmp / "repo"
        shutil.copytree(ROOT / "data", root / "data", ignore=shutil.ignore_patterns("renew64"))
        shutil.copy(ROOT / "LICENSE-DATA", root)
        listed = bp.build(root, self.tmp / "out")
        self.assertNotIn(renew64.PATH, listed)
        self.assertNotIn(renew45.PATH, listed)

    def test_published_data(self):
        """The rows in the repository must have passed their controls and show no private key."""
        data = renew64.load(ROOT)
        if not data:
            self.skipTest("no data yet")
        for run in data["runs"]:
            self.assertTrue(run["controls"] and all(c["ok"] for c in run["controls"]), run["run"])
        self.assertNotIn("PRIVATE KEY", json.dumps(data))
        self.assertEqual(len({(r["id"], r["lifetime_days"]) for r in data["rows"]}), len(data["rows"]))


if __name__ == "__main__":
    unittest.main()
