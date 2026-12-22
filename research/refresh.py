#!/usr/bin/env python3
"""Refresh research/upstream.json: title, state and date of every GitHub issue / pull request it links to.

Standard library only; reads the public GitHub API through the `gh` command. It never writes to GitHub.
The summaries are written by hand: when a state changes, this script prints the line so that a person (or Smith)
re-reads the thread and corrects the summary. Usage: python3 research/refresh.py [--check]
"""
import datetime
import json
import pathlib
import re
import subprocess
import sys

FILE = pathlib.Path(__file__).with_name("upstream.json")
ISSUE = re.compile(r"https://github\.com/([\w.-]+/[\w.-]+)/(?:issues|pull)/(\d+)$")


def lookup(repo, number):
    out = subprocess.run(["gh", "api", f"repos/{repo}/issues/{number}"], capture_output=True, text=True, check=True)
    d = json.loads(out.stdout)
    merged = (d.get("pull_request") or {}).get("merged_at")
    state = "merged" if merged else d["state"]
    if repo == "openssl/openssl" and d.get("pull_request") and state == "closed":
        state = "closed; OpenSSL merges outside GitHub"  # so GitHub never shows "merged" there
    return {"title": d["title"], "state": state, "date": d["created_at"][:10]}


def main():
    data, cache, changed = json.loads(FILE.read_text()), {}, 0
    for kind in ("clients", "servers", "verifiers", "cas"):
        for entry in data[kind]:
            for item in entry["tracking"]:
                m = ISSUE.match(item["url"])
                if not m:
                    continue
                if m.groups() not in cache:
                    cache[m.groups()] = lookup(*m.groups())
                new = cache[m.groups()]
                if any(item.get(k) != v for k, v in new.items()):
                    print(f"{entry['kind']}/{entry['id']}: {item['url']}: {item.get('state')} -> {new['state']}")
                    item.update(new)
                    changed += 1
    if "--check" not in sys.argv:
        data["links_refreshed_at"] = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        FILE.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
    print(f"{len(cache)} GitHub threads read, {changed} entries changed")


if __name__ == "__main__":
    main()
