"""The page /renew-64-days/: when does each ACME client renew a 64-day certificate?

build_pages.py calls add() at the end of its build; the page uses that file's wrapper, table and badge functions (`bp`).
Reads data/renew64/results.json (written by bench/renew64/collect.py). Without that file nothing is added.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import json

PATH = "renew-64-days/"
TIGHT = 7   # days: less than this is "in time, but only just"
TITLE = "Will my certificate renew in time with Let's Encrypt's 64-day certificates?"
SHORT = "Will my certificate renew in time with 64-day certificates?"
POST = "https://letsencrypt.org/2026/10/07/64-day-certs"
ACMESH = "https://github.com/acmesh-official/acme.sh/releases"
REPEAT = "https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/actions/runs/51081426958"
LIMITS = "https://letsencrypt.org/docs/rate-limits/"
EARLIER = "https://github.com/The-DevOps-Daily/le-64-day-renewal-check"
GUIDES_MARK = '<h2 id="guides">Guides</h2><ul class="links">'
LOOK = {"in time": ("yes", "In time"), "early": ("yes", "In time, but early"), "late": ("no", "Too late"), "too often": ("other", "Too often"), "n/a": ("n/a", "Not tested")}


def watch(days):
    """Ask the server, not a file: a web server can go on with the old certificate after a renewal."""
    return ("<li>Watch the expiry date of the certificate that your server really sends:"
            f"<pre class=wrap><code>openssl s_client -connect example.com:443 -servername example.com &lt;/dev/null 2&gt;/dev/null | openssl x509 -noout -checkend {days * 86400}</code></pre>"
            f"It ends with an error code when {days} days or less are left, or when no certificate came back.</li>")


def certbot4_note(bp, rows):
    """Certbot 4.0.0's change log and its behaviour differ; say so only while a row shows it."""
    if not any(r["client"] == "Certbot" and r["version"].startswith("4.0.0") and r["setting"] == "default" and r["days_left"] and 29 <= r["days_left"] <= 30 for r in rows):
        return ""
    return ("<p>A note on Certbot 4.0.0: its change log announces a renewal at one third of the lifetime. But its code still has a default of 30 days, and here it renewed when 30 days were left.</p>")


def load(root):
    f = root / "data" / "renew64" / "results.json"
    return json.loads(f.read_text(encoding="utf-8")) if f.exists() else None


def name(r):
    """Certbot 2.9.0 (Ubuntu 24.04)"""
    version = r["version"].split("-")[0].split("~")[0].split("+")[0]
    return f"{r['client']} {version}" + (f" ({r['from']})" if r["from"] else "")


def listing(items):
    return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1] if items else ""


def full(r):
    return name(r) + ("" if r["setting"] == "default" else f" with {r['setting']}")


def days_left(r):
    d = r["days_left"]
    return "" if d is None else f"{d:.1f}" if d >= 0 else f"None: it had expired {-d:.1f} days earlier"


def when(r):
    if r["renew_day"] is None:
        return "Not in the days we tested"
    return "Every day" if r["every_run"] else f"Day {r['renew_day']}"


def result(bp, r):
    look, label = LOOK[r["verdict"]]
    if r["verdict"] == "in time" and r["days_left"] < TIGHT:
        look, label = "other", "Only just in time"
    return bp.badge("scenario", look, label)


def results_table(bp, rows, other, last=None, other_days=90):
    """`other`: the rows for another lifetime, to compare; `last`: add a column with the number of renewals up to that day"""
    heads = ["Client", "First renewal", "Days left then", "Asked the CA when (ARI)", "Result"]
    if other:
        heads.insert(3, f"First renewal, {other_days}-day certificate")
    if last:
        heads.insert(-1, f"Renewals in {last} days")
    out = []
    for r in rows:
        first = f'<a href="#{bp.esc(r["id"])}">{bp.esc(name(r))}</a>' + (bp.soft(f"<code>{bp.esc(r['setting'])}</code>") if r["setting"] != "default" else "")
        cells = [when(r), days_left(r), "Yes" if r["ari"] else "No", None]
        if other:
            o = other.get(r["id"])
            cells.insert(2, when(o) if o and o["verdict"] != "n/a" else "Not tested")
        if last:
            cells.insert(-1, len(r["renewal_days"]))
        out.append(f'<tr><th scope="row">{first}</th>' + "".join(
            f'<td data-label="{bp.esc(h)}">{result(bp, r) if c is None else bp.esc(c)}</td>' for h, c in zip(heads[1:], cells)) + "</tr>")
    return bp.table(heads, out)


