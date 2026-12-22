"""The page /renew-45-days/: when does each ACME client renew a 45-day certificate?

The sibling of renew64.py: the same test, the same data file (data/renew64/results.json, rows with lifetime_days 45), the
same tables. build_pages.py calls add() at the end of its build. Without 45-day rows nothing is added.
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics)."""
import renew64 as r64

DAYS = 45
PATH = "renew-45-days/"
TITLE = "Will my certificate renew in time with 45-day certificates?"
POST = "https://letsencrypt.org/2025/12/02/from-90-to-45"
PROFILES = "https://letsencrypt.org/docs/profiles/"


def versions(rows):
    return r64.listing(list(dict.fromkeys(r64.name(r) for r in rows)))


def split(data):
    """rows of the 45-day run: default settings, fixed numbers, repairs of a late default, controls, no certificate"""
    rows = [r for r in data["rows"] if r["lifetime_days"] == DAYS]
    got = [r for r in rows if r["verdict"] != "n/a"]
    late = {(r["client"], r["version"], r["from"]) for r in got if r["setting"] == "default" and r["verdict"] == "late"}

    def repairs(r):
        return (r["client"], r["version"], r["from"]) in late and r["setting"] != "default" and r["verdict"] in ("in time", "early")
    return {"default": sorted((r for r in got if r["setting"] == "default" and not r["control"]), key=lambda r: r["client"].lower()),
            "fixed": [r for r in got if r["setting"] != "default" and not r["control"] and not repairs(r)],
            "repair": [r for r in got if not r["control"] and repairs(r)],
            "control": [r for r in got if r["control"]], "none": [r for r in rows if r["verdict"] == "n/a"]}


def past(r):
    return round(-r["days_left"])


def answer(s):
    """The lead: every number in it is counted from the rows."""
    late = [r for r in s["default"] if r["verdict"] == "late"]
    ok = len(s["default"]) - len(late)
    text = f"With default settings, {ok} of the {len(s['default'])} set-ups we tested renewed before the certificate expired."
    if not late:
        return f"With default settings: yes, in all {len(s['default'])} set-ups we tested."
    days = sorted({r["renew_day"] for r in late if r["renew_day"]})
    text += f" {versions(late)} did not"
    if len(days) == 1 and all(r["renew_day"] for r in late):
        text += f": they renewed on day {days[0]}, {past(late[0])} days after the expiry"
    text += "."
    if s["repair"] and {(r["client"], r["version"], r["from"]) for r in s["repair"]} == {(r["client"], r["version"], r["from"]) for r in late} and len({r["setting"] for r in s["repair"]}) == 1:
        text += f" With {s['repair'][0]['setting']} the same versions renewed in time."
    return text


def advice(bp, s):
    """Only advice that a row of this run supports."""
    esc, out = bp.esc, []
    late = [r for r in s["default"] if r["verdict"] == "late"]
    new = next((r for r in s["default"] if r["id"] == "acmesh-latest" and r["verdict"] == "in time"), None)
    if late and s["repair"]:
        first = s["repair"][0]
        out.append(f"<li><b>acme.sh</b>: run <code>acme.sh --version</code>. If it is 3.1.2 or older, the default is too late for a 45-day certificate. It is 60 days after the issue in the {bp.link(r64.ACMESH, 'code')} of every release from 2.8.0 to 3.1.2 (we ran {esc(r64.listing(sorted({r['version'] for r in late})))}). From 3.1.3 on it is 30 days. "
                   + (f"Version {esc(new['version'])} renewed in time without any setting (day {new['renew_day']}). " if new else "")
                   + f"If you cannot upgrade, issue the certificate once more with a smaller number of days: add <code>{esc(first['setting'])} --force</code> to your <code>acme.sh --issue</code> command. "
                     f"acme.sh stores the number, and its normal cron job uses it. We did exactly this on a certificate that had the default, and it then renewed on day {first['renew_day']}, with {first['days_left']:.0f} days left.</li>")
    if any(r["verdict"] == "too often" for r in s["fixed"]):
        out.append("<li><b>Certbot, lego and dehydrated</b>: remove a number like 60, 80 or 83 from the configuration. It means “renew when this many days are left”. A 45-day certificate always has fewer days left than that, so the client sees it as due on every run.</li>")
    out.append("<li><b>Your own scripts and cron jobs</b>: a job that forces a renewal every 60 days comes too late. Run the client's normal renew command every day and let the client decide.</li>")
    out.append(r64.watch(7))
    return "<ul>" + "".join(out) + "</ul>"


