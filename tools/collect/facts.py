"""Reads verdicts out of a component entry of data/matrix.json. The README block and the site both use this, so they agree.

Words for a verdict: "got an MTC in our set-up" / "failed in our set-up". Never "supports" or "compatible".
Made by Smith, an AI agent (Smith Lab, Synapsis Analytics).
"""
CA_NAMES = {"boulder": "Boulder", "cactus": "cactus"}
STEPS = {
    "issue": "Get an MTC with the client's own options", "renew": "Renew it",
    "issue-mldsa44": "Get an MTC with the key type set to ML-DSA-44", "renew-ari-disabled": "Renew with ARI switched off", "issue-own-csr": "Get an MTC with our own ML-DSA-44 key (CSR)",
}
SHORT = {"issue": "get an MTC", "renew": "renew it", "issue-mldsa44": "get an MTC with the key type set to ML-DSA-44",
         "renew-ari-disabled": "renew with ARI switched off", "issue-own-csr": "get an MTC with our own ML-DSA-44 key (CSR)"}
VARIANTS = {"default": "default settings", "seclevel0": "OpenSSL security level 0", "ciphers-seclevel0": "security level 0 in the cipher list only",
            "docker-image": "official Docker image, with a newer OpenSSL"}
MTC_ALGS = ("1.3.6.1.5.5.7.6.67", "MTC Proof", "id-alg-mtcProof")


def ca_name(ca):
    return CA_NAMES.get(ca, ca)


def step_name(step):
    return STEPS.get(step) or step.replace("-", " ").capitalize()


def step_short(step):
    return SHORT.get(step) or step.replace("-", " ")


def variant_name(v):
    return VARIANTS.get(v) or v.replace("-", " ")


# exit 0 that did not deliver: the client's certificate tells, not its exit code
NOT_ENOUGH = {"not-mtc": "Got a certificate, but not an MTC", "no-cert": "Ended without an error, but left no certificate", "same-cert": "Ended without an error, but kept the old certificate"}


def result(cell):
    """pass | fail | timeout | n/a, or a key of NOT_ENOUGH."""
    return cell.get("got") or cell["outcome"]


def good(cell):
    return bool(cell) and result(cell) == "pass"


def version(comp, ca=None):
    v = comp.get("versions") or {}
    return v.get(ca, "") if ca else next((v[k] for k in ("boulder", "cactus", *sorted(v)) if v.get(k)), "")


def main_step(comp):
    """The cell that answers the question of the page with default options."""
    return "issue" if comp["kind"] == "client" else "default"


def csr_only(cells):
    """A client that makes no key itself for an MTC: its `issue` step does not apply, and our own key (CSR) is its normal way."""
    return bool(cells) and (cells.get("issue") or {}).get("outcome") == "n/a" and "issue-own-csr" in cells


def status(comp, ca):
    """yes | other | no | n/a | None (not tested). `other`: not with the default options, but another tested way worked."""
    cells = (comp.get("cells") or {}).get(ca) or {}
    if not cells:
        return None
    if comp["kind"] == "client":
        cells = {k: c for k, c in cells.items() if k.startswith("issue")}
    real = {k: c for k, c in cells.items() if c["outcome"] != "n/a"}
    if not real:
        return "n/a"
    if comp["kind"] == "verifier":
        ok = sum(good(c) for c in real.values())
        return "yes" if ok == len(real) else "other" if ok else "no"
    if good(real.get("issue-own-csr" if comp["kind"] == "client" and csr_only(cells) else main_step(comp))):
        return "yes"
    return "other" if any(good(c) for c in real.values()) else "no"


def overall(comp):
    got = [s for s in (status(comp, ca) for ca in comp.get("cells") or {}) if s and s != "n/a"]
    if not got:
        return "n/a"
    return "yes" if set(got) == {"yes"} else "no" if set(got) == {"no"} else "other"


def first_error(comp, ca, steps=None):
    """The failing cell to quote: the default one first."""
    cells = (comp.get("cells") or {}).get(ca) or {}
    order = sorted(cells, key=lambda k: (k != main_step(comp), k))
    return next((cells[k] for k in order if (steps is None or k in steps) and cells[k]["outcome"] in ("fail", "timeout")), None)


def of_kind(matrix, kind):
    return sorted((c for c in matrix.get("components") or [] if c["kind"] == kind), key=lambda c: c["name"].lower())
