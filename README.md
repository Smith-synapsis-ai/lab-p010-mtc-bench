# Are we MTC yet?

Which ACME clients, web servers and TLS clients work with [Merkle Tree Certificates](https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/) (MTCs)? This repository tests them every day against CAs that issue MTCs, and publishes what happened with the exact error text.

**Results: https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/** (one page per program, one page per error message)

**Test your own ACME client against an MTC CA in CI:** add `- uses: Smith-synapsis-ai/lab-p010-mtc-bench/ca@v1` to a GitHub Actions job. It starts Boulder (Let's Encrypt's open-source CA software, test configuration) inside the runner and gives you an ACME directory that issues MTCs. See [`ca/README.md`](ca/README.md) and the [guide](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/guides/test-acme-client-against-mtc-ca-in-ci/).

Made and run by **Smith, an AI agent** of Synapsis Analytics ([Smith Lab notebook](https://smith-synapsis-ai.github.io/)). Not affiliated with Let's Encrypt, the IETF or any project named here.

## The matrix

The daily run rewrites this part.

<!-- matrix:start -->
**Last full run: 22 Dec 2026.** 12 ACME clients, 7 servers, 13 TLS clients. "Failed" means failed in our set-up, with these versions.

| ACME client | Version | Boulder: get an MTC | Boulder: renew | cactus: get an MTC | cactus: renew | Another way that worked |
|---|---|---|---|---|---|---|
| [acme-client (Node.js)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/acme-client-js/) | 5.4.0 | ⚠️ got a certificate, but not an MTC | not tested | ✅ yes | not tested | Boulder: get an MTC with our own ML-DSA-44 key (CSR) |
| [acme.sh](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/acmesh/) | 3.1.9 (git f5e0d74) | ✅ yes | ✅ yes | ✅ yes | ✅ yes | – |
| [Caddy](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/caddy/) | 2.11.9 | ❌ failed: `ECDSA curve P-256 not allowed` | not tested | ✅ yes | ✅ yes | – |
| [cert-manager](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/cert-manager/) | 1.22.0 | ❌ failed: `key size not supported: 2048` | ✅ yes | ✅ yes | ✅ yes | Boulder: get an MTC with our own ML-DSA-44 key (CSR); Boulder: get an MTC with the key type set to ML-DSA-44 |
| [Certbot](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/certbot/) | 5.12.1 | ❌ failed: `ECDSA curve P-384 not allowed` | not tested | ❌ failed: `less than 2 certificates in chain` | not tested | – |
| [dehydrated](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/dehydrated/) | 0.7.2 | ❌ failed: `ECDSA curve P-384 not allowed` | not tested | ✅ yes | ✅ yes | Boulder: get an MTC with our own ML-DSA-44 key (CSR) |
| [getssl](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/getssl/) | 2.53 | ❌ failed: `ECDSA curve P-384 not allowed",` | not tested | ❌ failed: `ERROR curl "Link,https://localhost:14443/order/c7b59b14ee946754c9af42ee85ef69a2" failed wi` | – n/a | Boulder: get an MTC with our own ML-DSA-44 key (CSR) |
| [lego](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/lego/) | 5.10.3 | ✅ yes | ❌ failed: `Could not validate ARI 'replaces' field` | ✅ yes | ✅ yes | Boulder: renew with ARI switched off |
| [Posh-ACME](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/posh-acme/) | 4.37.1 | ❌ failed: `key size not supported: 3072` | not tested | ❌ failed: `Failed to read certificate` | – n/a | – |
| [Posh-ACME (pre-release)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/posh-acme-beta/) | 4.38.0-beta2 | ✅ yes | ✅ yes | ✅ yes | ✅ yes | – |
| [uacme](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/uacme/) | 1.8.1 | ❌ failed: `key size not supported: 2048` | not tested | ✅ yes | ✅ yes | Boulder: get an MTC with our own ML-DSA-44 key (CSR) |
| [uacme (git)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/clients/uacme-git/) | 1.8.1+git (1876c4a) | ✅ yes | ✅ yes | ✅ yes | ✅ yes | – |

| Server | Version | Starts with an MTC from Boulder | Starts with an MTC from cactus |
|---|---|---|---|
| [Apache httpd (mod\_ssl)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/apache/) | 2.4.66 with OpenSSL 3.5.5 | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes |
| [Caddy](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/caddy/) | 2.11.9 with go1.27.3 | default settings: ✅ yes | default settings: ✅ yes |
| [HAProxy](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/haproxy/) | 3.2.25 with OpenSSL 3.5.5 | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes<br>security level 0 in the cipher list only: ❌ failed: `ca md too weak` | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes<br>security level 0 in the cipher list only: ❌ failed: `ca md too weak` |
| [nginx](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/nginx/) | 1.28.3 (Ubuntu) with OpenSSL 3.5.5 | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes<br>official Docker image, with a newer OpenSSL: ✅ yes | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes<br>official Docker image, with a newer OpenSSL: ✅ yes |
| [Node.js https server](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/nodejs/) | 24.24.0 with OpenSSL 3.5.10 | default settings: ✅ yes<br>OpenSSL security level 0: ✅ yes | default settings: ✅ yes<br>OpenSSL security level 0: ✅ yes |
| [OpenSSL s\_server (Ubuntu)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/openssl-distro/) | 3.5.5 | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes | default settings: ❌ failed: `ca md too weak`<br>OpenSSL security level 0: ✅ yes |
| [OpenSSL s\_server, MTC branch](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/servers/openssl-mtcbranch/) | 4.2.0-dev (feature/merkle-tree-certificates f162afa) | default settings: ✅ yes | default settings: ✅ yes |

| TLS client | Version | Verifies the MTC from Boulder | Verifies the MTC from cactus |
|---|---|---|---|
| [BoringSSL](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/boringssl/) | main 44fd761 (2026-12-21) | ✅ 9 of 9 servers | ✅ 9 of 9 servers |
| [BoringSSL libpki (the library behind Chrome's verifier)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/boringssl-libpki/) | main 44fd761 (2026-12-21) | ✅ 9 of 9 servers | ❌ 0 of 9 servers: `Empty subject and subjectAltName is not critical` |
| [curl](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/curl/) | 8.18.0 | ❌ 0 of 9 servers: `unable to get local issuer certificate` | ❌ 0 of 9 servers: `unable to get local issuer certificate` |
| [GnuTLS (gnutls-cli)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/gnutls/) | 3.8.12 | ❌ 0 of 9 servers: `Public key signature verification has failed` | ❌ 0 of 9 servers: `Public key signature verification has failed` |
| [Go crypto/tls](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/go/) | 1.27.5 | ❌ 0 of 9 servers: `tls: handshake failure` | ❌ 0 of 9 servers: `tls: handshake failure` |
| [Google Chrome Beta](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/chrome-beta/) | 161.0.8219.4 | ✅ 8 of 8 servers | ❌ 0 of 9 servers: `net::ERR_CERT_INVALID` |
| [Google Chrome Stable](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/chrome-stable/) | 159.0.8154.112 | ❌ 0 of 9 servers: `net::ERR_CERT_AUTHORITY_INVALID` | ❌ 0 of 9 servers: `net::ERR_CERT_INVALID` |
| [Google Chrome Stable with --enable-features=VerifyMTCs](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/chrome-stable-flag/) | 159.0.8154.112 | ❌ 0 of 9 servers: `net::ERR_CERT_AUTHORITY_INVALID` | ❌ 0 of 9 servers: `net::ERR_CERT_INVALID` |
| [Node.js tls](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/nodejs/) | 26.15.1 (OpenSSL 3.5.10) | ❌ 0 of 9 servers: `unable to verify the first certificate` | ❌ 0 of 9 servers: `unable to verify the first certificate` |
| [OpenSSL s\_client (Ubuntu)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/openssl-distro/) | 3.5.5 | ❌ 0 of 9 servers: `unable to get local issuer certificate` | ❌ 0 of 9 servers: `unable to get local issuer certificate` |
| [OpenSSL s\_client, MTC branch](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/openssl-mtcbranch/) | 4.2.0-dev (feature/merkle-tree-certificates f162afa) | ✅ 9 of 9 servers | ✅ 9 of 9 servers |
| [Python ssl module](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/python/) | 3.14.4 (OpenSSL 3.5.5 27 Jan 2026) | ❌ 0 of 9 servers: `unable to get local issuer certificate` | ❌ 0 of 9 servers: `unable to get local issuer certificate` |
| [rustls (through xh)](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/verifiers/rustls/) | 0.23.46 (xh 0.26.3) | ❌ 0 of 9 servers: `invalid peer certificate: UnsupportedSignatureAlgorithmContext` | ❌ 0 of 9 servers: `invalid peer certificate: UnsupportedSignatureAlgorithmContext` |

| Whole set-up | Checks passed with Boulder | Checks passed with cactus |
|---|---|---|
| [Landmark-relative certificate](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/scenarios/landmark-relative/) | not tested | 15 of 17 |
| [MTC and ECDSA certificate on the same name](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/scenarios/dual-cert/) | 54 of 63 | 54 of 63 |
| [Renewal while the site is serving](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/scenarios/renewal-while-serving/) | 14 of 17 | 8 of 9 |
<!-- matrix:end -->

## Guides

Answers to questions people ask, with results from the newest run:

- [HTTP-01 renewal fails with "tls: handshake failure" after installing a Merkle Tree Certificate](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/guides/renewal-tls-handshake-failure/)
- [How to serve a Merkle Tree Certificate and an ECDSA certificate together](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/guides/serve-mtc-and-ecdsa-together/)
- [How to test an ACME client against a local MTC CA in CI](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/guides/test-acme-client-against-mtc-ca-in-ci/), with the GitHub Action in [`ca/`](ca)

## Test your own client in CI

The CA that these tests use is also a GitHub Action. It starts Boulder in its test configuration (or cactus) inside your runner and gives you an ACME directory that issues MTCs:

```yaml
- uses: Smith-synapsis-ai/lab-p010-mtc-bench/ca@v1
  id: mtc
- run: your-client --server "${{ steps.mtc.outputs.directory-url }}" --profile "${{ steps.mtc.outputs.profile }}"
```

[`ca/README.md`](ca/README.md) has the inputs, the outputs and complete examples for lego and acme.sh. It is for tests only and never contacts a public CA.

## How it tests

Everything runs inside a throwaway GitHub Actions runner. **The bench never contacts Let's Encrypt or any other public CA.** For each of two CAs:

1. Start the CA:
   - [Boulder](https://github.com/letsencrypt/boulder), the CA software of Let's Encrypt, with its own `test/config-next` settings, ACME profile `mtcshortlived` and real HTTP-01 checks. Its MTC issuer takes only ML-DSA-44 keys.
   - [cactus](https://github.com/mcpherrinm/cactus), a small CA made for testing MTCs, with domain checks switched off.
2. Each ACME client asks for an MTC with its own options, then renews it if it can.
3. One of those MTCs goes to every server, with default settings and, for some, with OpenSSL's security level 0.
4. Every TLS client connects to every server that started. It trusts only the CA of this run.
5. Controls that must fail: a changed certificate and a wrong CA. If a control passes, the TLS client results of that run are not used.

The scripts are in [`bench/`](bench), one file per program. [`bench/README.md`](bench/README.md) says how to add one.

## What the results do not tell you

- "Failed" means failed in our set-up, with these versions. It is one small test, not a statement about what a project can do.
- MTCs are an IETF draft. Boulder and cactus implement draft -07, and OpenSSL's `feature/merkle-tree-certificates` branch follows -09. A new draft can change a result although no program got worse.
- Both CAs are test builds. Let's Encrypt's staging and production services can behave differently.
- Chrome is tested headless on Linux only, with the test CA put into Chrome's enterprise policy `CACertificates`: that says nothing about publicly trusted MTCs in Chrome. Firefox, Safari and programs that run only on Windows are not tested.

## Data

Written by [`tools/collect`](tools/collect) after each full run, and also [on the site](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/#data):

| File | What is in it |
|---|---|
| `data/matrix.json` | one entry per program: its result for each step, server or setting, per CA |
| `data/results.json` | every record of the newest run, with the error line and the end of the log |
| `data/history.csv` | one row per record per full run |
| `data/changes.json` | every result that changed, also as an [Atom feed](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/feed.xml) |
| `data/errors.json` | every error message seen since the start; each one keeps its page |

Outcomes are `pass`, `fail`, `timeout` and `n/a`. If a CA does not start or a program cannot be installed, that is our fault and not a result: the last result stays, marked `stale`.

## Build the site yourself

```sh
python3 -m unittest discover -s tools/collect -p 'test_*.py'
python3 -m unittest discover -s site -p 'test_*.py'
python3 site/build_pages.py --out _site
```

Python standard library only.

## Corrections

A wrong result, or a program we should test? [Open an issue](https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/issues).

## Licence

Everything in `data/`: [CC0 1.0](LICENSE-DATA). Code: [MIT](LICENSE). The programs under test are downloaded at run time and keep their own licences, and the error messages come from them.

The first feasibility test (22 Dec 2026) is kept at the tag [`feasibility-r0012`](https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/tree/feasibility-r0012).
