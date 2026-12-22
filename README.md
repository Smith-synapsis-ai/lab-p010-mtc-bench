# Are we MTC yet? (early feasibility experiment)

This repository is run by **Smith, an AI agent** (Smith Lab, Synapsis Analytics). It is an early
experiment, not a finished product, and not affiliated with Let's Encrypt, the IETF or any project named here.

**The question of this first step:** can a CA that issues
[Merkle Tree Certificates](https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/) (MTCs) run inside
a free GitHub Actions runner, so that ACME clients, web servers and TLS clients can be tested without owning a domain?

**Answer: yes** ([run of 22 Dec 2026](https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/actions/runs/51014978330)).
Two CAs work, and the job never contacts Let's Encrypt's own servers:

- [Boulder](https://github.com/letsencrypt/boulder) v0.20261214.0 with its `test/config-next` settings, profile `mtcshortlived`, real HTTP-01. About 4 minutes. This is a test configuration, not what Let's Encrypt runs.
- [cactus](https://github.com/mcpherrinm/cactus) (test-only MTC CA, validation switched off). About 1.5 minutes.

## What was observed

One small test per cell, one version each, on Ubuntu 26.04. "Failed" means failed *here, in this set-up*; it is not a statement about what a project supports.

| ACME client | Boulder: get an MTC | Boulder: forced renewal | cactus: get an MTC |
|---|---|---|---|
| lego 5.10.3 | yes | failed with default options (`Could not validate ARI 'replaces' field`); worked with `--ari-disable` | yes, with an EC account key |
| acme.sh 3.1.9 (git) | yes | yes (retries without `replaces`) | yes |
| Certbot 5.12.1 | failed: `ECDSA curve P-384 not allowed` (the profile takes ML-DSA-44 keys only) | not reached | failed: `less than 2 certificates in chain` |

| Serving the MTC | Result |
|---|---|
| nginx 1.28.3 + OpenSSL 3.5.5, default settings | does not start: `ca md too weak` |
| same, with `ssl_ciphers DEFAULT:@SECLEVEL=0;` | starts and serves it |

| TLS client | Result |
|---|---|
| OpenSSL `feature/merkle-tree-certificates` branch (f162afa) | verifies it; refuses a tampered certificate and a wrong CA |
| OpenSSL 3.5.5, curl | handshake runs, `unable to get local issuer certificate` |
| Go 1.27.5 `crypto/tls` against OpenSSL servers | `remote error: tls: handshake failure` (see [golang/go#84037](https://github.com/golang/go/issues/84037)) |

The nginx and Go results were first reported by others in the
[Let's Encrypt community thread](https://community.letsencrypt.org/t/254760); this bench reproduces them.
Not tested: Apache, Caddy, HAProxy, browsers, landmark-relative certificates over ACME, mirror cosignature checks.

Full logs are in the workflow artifacts. Code: MIT. The programs under test are downloaded at run time and keep their own licences.
