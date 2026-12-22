"""Set the lifetime of Boulder's default test profile, and how long a passed domain check can be reused, as Let's Encrypt
announced them: 10 days with 64-day certificates (10 Feb 2027), 7 hours with 45-day certificates (16 Feb 2028).
usage: overlay.py <boulder checkout> <days>"""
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
             '"validAuthzLifetime": "720h"', f'"validAuthzLifetime": "{7 if days <= 47 else 240}h"')
