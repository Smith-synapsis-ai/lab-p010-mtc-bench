"""The client x version x setting rows of the renewal test. run.py turns each row into commands.

issue   run once on day 0
renew   run once per simulated day: the command that the client's own cron job or timer runs, without its random sleep
cert    the certificate file, relative to the row's own folder {H}
where   "vm" = on the test machine, or a Linux distribution's container with that distribution's own package

{H} the row's folder   {D} its domain   {DIR} the ACME directory   {WR} the web root for HTTP-01   {W} the work folder
"""
LEGO5, LEGO4, CADDY, TRAEFIK = "5.10.3", "4.35.2", "2.11.9", "3.8.3"
CERTBOT, ACMESH, ACMESH_OLD = "5.12.1", "3.1.8", "3.0.7"
DEHYDRATED, UACME, GETSSL, GETSSL_OLD = "0.7.2", "1.8.1", "2.53", "2.49"

DISTROS = {   # container image: packages (each distribution's own version)
    "debian12": ("debian:12", "certbot lego dehydrated uacme caddy", "Debian 12"),
    "debian13": ("debian:13", "certbot acme.sh uacme", "Debian 13"),
    "ubuntu2204": ("ubuntu:22.04", "certbot", "Ubuntu 22.04"),
    "ubuntu2404": ("ubuntu:24.04", "certbot", "Ubuntu 24.04"),
    "ubuntu2604": ("ubuntu:26.04", "certbot acme.sh", "Ubuntu 26.04"),
}

ROWS = []


def row(rid, client, where, issue, renew, cert, version, setting="default", **more):
    ROWS.append({"id": rid, "client": client, "where": where, "issue": issue, "renew": renew, "cert": cert,
                 "version": version, "setting": setting, **more})


# --- Certbot -------------------------------------------------------------------------------------------------------
CB_DIRS = "--config-dir {H}/c --work-dir {H}/w --logs-dir {H}/l"


def certbot(rid, where, setting="default", before=None, exe="certbot", **more):
    issue = (f"{exe} certonly --webroot -w {{WR}} -n --agree-tos -m renew64@{{D}} --server {{DIR}} -d {{D}} {CB_DIRS}")
    if before:   # the documented place for this setting is the certificate's renewal file
        issue += (f" && sed -i -e '1i renew_before_expiry = {before}' -e '/^#.*renew_before_expiry/d' {{H}}/c/renewal/{{D}}.conf"
                  " && head -n 3 {H}/c/renewal/{D}.conf")
    row(rid, "Certbot", where, issue, f"{exe} renew -n --no-random-sleep-on-renew {CB_DIRS}",
        "{H}/c/live/{D}/cert.pem", f"{exe} --version 2>&1 | awk '{{{{print $2}}}}'", setting, **more)


certbot("certbot-latest", "vm", exe="{W}/certbot/bin/certbot")
certbot("certbot-latest-60", "vm", "renew_before_expiry = 60 days", "60 days", exe="{W}/certbot/bin/certbot")
certbot("certbot-debian13", "debian13")
certbot("certbot-debian12", "debian12")
certbot("certbot-ubuntu2604", "ubuntu2604")
certbot("certbot-ubuntu2404", "ubuntu2404")
certbot("certbot-ubuntu2204", "ubuntu2204")
certbot("certbot-ubuntu2404-60", "ubuntu2404", "renew_before_expiry = 60 days", "60 days")
# Controls: no ARI in these versions, so the setting alone decides, and we know the right day in advance.
certbot("control-10", "ubuntu2404", "renew_before_expiry = 10 days", "10 days", control_days_left=10)
certbot("control-20", "debian12", "renew_before_expiry = 20 days", "20 days", control_days_left=20)


# --- acme.sh -------------------------------------------------------------------------------------------------------
def acmesh(rid, where, exe, days=None, later=False):
    """later: the certificate exists already with the default, and the number of days is changed afterwards"""
    d = f" --days {days}" if days else ""
    issue = f"{exe} --home {{H}} --server {{DIR}} --issue -d {{D}} -w {{WR}}"
    row(rid, "acme.sh", where, f"{issue} && {issue}{d} --force" if later else issue + d,
        f"{exe} --cron --home {{H}}", "{H}/{D}_ecc/{D}.cer", f"{exe} --version | tail -n 1 | sed 's/^v//'",
        f"--days {days}" if days else "default")