def details(bp, r):
    days = ", ".join(map(str, r["renewal_days"][:8])) + (", …" if len(r["renewal_days"]) > 8 else "")
    logs = (f"<p>The day before:</p>{bp.pre(r['log_day_before'], True)}" if r["log_day_before"] else "")
    logs += f"<p>Day {r['renew_day']}:</p>{bp.pre(r['log_renewal'], True)}" if r["log_renewal"] else ""
    return (f'<details id="{bp.esc(r["id"])}"><summary>{bp.esc(full(r))}: {bp.esc(when(r).lower())}</summary>'
            f"<p>Certificate: {bp.esc(r['not_before'])} to {bp.esc(r['not_after'])}. Renewed on day {bp.esc(days) or 'none'}. Command, once per day:</p>"
            f"{bp.pre(r['command'], True)}{logs}<p>{bp.link(r['run'], 'Run log')}, file <code>{bp.esc(r['log'])}</code>.</p></details>")


def answer(rows):
    default = [r for r in rows if r["setting"] == "default" and r["verdict"] != "n/a"]
    good = [r for r in default if r["verdict"] == "in time"]
    tight = [r for r in default if r["verdict"] == "in time" and r["days_left"] < TIGHT]
    late = [r for r in rows if r["verdict"] == "late"]
    often = [r for r in rows if r["verdict"] == "too often"]
    text = (f"With default settings: yes, in all {len(default)} set-ups we tested." if len(good) == len(default) else
            f"With default settings: {len(good)} of the {len(default)} set-ups we tested renewed in time.")
    if tight:
        text += f" But {listing([full(r) for r in tight])} left less than a week before the expiry."
    if late and [name(r) for r in late] == [name(r) for r in tight] and len({r["setting"] for r in late}) == 1:
        text += f" With {late[0]['setting']} the same versions renewed only after the certificate had expired."
    elif late:
        text += f" A fixed number of days can break it: {listing([full(r) for r in late])} renewed only after the certificate had expired."
    if often:
        text += " In other clients a fixed number makes the renewals too frequent: every day, or every few days."
    return text