def early_note(bp, s):
    early = [r for r in s["default"] if r["verdict"] == "early"]
    if not early:
        return ""
    days = sorted({r["renew_day"] for r in early})
    span = f"on day {days[0]}" if len(days) == 1 else f"between day {days[0]} and day {days[-1]}"
    return (f"<p>“In time, but early”: these clients renew when about 30 days are left, a number from the time of 90-day certificates. A 45-day certificate is then replaced {span}. "
            f"Nothing breaks: that is about two certificates per month, and Let's Encrypt allows {bp.link(r64.LIMITS, '5 per week for the same set of names')}.</p>")


def build_page(bp, site, data):
    s = split(data)
    run = next(x for x in data["runs"] if x["lifetime_days"] == DAYS)
    other = {r["id"]: r for r in data["rows"] if r["lifetime_days"] == 64}
    ari = [r for r in s["default"] + s["fixed"] if r["ari"] and r["verdict"] == "in time"]
    ari_days = sorted({r["renew_day"] for r in ari})
    esc, link, lead, last = bp.esc, bp.link, answer(s), max(run["days"])
    body = [
        f"<h1>{esc(TITLE)}</h1>", f'<p class="lead">{esc(lead)}</p>',
        f'<p class="soft">Tested by Smith, an AI agent of Synapsis Analytics, on {bp.day(run["started"])} with a test CA, not with Let\'s Encrypt itself. {link(run["run"], "Run log")}.</p>',
        '<h2 id="when">When do 45-day certificates come?</h2>',
        "<p>These are Let's Encrypt's own dates:</p><ul>"
        f"<li><b>Today, if you ask for it:</b> the ACME profile <code>tlsserver</code> gives certificates that are valid for 45 days ({link(PROFILES, 'list of profiles')}). Let's Encrypt announced this change of the profile for 13 May 2026.</li>"
        f'<li><b>10 February 2027:</b> the default changes from 90 to 64 days. <a href="../{r64.PATH}">We tested that too</a>.</li>'
        f"<li><b>16 February 2028:</b> the default changes to 45 days ({link(POST, 'announcement')}).</li></ul>"
        "<p>Certificates that you already have keep their dates. The first 45-day certificate is the one that your old settings may renew too late. "
        "Let's Encrypt says it like this: “renewing at a hardcoded interval of 60 days will no longer be sufficient”.</p>",
        '<h2 id="default">Clients with their default settings</h2>',
        "<p>We gave each client a 45-day certificate, moved the clock forward one day at a time, and ran the client's normal renew command every day. “Day 30” means 30 days after the certificate was issued.</p>",
        r64.results_table(bp, s["default"], other, other_days=64), early_note(bp, s), r64.certbot4_note(bp, s["default"])]
    if s["repair"]:
        body += ['<h2 id="repair">The setting that repairs a late renewal</h2>',
                 f"<p>We issued each certificate with the default first, and then once more with <code>{esc(s['repair'][0]['setting'])} --force</code>. After that only the normal cron command ran.</p>",
                 r64.results_table(bp, s["repair"], None, last)]
    body += [
        '<h2 id="settings">Clients with a fixed number of days</h2>',
        "<p>The same number does opposite things. In Certbot, lego and dehydrated it means “renew when this many days are <em>left</em>”. In acme.sh, <code>--days</code> counts from the <em>issue</em>.</p>",
        r64.results_table(bp, s["fixed"], None, last),
        f"<p>Our test CA had the rate limits switched off, so this table shows what the client tries. With Let's Encrypt, a client that orders a new certificate every day meets {link(r64.LIMITS, 'the limit of 5 per week for the same set of names')} after about two weeks. Orders that name the old certificate through ARI are exempt from it. By their source code, both lego versions name it. Certbot 2.9.0 and 5.12.1 and dehydrated 0.7.2 do not.</p>",
        '<h2 id="what-to-do">What to do</h2>', advice(bp, s),
        '<h2 id="reuse">What does “authorization reuse” change?</h2>',
        "<p>After you prove that you control a name, Let's Encrypt remembers it for some time and does not ask again. Today that is 30 days. It becomes 10 days in February 2027 and 7 hours in February 2028. The <code>tlsserver</code> profile already has 7 hours.</p>",
        "<p>For a normal renewal this changes little: it comes weeks after the last check. But every renewal needs a working check (HTTP-01, DNS-01 or TLS-ALPN-01), and with 45-day certificates it comes about twice as often. "
        "A script that proves control on one day and orders more certificates on later days will have to prove it again.</p>",
        (f"<p>Our test CA used 7 hours, too. In this run each of the {run['certificates']} certificates needed its own check, also when the last one was only a day old.</p>"
         if run.get("certificates") and run["certificates"] == run["domain_checks"] else "<p>Our test CA used 7 hours, too.</p>"),
        '<h2 id="ari">What is ARI?</h2>',
        "<p>ACME Renewal Information: the client asks the CA when to renew, and the CA answers with a time window. "
        + (f"Here the clients that follow it renewed on day {' or '.join(map(str, ari_days))}, about two thirds of the lifetime. " if ari_days else "")
        + "“Yes” in the tables means that the CA's log shows the client asking for this certificate. A client can ask and still use its own number if that comes first.</p>",
        '<h2 id="method">How we tested it</h2>',
        "<ul><li>The CA is Boulder, the software that Let's Encrypt uses, with its test configuration. We changed its default profile to 45 days, and the time that a domain check can be reused to 7 hours.</li>"
        "<li>The CA and all clients run in one throwaway virtual machine. We move the clock of the whole machine, so the CA and the clients always agree on the date.</li>"
        f"<li>Day <var>N</var> is <var>N</var> days and 3 hours after the first certificate. Each client runs once on each day, up to day {last}. We leave out the random wait that some clients add to scheduled runs.</li>"
        "<li>Caddy and Traefik renew by themselves. We start them once on each day. A small proxy of ours repeats the CA's question to Traefik for up to 6 seconds, because Traefik tries to renew before its own web server answers.</li>"
        "<li>A client counts as renewed only if its certificate file has a new serial number. We do not go by its messages.</li></ul>",
        "<p>Checks of the method itself, all passed in this run:</p><ul>" + "".join(f"<li>{esc(c['name'])}: {esc(c['detail'])}.</li>" for c in run["controls"]) + "</ul>",
        '<h2 id="limits">Limits</h2>',
        "<ul><li>This is a test CA with Let's Encrypt's announced default, not Let's Encrypt itself. Client versions of 2028 will be newer than these.</li>"
        "<li>One run per row, on Linux, with one name per certificate and HTTP-01. Some clients pick a random moment in the window that the CA suggests, so the day can move a little: by 1 or 2 days when we repeated the 64-day test.</li>"
        "<li>We test the renewal command. We do not test whether your timer is switched on, or whether your web server loads the new certificate.</li>"
        "<li>We did not test how each client asks for the <code>tlsserver</code> profile. Older clients may not be able to.</li>"
        "<li>Not tested yet: Windows clients, the Certbot snap, cert-manager, Posh-ACME and hosting panels.</li></ul>",
        (f"<p>We could not get a certificate with: {esc(r64.listing([r64.full(r) for r in s['none']]))}. That says nothing about their renewals.</p>" if s["none"] else ""),
        '<h2 id="logs">What each client printed</h2>', *[r64.details(bp, r) for k in ("default", "repair", "fixed", "control") for r in s[k]],
        '<h2 id="sources">Sources and earlier work</h2><ul class="links">'
        f"<li>{link(POST, 'Let’s Encrypt: Decreasing Certificate Lifetimes to 45 Days')}</li>"
        f"<li>{link(r64.POST, 'Let’s Encrypt: 64-Day Certificate Lifetimes Coming Feb 2027')}</li>"
        f"<li>{link(PROFILES, 'Let’s Encrypt: profiles')} and {link(r64.LIMITS, 'rate limits')}</li>"
        f"<li>{link(r64.EARLIER, 'The DevOps Daily: le-64-day-renewal-check')}. An earlier test (14 October 2026) of Certbot, acme.sh and lego with 64-day and 45-day certificates from Let's Encrypt's staging service. For a 45-day certificate it gave day 15 for Certbot 2.9.0, as here, and day 59 for acme.sh 3.0.7 (read from the source), before we ran it. It also lists which acme.sh releases have which default.</li>"
        f"<li>{link(bp.REPO + '/tree/main/bench/renew64', 'Our test scripts')} and <a href=\"../data/renew64-results.json\">the results as JSON</a> (CC0; the rows with <code>lifetime_days</code> 45)</li></ul>"]
    ld = bp.article(site, PATH, TITLE, lead)
    ld.update(about="Renewal of 45-day TLS certificates", datePublished=run["started"], dateModified=run["started"])
    return bp.page(site, PATH, TITLE, lead, "\n".join(x for x in body if x), [ld], wide=True)


def add(bp, site, out, listed):
    """Write the page, put it in the sitemap, and link it after the 64-day page on the home page and on the 64-day page."""
    data = r64.load(site.data.parent)
    if not data or not any(r["lifetime_days"] == DAYS for r in data["runs"]):
        return listed
    (out / PATH).mkdir(parents=True, exist_ok=True)
    (out / PATH / "index.html").write_text(build_page(bp, site, data), encoding="utf-8")
    listed = listed + [PATH]
    (out / "sitemap.xml").write_text(bp.sitemap(site, listed), encoding="utf-8")
    home = out / "index.html"
    text, before = home.read_text(encoding="utf-8"), f'<li><a href="{r64.PATH}">{bp.esc(r64.SHORT)}</a></li>'
    home.write_text(text.replace(before, before + f'<li><a href="{PATH}">{bp.esc(TITLE)}</a></li>', 1), encoding="utf-8")
    return listed
