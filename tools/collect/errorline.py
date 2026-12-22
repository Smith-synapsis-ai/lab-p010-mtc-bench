#!/usr/bin/env python3
"""Picks the one public error line out of a component's log.

The rule that matters: never invent text. The line comes from the log as the tool printed it; the only edits are
removals (colour codes, the tool's own clock and process id, the runner's folder names) and a cut at 400 characters.

  pick(log)  -> the public error line, or None when the tool printed none that we recognise
  core(line) -> the part people search for, e.g. "ca md too weak" (a piece of the line, unchanged; only an address
                that is new in each run, such as the one of an order, is cut to "https://...")
  slug(text) -> "ca-md-too-weak", the address of the error page

Python standard library only. Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
import re

ANSI = re.compile(r"\x1b\[[0-9;?]*[ -/]*[@-~]|\x1b\][^\x07]*\x07")
PEM = re.compile(r"-----BEGIN ([A-Z0-9 ]+)-----.*?(?:-----END \1-----|\Z)", re.S)
# folders of the runner: the checkout (GitHub doubles the repository name), the temp folder, the home folder
# session secrets that s_client prints; they belong to a throwaway test connection, and still have no place in public data
SESSION = re.compile(r"^ *(?:Master-Key|Session-ID|Resumption PSK|PSK identity)[^\n]*\n|^ *TLS session ticket:\n|^ *[0-9a-f]{4} - (?:[0-9a-f]{2}[ -]){2,}[^\n]*\n", re.M)
PATHS = [
    re.compile(r"/home/runner/work/_temp/"),
    re.compile(r"/home/runner/work/([\w.-]+)/\1/"),
    re.compile(r"(?:/private)?/tmp/(?:tmp\.[A-Za-z0-9]+/|tmp[A-Za-z0-9_]{8}/)?"),
    re.compile(r"/home/runner/"),
]
CLOCKS = [
    re.compile(r"^\[?\d{4}[-/]\d\d[-/]\d\d[T ]\d\d:\d\d:\d\d(?:[.,]\d+)?(?:Z|\s?[+-]\d\d:?\d\d)?\]?\s*"),
    re.compile(r"^\[(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) [A-Z][a-z]{2} +\d+ \d\d:\d\d:\d\d(?:\.\d+)?(?: [A-Z]{3,4})? \d{4}\]\s*"),
    re.compile(r"^(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) [A-Z][a-z]{2} +\d+ \d\d:\d\d:\d\d(?: [A-Z]{3,4})? \d{4}:?\s+"),
]
PIDS = [
    (re.compile(r"^(\[\w+\]) \d+#\d+: (?:\*\d+ )?"), r"\1 "),                 # nginx: [emerg] 23345#23345:
    (re.compile(r"\s*\[pid \d+(?::tid \d+)?\]"), ""),                         # Apache
    (re.compile(r"^(\[\w+\])\s+\(\d+\)\s*:\s*"), r"\1 "),                     # HAProxy: [ALERT]    (1234) :
    (re.compile(r"\(node:\d+\)\s*"), ""),                                     # Node.js warnings
    (re.compile(r"\b[0-9A-F]{12,16}:(?=error:)"), ""),                        # OpenSSL thread id
]


def strip_paths(text):
    for p in PATHS:
        text = p.sub("", text)
    return text


def clean(text):
    """A log that can be published: no colour codes, no certificates or keys, no runner folders."""
    text = ANSI.sub("", text or "").replace("\r\n", "\n").replace("\r", "\n").replace("\0", "")
    return strip_paths(SESSION.sub("", PEM.sub(lambda m: f"[{m[1].lower()} removed from this log]", text)))


def tidy(line):
    line = line.strip()
    for c in CLOCKS:
        line = c.sub("", line)
    for p, to in PIDS:
        line = p.sub(to, line)
    line = re.sub(r"\s+", " ", line).strip()
    return line if len(line) <= 400 else line[:397].rstrip() + "..."


def split_log(log):
    """(command, output lines). lib.sh writes the command on the first line as `+ ...`; any other `+ ` line is a command too."""
    lines = clean(log).splitlines()
    command = lines[0][2:].strip() if lines and lines[0].startswith("+ ") else ""
    return command, [x for x in lines if not x.startswith("+ ")]


NOISE = re.compile(
    r"^(at\s|Traceback|File \"|Ask for help|Saving debug log|More details here|curl failed to verify|establish a secure|how to fix it|"
    r"bench: |DEBUG|INFO\b|# |\{\"level\":\"(?:info|debug|warn)\"|\* |[<>{}] |[A-Za-z0-9+/=]{60,}$|-+$|\^+$)")

# Strongest first. (pattern, which match to take). The first match names the cause in server and TLS logs; ACME clients
# print retries and warnings first and the fatal line last.
RULES = [
    (re.compile(r"^verify error:num=\d+:"), 0),                                       # openssl s_client
    (re.compile(r"^Verification error:"), 0),
    (re.compile(r"^curl: \(\d+\)"), 0),
    (re.compile(r"^verified: no:"), 0),                                               # tools/goclient
    (re.compile(r"^\"detail\": *\"."), -1),                                             # the CA's answer, printed as JSON over several lines
    (re.compile(r"urn:ietf:params:acme:error:(?!badNonce).*[\w)\]]"), -1),              # the CA's answer in the client's own line
    (re.compile(r"^Error finalizing order\b|^failed to parse fullchain"), -1),        # Certbot
    (re.compile(r"\b(?:ca md too weak|ee key too small|unknown certificate type|no suitable signature algorithm)\b"), 0),
    (re.compile(r"^\[(?:emerg|alert|crit)\]|^\[ALERT\]", re.I), 0),                   # nginx, HAProxy
    (re.compile(r"\berror:[0-9A-Fa-f]{8}:(?!SSL routines:tls_post_process_server_certificate)"), 0),   # OpenSSL's error queue
    (re.compile(r"^\*\*\* (?:Fatal error|Verification failed|PKI verification)|The certificate is NOT trusted"), 0),   # gnutls-cli
    (re.compile(r"^(?:[\w.]+\.)?[A-Z]\w*(?:Error|Exception)\b[^:]*:\s*\S"), -1),      # Python, Node.js, PowerShell
    (re.compile(r"^\d+: (?:invalid|received|unexpected|.*(?:error|fail|alert|unsupported))", re.I), -1),   # Rust: "Caused by:" list, the last one is the root
    (re.compile(r"^(?:Uncaught )?Error(?: \[\w+\])?:\s*\S"), 0),
    (re.compile(r"^Error error=|\bERROR\b|^(?:error|fatal|\+ ERROR|ERROR):", re.I), -1),
    (re.compile(r"\berror\b[\s:\"]|\bfailed\b|\bfailure\b|\bfatal\b|\bcannot\b|\bcould not\b|\bunable to\b|\bnot supported\b|\binvalid\b|\bunsupported\b|\bunrecognized\b|\bunknown\b", re.I), 0),
]


def pick(log):
    lines = [x for x in (tidy(x) for x in split_log(log)[1]) if x]
    quiet = [x for x in lines if not NOISE.match(x)]
    for rule, which in RULES:
        found = [x for x in quiet if rule.search(x)]
        if found:
            return found[which]
    return None


def words(text):
    """Words with a letter in them: a bare number or OID says nothing without the words before it."""
    return re.findall(r"[A-Za-z][\w'-]*", text)


def unwrap(s):
    """The message inside one line of JSON: a log record, or the "detail" of a problem document."""
    m = re.match(r'^"detail": *"((?:[^"\\]|\\.)*)', s)
    if not m and s.startswith("{"):
        m = re.search(r'"error":"((?:[^"\\]|\\.)*)', s) or re.search(r'"msg":"((?:[^"\\]|\\.)*)', s)
    return re.sub(r"\\(.)", r"\1", m[1]) if m else s


ONE_TIME_URL = re.compile(r"(https?://)[^\s\"'<>/]+/[^\s\"'<>]*?(?:[0-9a-f]{16,}|[\w-]{40,})[^\s\"'<>]*?(?=[:,.;)]*(?:[\s\"'<>]|$))")


def core(line):
    """The searchable part of the line, copied from it, without addresses that were made for one order."""
    return ONE_TIME_URL.sub(r"\1...", piece(line))


def piece(line):
    s = unwrap((line or "").strip())
    if not s:
        return ""
    m = re.search(r"\berror:[0-9A-Fa-f]{8}:[^:]*:[^:]*:([^:()]+)", s)
    if m:                                             # error:0A00018E:SSL routines::ca md too weak
        return m[1].strip(" .\"'")
    m = re.match(r"^verify error:num=\d+:(.+)$", s) or re.match(r"^Verification error: (.+)$", s) or re.match(r"^curl: \(\d+\) (.+)$", s)
    if m:
        s = m[1]
    else:
        m = re.search(r"urn:ietf:params:acme:error:\w+\W+(\w.*)$", s)
        s = m[1] if m else s
        said = [x for x in s.split(" :: ") if not x.startswith("Error finalizing order")]
        if m or len(said) < len(s.split(" :: ")):     # what the CA said, without the client's wrapper and the request it quotes
            s = next((x for x in said if len(words(x)) >= 3), s)
    s = re.sub(r"\s*\((?:\d+\)\s*$|_ssl\.c|ca=|possibly because).*$", "", s)
    s = re.split(r" \{ |; (?=if |try |see )", s)[0]
    s = re.split(r"\\n|, url: ?$", s)[0].rstrip(" .\"'")
    parts = re.split(r"(\s*::\s+|:\s+|\s::\s)", s)    # keeps the separators, so the result is still a piece of the line
    out = parts[-1]
    for i in range(len(parts) - 3, -1, -2):
        if len(words(out)) >= 3:
            break
        out = parts[i] + parts[i + 1] + out
    return out.strip(" .\"")


def slug(text):
    s = re.sub(r"https?://\S+", " ", (text or "").lower())
    s = re.sub(r"[\"'`]", "", s)
    s = re.sub(r"\b[0-9a-f]{16,}\b", " ", s)           # serial numbers and hashes change from run to run
    s = re.sub(r"\b[\w-]+-bench\.com\b", " ", s)       # the bench's own host names
    return "-".join(re.findall(r"[a-z0-9]+", s)[:12])[:90].strip("-")