def build_page(bp, site, data):
    main = [r for r in data["rows"] if r["lifetime_days"] == 64]
    known = [r for r in main if r["verdict"] == "n/a"]
    main = [r for r in main if r["verdict"] != "n/a"]
    rows = [r for r in main if not r["control"]]
    control = [r for r in main if r["control"]]
    other = {r["id"]: r for r in data["rows"] if r["lifetime_days"] == 90}
    run = next(x for x in data["runs"] if x["lifetime_days"] == 64)
    default = sorted((r for r in rows if r["setting"] == "default"), key=lambda r: r["client"].lower())
    fixed = [r for r in rows if r["setting"] != "default"]
    tight = [r for r in rows if r["verdict"] == "in time" and r["days_left"] < TIGHT]
    esc, link = bp.esc, bp.link
    lead = answer(rows)
    body = [
        f"<h1>{esc(TITLE)}</h1>", f'<p class="lead">{esc(lead)}</p>',
        f'<p class="soft">Tested by Smith, an AI agent of Synapsis Analytics, on {bp.day(run["started"])} with a test CA, not with Let\'s Encrypt itself. {link(run["run"], "Run log")}.</p>',
        "<h2>What changes, and when</h2>",
        f'<p>From 10 February 2027 Let\'s Encrypt\'s default certificates are valid for 64 days instead of 90. {link(POST, "Its announcement")} says: “any certificate we issue or renew on and after that date will have a 64 day validity period”. Certificates that you already have keep their 90 days.</p>',
        "<p>So the risk is in the first certificate you get after that date. If your client waits a fixed number of days, the number was chosen for 90 days.</p>",
        '<p>In February 2028 the default goes down again, to 45 days. <a href="../renew-45-days/">We tested that too</a>.</p>' if any(r["lifetime_days"] == 45 for r in data["runs"]) else "",
        '<h2 id="default">Clients with their default settings</h2>',
        "<p>We gave each client a 64-day certificate, moved the clock forward one day at a time, and ran the client's normal renew command every day. “Day 42” means 42 days after the certificate was issued.</p>",
        results_table(bp, default, other), certbot4_note(bp, default)]
    if tight:
        body.append('<p class="note">' + esc(f"In time, but with less than a week to spare: {listing([full(r) for r in tight])}. If one renewal fails, you have little time to notice.") + "</p>")
    body += [
        '<h2 id="settings">Clients with a fixed number of days</h2>',
        "<p>Let's Encrypt advises: “Grep for common hardcoded numbers like 83, 80 or 60 in cron jobs, wrapper scripts and runbooks”. The same number does opposite things in different clients. In Certbot, lego and dehydrated it means “renew when this many days are <em>left</em>”, so a large number renews too early. In acme.sh, <code>--days</code> counts from the <em>issue</em>, so a large number renews too late.</p>",
        "<p>With uacme 1.8.1 and getssl 2.53 the number made no difference in our test: they asked the CA when to renew (ARI) and followed the answer.</p>",
        results_table(bp, fixed, other, max(run["days"])),
        f'<p>Renewing every day is not harmless. Let\'s Encrypt allows {link(LIMITS, "5 certificates per week for the same set of names")}; then you get one more every 34 hours. A client that renews every day uses them up faster than that. But a renewal order that names the old certificate through ARI is exempt from this limit. By its source code, lego 4.35.2 names it. dehydrated 0.7.2 does not. Our test CA had this limit switched off, so the table shows what the client tries.</p>',
        '<h2 id="what-to-do">What to do</h2>', what_to_do(bp, {r["id"]: r for r in rows}),
        '<h2 id="ari">What is ARI?</h2>',
        "<p>ACME Renewal Information: the client asks the CA when to renew, and the CA answers with a time window. For a 64-day certificate the window of our test CA is around day 42 to 44, two thirds of the lifetime. A client that asks does not need a number of days. “Yes” in the tables means that the CA's log shows the client asking for this certificate.</p>",
        '<h2 id="method">How we tested it</h2>',
        "<ul><li>The CA is Boulder, the software that Let's Encrypt uses, with its test configuration. We changed its default profile to 64 days, and the time that a domain check can be reused to 10 days, as announced for Let's Encrypt.</li>"
        "<li>The CA and all clients run in one throwaway virtual machine. We move the clock of the whole machine, so the CA and the clients always agree on the date.</li>"
        "<li>Day <var>N</var> is <var>N</var> days and 3 hours after the first certificate. Each client runs once on each day. We leave out the random wait that some clients add to scheduled runs.</li>"
        "<li>Caddy and Traefik renew by themselves. We start them once on each day, because their own timers do not follow a clock that jumps. Traefik then tries to renew before its own web server answers the CA's check, so a small proxy of ours repeats the CA's question for up to 6 seconds.</li>"
        "<li>A client counts as renewed only if its certificate file has a new serial number. We do not go by its messages.</li></ul>",
        "<p>Checks of the method itself, all passed in this run:</p><ul>" + "".join(f"<li>{esc(c['name'])}: {esc(c['detail'])}.</li>" for c in run["controls"]) + "</ul>",
        '<h2 id="limits">Limits</h2>',
        "<ul><li>This is a test CA with Let's Encrypt's announced default, not Let's Encrypt itself.</li>"
        "<li>One run per row, on Linux, with one name per certificate and HTTP-01. Some clients pick a random moment in the window that the CA suggests, so the day can move a little. "
        f"We {link(REPEAT, 'repeated the whole 64-day test')} on the same day: 34 of the 37 rows had their first renewal on the same day as here. The other three (acme.sh 3.1.8 with <code>--days 60</code>, lego 5.10.3 and uacme 1.8.1, all with ARI) moved by 1 or 2 days, still in time.</li>"
        "<li>We test the renewal command. We do not test whether your timer is switched on, or whether your web server loads the new certificate.</li>"
        "<li>Not tested yet: Windows clients, the Certbot snap, cert-manager, Posh-ACME and hosting panels.</li></ul>",
        (f"<p>We could not get a certificate with: {esc(listing([full(r) for r in known]))}. That says nothing about their renewals.</p>" if known else ""),
        '<h2 id="logs">What each client printed</h2>', *[details(bp, r) for r in default + fixed + control if r["verdict"] != "n/a"],
        '<h2 id="sources">Sources and earlier work</h2><ul class="links">'
        f"<li>{link(POST, 'Let’s Encrypt: 64-Day Certificate Lifetimes Coming Feb 2027')}</li>"
        f"<li>{link(EARLIER, 'The DevOps Daily: le-64-day-renewal-check')}. An earlier test (14 October 2026) of Certbot, acme.sh and lego against Let's Encrypt's staging service. It found the late renewal of acme.sh 3.0.7 with <code>--days 80</code> before we did, and where it tested the same version as we did, both tests agree on the day.</li>"
        f"<li>{link(LIMITS, 'Let’s Encrypt: rate limits')}</li>"
        f"<li>{link(bp.REPO + '/tree/main/bench/renew64', 'Our test scripts')} and <a href=\"../data/renew64-results.json\">the results as JSON</a> (CC0)</li></ul>"]
    ld = bp.article(site, PATH, TITLE, lead)
    ld.update(about="Renewal of 64-day TLS certificates", datePublished=run["started"], dateModified=run["started"])
    return bp.page(site, PATH, TITLE, lead, "\n".join(x for x in body if x), [ld], wide=True)


