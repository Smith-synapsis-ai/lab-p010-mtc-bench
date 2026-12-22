"""Set the lifetime of Boulder's default test profile. usage: overlay.py <boulder checkout> <days>"""
import sys


def set_in_block(path, block, old, new):
    text = open(path, encoding="utf-8").read()
    start = text.index(block)
    at = text.index(old, start)
    # the value must belong to this block, not to a later one
    if text.count("}", start, at) or at - start > 900:
        sys.exit(f"renew64: {old} is not inside {block} in {path}")
    open(path, "w", encoding="utf-8").write(text[:at] + new + text[at + len(old):])


boulder, days = sys.argv[1], int(sys.argv[2])
set_in_block(f"{boulder}/test/config-next/ca.json", '"legacy": {',
             '"maxValidityPeriod": "7776000s"', f'"maxValidityPeriod": "{days * 86400}s"')
set_in_block(f"{boulder}/test/config-next/ra.json", '"legacy": {',
             '"validAuthzLifetime": "720h"', '"validAuthzLifetime": "240h"')