acmesh("acmesh-latest", "vm", "{W}/acmesh-new/acme.sh")
acmesh("acmesh-latest-80", "vm", "{W}/acmesh-new/acme.sh", 80)
acmesh("acmesh-307", "vm", "{W}/acmesh-old/acme.sh")
acmesh("acmesh-307-80", "vm", "{W}/acmesh-old/acme.sh", 80)
acmesh("acmesh-latest-60", "vm", "{W}/acmesh-new/acme.sh", 60)
acmesh("acmesh-debian13", "debian13", "acme.sh")
acmesh("acmesh-debian13-80", "debian13", "acme.sh", 80)
acmesh("acmesh-ubuntu2604", "ubuntu2604", "acme.sh")
acmesh("acmesh-ubuntu2604-80", "ubuntu2604", "acme.sh", 80)
# The repair for the versions whose default is too late for 45-day certificates.
acmesh("acmesh-307-30", "vm", "{W}/acmesh-old/acme.sh", 30, later=True)
acmesh("acmesh-debian13-30", "debian13", "acme.sh", 30, later=True)
acmesh("acmesh-ubuntu2604-30", "ubuntu2604", "acme.sh", 30, later=True)


# --- lego ----------------------------------------------------------------------------------------------------------
def lego4(rid, where, exe, flags="", setting="default", version=None):
    base = f"{exe} --server {{DIR}} --accept-tos --email renew64@{{D}} --path {{H}} --http --http.webroot {{WR}} --domains {{D}}"
    row(rid, "lego", where, f"{base} run", f"{base} renew --no-random-sleep {flags}".strip(),
        "{H}/certificates/{D}.crt", version or f"{exe} --version | awk '{{{{print $3}}}}' | sed 's/^v//'", setting)


L5 = ("{W}/lego5 run --server {DIR} --accept-tos --email renew64@{D} --path {H} --http --http.webroot {WR} --domains {D}"
      " --no-random-sleep")
row("lego5", "lego", "vm", L5, L5, "{H}/certificates/{D}.crt", f"echo {LEGO5}")
row("lego5-60", "lego", "vm", L5, L5 + " --renew-days 60", "{H}/certificates/{D}.crt", f"echo {LEGO5}", "--renew-days 60")
lego4("lego4", "vm", "{W}/lego4")
lego4("lego4-80", "vm", "{W}/lego4", "--days 80", "renew --days 80")
lego4("lego-debian12", "debian12", "lego", version="dpkg-query -W -f '${{Version}}' lego")   # it calls itself "dev"


# --- dehydrated, uacme, getssl -------------------------------------------------------------------------------------
def dehydrated(rid, where, exe, days=None):
    conf = 'CA="{DIR}"\\nBASEDIR="{H}"\\nWELLKNOWN="{WR}/.well-known/acme-challenge"\\nCONTACT_EMAIL="renew64@{D}"\\n'
    if days:
        conf += f'RENEW_DAYS="{days}"\\n'
    row(rid, "dehydrated", where,
        f"printf '{conf}' > {{H}}/config && echo {{D}} > {{H}}/domains.txt && {exe} --register --accept-terms -f {{H}}/config"
        f" && {exe} --cron -f {{H}}/config",
        f"{exe} --cron -f {{H}}/config", "{H}/certs/{D}/cert.pem",
        f"{exe} --version 2>&1 | awk '/^Dehydrated version/{{{{print $3}}}}'", f"RENEW_DAYS={days}" if days else "default")


dehydrated("dehydrated", "vm", "{W}/dehydrated/dehydrated")
dehydrated("dehydrated-83", "vm", "{W}/dehydrated/dehydrated", 83)
dehydrated("dehydrated-debian12", "debian12", "dehydrated")


def uacme(rid, where, exe, hook, days=None, version=None):
    a = f"UACME_CHALLENGE_PATH={{WR}}/.well-known/acme-challenge {exe} -v -a {{DIR}} -c {{H}} -h {hook}"
    d = f" -d {days}" if days else ""
    row(rid, "uacme", where, f"{exe} -v -y -a {{DIR}} -c {{H}} new renew64@{{D}} && {a}{d} issue {{D}}", f"{a}{d} issue {{D}}",
        "{H}/{D}/cert.pem", version or f"{exe} --version 2>&1 | awk '{{{{print $NF; exit}}}}'", f"-d {days}" if days else "default",
        ok_exits=[0, 1])   # uacme exits 1 for "still valid, nothing done"