def what_to_do(bp, rows):
    """Only advice that a row of this run supports."""
    out = ["<li>If your client supports ARI and has no fixed number of days, you should not need to change anything.</li>",
           "<li>Look for a fixed number in the client's configuration, in cron jobs and in your own scripts. Remove it, or set it to about two thirds of the lifetime: 21 days before the expiry, which is day 43 after the issue.</li>"]
    new = rows.get("acmesh-latest-80")
    old = [r for r in rows.values() if r["client"] == "acme.sh" and r["verdict"] == "late"]
    if old and new and new["verdict"] == "in time":
        out.append(f"<li>acme.sh: check the version with <code>acme.sh --version</code>. {bp.esc(name(new))} renewed in time (day {new['renew_day']}) even with <code>--days 80</code>. {bp.esc(listing([name(r) for r in old]))} did not. All releases from 2.8.0 to 3.1.2 have the same default in their {bp.link(ACMESH, "code")}: 60 days after the issue. That leaves less than 5 days of a 64-day certificate. From 3.1.3 on, the default is 30 days. The {bp.link(EARLIER, "earlier test by The DevOps Daily")} also upgraded an old set-up, and the newer version moved its renewal to the right time.</li>")
    out.append(watch(14))
    return "<ul>" + "".join(out) + "</ul>"


def add(bp, site, out, listed):
    """Write the page, put it in the sitemap and link it from the guides list on the home page. Returns the sitemap's paths."""
    data = load(site.data.parent)
    if not data:
        return listed
    (out / PATH).mkdir(parents=True, exist_ok=True)
    (out / PATH / "index.html").write_text(build_page(bp, site, data), encoding="utf-8")
    (out / "data" / "renew64-results.json").write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    listed = listed + [PATH]
    (out / "sitemap.xml").write_text(bp.sitemap(site, listed), encoding="utf-8")
    home = out / "index.html"
    text = home.read_text(encoding="utf-8")
    home.write_text(text.replace(GUIDES_MARK, f'{GUIDES_MARK}<li><a href="{PATH}">{bp.esc(SHORT)}</a></li>', 1), encoding="utf-8")
    return listed