uacme("uacme", "vm", "{W}/uacme/uacme", "{W}/uacme/uacme.sh", version=f"echo {UACME}")
uacme("uacme-60", "vm", "{W}/uacme/uacme", "{W}/uacme/uacme.sh", 60, version=f"echo {UACME}")
uacme("uacme-debian12", "debian12", "uacme", "/usr/share/uacme/uacme.sh", version="dpkg-query -W -f '${{Version}}' uacme")


def getssl(rid, exe, version, days=None):
    conf = ('CA="{DIR}"\\nACCOUNT_EMAIL="renew64@{D}"\\nACCOUNT_KEY="{H}/account.key"\\nSANS=""\\n'
            "ACL=(\"{WR}/.well-known/acme-challenge\")\\nUSE_SINGLE_ACL=\"true\"\\nSKIP_HTTP_TOKEN_CHECK=\"true\"\\n"
            'CHECK_REMOTE="false"\\n')
    if days:
        conf += f'RENEW_ALLOW="{days}"\\n'
    row(rid, "getssl", "vm", f"mkdir -p {{H}}/{{D}} && : > {{H}}/getssl.cfg && printf '{conf}' > {{H}}/{{D}}/getssl.cfg"
        f" && {exe} -U -w {{H}} {{D}}", f"{exe} -U -a -w {{H}}", "{H}/{D}/{D}.crt", f"echo {version}",
        f"RENEW_ALLOW={days}" if days else "default")


getssl("getssl", "{W}/getssl-new/getssl", GETSSL)
getssl("getssl-60", "{W}/getssl-new/getssl", GETSSL, 60)
getssl("getssl-249", "{W}/getssl-old/getssl", GETSSL_OLD)


# --- Servers that renew by themselves: started once per simulated day, stopped again after the check -----------------
def server(rid, client, where, run, cert, version, files, port, setting="default", retry=None):
    row(rid, client, where, "", "", cert, version, setting, daemon=run, files=files, port=port, retry=retry)


def caddyfile(port, tls):
    return ("{\n  admin off\n  storage file_system {H}/data\n  http_port %d\n  https_port %d\n}\n{D} {\n  tls {\n    issuer acme {\n"
            "      dir {DIR}\n      email renew64@{D}\n      trusted_roots {W}/front/ca.pem\n      disable_tlsalpn_challenge\n"
            "    }\n  }\n  respond ok\n}\n") % (port, tls)


server("caddy", "Caddy", "vm", "{W}/caddy run --config {H}/Caddyfile", "{H}/data/certificates/*/{D}/{D}.crt",
       f"echo {CADDY}", {"Caddyfile": caddyfile(8091, 8491)}, 8091)
server("caddy-debian12", "Caddy", "debian12", "caddy run --config {H}/Caddyfile", "{H}/data/certificates/*/{D}/{D}.crt",
       "caddy version | awk '{{print $1}}' | sed 's/^v//'", {"Caddyfile": caddyfile(8092, 8492)}, 8092)


def traefik(rid, port, tls, hours=None):
    static = ("log: {level: INFO, noColor: true}\nentryPoints:\n  web: {address: ':%d'}\n  websecure: {address: ':%d'}\n"
              "providers: {file: {filename: '{H}/dynamic.yml'}}\ncertificatesResolvers:\n  le:\n    acme:\n"
              "      caServer: '{DIR}'\n      email: 'renew64@{D}'\n      storage: '{H}/acme.json'\n"
              "      caCertificates: ['{W}/front/ca.pem']\n%s      httpChallenge: {entryPoint: web}\n") % (
                  port, tls, f"      certificatesDuration: {hours}\n" if hours else "")
    dynamic = ("http:\n  routers:\n    r: {rule: 'Host(`{D}`)', entryPoints: [websecure], service: 'noop@internal',"
               " tls: {certResolver: le}}\n")
    server(rid, "Traefik", "vm", "{W}/traefik --configFile={H}/static.yml", "{H}/acme.json", f"echo {TRAEFIK}",
           {"static.yml": static, "dynamic.yml": dynamic}, port, f"certificatesDuration: {hours}" if hours else "default", retry=port + 100)


traefik("traefik", 8093, 8493)
traefik("traefik-1536", 8094, 8494, 1536)
