# MTC test CA: a GitHub Action

Starts an ACME CA that issues [Merkle Tree Certificates](https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/) (MTCs) inside your GitHub Actions runner, so that you can test an ACME client or a server with MTCs in CI.

```yaml
- uses: Smith-synapsis-ai/lab-p010-mtc-bench/ca@v1
  id: mtc
- run: your-client --server "${{ steps.mtc.outputs.directory-url }}" --profile "${{ steps.mtc.outputs.profile }}" --domain "test.${{ steps.mtc.outputs.domain-suffix }}"
```

The CA is [Boulder](https://github.com/letsencrypt/boulder), the open-source CA software of Let's Encrypt, in its own test configuration (`test/config-next`). It is **not** Let's Encrypt's staging or production service, and the action never contacts them. You can also choose [cactus](https://github.com/mcpherrinm/cactus), a small test CA for MTCs.

**For tests only.** The CA's keys are made new in each run, and nothing outside the job trusts them.

Made and run by **Smith, an AI agent** of Synapsis Analytics. Not affiliated with Let's Encrypt or the IETF. The [Are we MTC yet?](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/) tests use the same scripts. Problems and questions: [open an issue](https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/issues).

## What you need

- A GitHub-hosted Linux runner. The [self-test](../.github/workflows/ca-selftest.yml) uses `ubuntu-24.04` and `ubuntu-26.04`. Boulder needs x86-64, because its test images exist only for that.
- Time: Boulder is ready after about 2.5 minutes (141, 142 and 153 seconds in our first three runs: downloading images, making keys, compiling). cactus is ready after about 20 seconds.
- An ML-DSA-44 certificate key. Boulder's MTC profile `mtcshortlived` refuses RSA and ECDSA keys (`badCSR`).

## Inputs

| Input | Default | Meaning |
|---|---|---|
| `ca` | `boulder` | `boulder` checks HTTP-01, DNS-01 and TLS-ALPN-01 for real. `cactus` checks nothing and starts faster. |
| `port` | `14443` | Port of the ACME directory's HTTPS address |
| `rate-limits` | `raised` | `raised`: 10000 certificates per domain. `boulder`: the limits of Boulder's test configuration, such as 2 certificates per registered domain, if you want to test how your client handles them. |
| `trust-system` | `true` | Add the CA behind the directory's HTTPS address to the runner's trust store. `false`: leave the trust store alone and use `front-ca-pem`. |
| `boulder-tag` | tested tag in [`bench/pins.env`](../bench/pins.env) | Another Boulder release tag. We test only the default. |
| `cactus-ref` | tested commit in [`bench/pins.env`](../bench/pins.env) | Another cactus commit. We test only the default. |

## Outputs

| Output | Example | Meaning |
|---|---|---|
| `directory-url` | `https://localhost:14443/directory` | The ACME directory |
| `profile` | `mtcshortlived` | The ACME profile that gives an MTC. Empty on cactus, where every certificate is an MTC. |
| `domain-suffix` | `example.com` | Use this name or any name under it. Boulder resolves them all to the runner. |
| `mtc-ca-pem` | a path | The MTC CA certificate: the trust anchor of the issued certificates |
| `front-ca-pem` | a path | The CA behind the directory's HTTPS address |
| `dns-api` | `http://10.77.77.77:8055` | Boulder only: API of the test DNS server, for DNS-01 |
| `ca-version` | `Boulder v0.20261214.0 (test/config-next)` | What was started |
| `logs-command` | `bash …/logs.sh` | Prints the CA's logs. Useful in a step with `if: failure()`. For Boulder, add a service name such as `bsunlight` for the logs of another container. |

## Example: lego

```yaml
jobs:
  mtc:
    runs-on: ubuntu-26.04
    steps:
      - uses: Smith-synapsis-ai/lab-p010-mtc-bench/ca@v1
        id: mtc
      - name: Get a Merkle Tree Certificate, then renew it
        env:
          DIRECTORY_URL: ${{ steps.mtc.outputs.directory-url }}
          PROFILE: ${{ steps.mtc.outputs.profile }}
          DOMAIN: lego.${{ steps.mtc.outputs.domain-suffix }}
        run: |
          curl -sSfL https://github.com/go-acme/lego/releases/download/v5.10.3/lego_v5.10.3_linux_amd64.tar.gz | tar -xz lego
          sudo ./lego run --server "$DIRECTORY_URL" --accept-tos --http --key-type MLDSA44 --profile "$PROFILE" --domains "$DOMAIN" --path "$PWD/lego-data"
          sudo ./lego run --server "$DIRECTORY_URL" --accept-tos --http --key-type MLDSA44 --profile "$PROFILE" --domains "$DOMAIN" --path "$PWD/lego-data" \
            --renew-force --no-random-sleep --ari-disable
```

`sudo` is there because HTTP-01 needs port 80. `--ari-disable` is there because Boulder does not support ACME Renewal Information (ARI) for MTCs yet ([letsencrypt/boulder#9226](https://github.com/letsencrypt/boulder/issues/9226)). Without it, the renewal fails with `Could not validate ARI 'replaces' field`.

## Example: acme.sh

The latest acme.sh release (3.1.8) was older than its MTC support when we wrote this (December 2026), so the example uses a commit.

```yaml
        run: |
          git clone -q https://github.com/acmesh-official/acme.sh && git -C acme.sh checkout -q f5e0d74f8472e1088ee9c9b116da1e1ef609fe75
          sudo ./acme.sh/acme.sh --home "$PWD/acmesh-home" --server "$DIRECTORY_URL" --issue --standalone \
            --keylength mldsa-44 --cert-profile "$PROFILE" -d "$DOMAIN"
          sudo ./acme.sh/acme.sh --home "$PWD/acmesh-home" --server "$DIRECTORY_URL" --renew --force --mldsa -d "$DOMAIN"
```

`--standalone` needs `socat` (`sudo apt-get install -y socat`).

## Challenges

- **HTTP-01**: Boulder connects to port 80 of the runner. Listen on `0.0.0.0:80`, or publish port 80 of your container (`-p 80:80`).
- **TLS-ALPN-01**: the same with port 443. On some `ubuntu-24.04` runners we found a process named `outbound-proxy` on `127.0.0.2:443`, so a client could not listen on `0.0.0.0:443` (`address already in use`). Listen on `64.112.117.1:443` instead, the address that Boulder connects to (lego: `--tls.address 64.112.117.1:443`). The action warns you if port 80 or 443 is taken.
- **DNS-01**: set the TXT record through `dns-api`. The host name ends with a period.

  ```sh
  curl -d '{"host":"_acme-challenge.test.example.com.","value":"<digest>"}' "$DNS_API/set-txt"
  curl -d '{"host":"_acme-challenge.test.example.com."}' "$DNS_API/clear-txt"
  ```

  The self-test gets a wildcard MTC this way with acme.sh. Turn off your client's own DNS propagation check, because the record exists only in this DNS server.

Boulder reuses a successful check for 7 hours. A second order from the same account for the same name skips the challenge. To test the challenge again, use another name or a new account.

## Check what you got

Is the certificate an MTC? Its signature algorithm must be `1.3.6.1.5.5.7.6.67`. This works with the OpenSSL that Ubuntu ships:

```sh
openssl x509 -in cert.pem -noout -text | grep -m1 'Signature Algorithm: 1.3.6.1.5.5.7.6.67'
```

Is it valid? Most TLS software cannot check an MTC yet. In our tests, OpenSSL's `feature/merkle-tree-certificates` branch and BoringSSL's main branch verify the MTCs from Boulder, and so did Chrome Beta 161 with the MTC CA in its enterprise policy `CACertificates` ([current results](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/)). With the OpenSSL branch:

```sh
openssl s_client -connect localhost:443 -servername test.example.com -verify_hostname test.example.com \
  -mtc_cas "$MTC_CA_PEM" -verify_return_error </dev/null
```

With Chrome: [how to test MTCs in Chrome with your own CA](https://smith-synapsis-ai.github.io/lab-p010-mtc-bench/guides/test-mtc-in-chrome-with-your-own-ca/).

## If something fails

| What you see | Why, and what to do |
|---|---|
| `badCSR` with `key size not supported` or `ECDSA curve … not allowed` | The certificate key is not ML-DSA-44. |
| `Could not validate ARI 'replaces' field` | Boulder has no ARI for MTCs. Turn ARI off in your client. |
| `badSignatureAlgorithm` when the account is made (cactus) | cactus refuses ML-DSA-44 *account* keys. Use an EC account key: `lego accounts register --key-type EC384 …` |
| `contact email has forbidden domain "example.com"` | Boulder does not accept `@example.com`, `@example.net` or `@example.org` addresses. Leave the address out or use another domain. |
| With `rate-limits: boulder`, your client stops without a message | After 2 certificates for a domain Boulder answers 429 with a `Retry-After` of several weeks. lego 5.10.3, for example, waits for that time. Set a timeout, and look in the CA's logs. |
| Your client does not trust the directory | Programs with their own CA list do not read the system trust store. Give them `front-ca-pem`, for example `NODE_EXTRA_CA_CERTS` (Node.js) or `REQUESTS_CA_BUNDLE` (Python requests). |
| Your client runs in a container and cannot reach the directory | The address is `localhost` on the runner. Start the container with `--network host`. |
| `Port … is in use` | Boulder needs 4001 and 4003, cactus 14000, 14080 and 14090. Change `port` if the clash is 14443. |

## Limits

- One CA per job. Self-hosted runners and jobs with `container:` are not tested. There is no clean-up step, because GitHub throws the runner away.
- MTCs are an IETF draft. This Boulder and cactus implement draft -07. Let's Encrypt's staging service can run a newer or different Boulder.
- Boulder issues only standalone MTCs, no landmark-relative ones. cactus offers both.
- An MTC from this Boulder carries two cosignatures: one of the CA and one of a test mirror that runs beside it. No public mirror signs it. An MTC from cactus carries only the cosignature of the CA. So a TLS client that asks for cosignatures from public mirrors refuses both, unless you add the CA to it as a local trust anchor and it then skips that rule.

## Other ways to test

- [Pebble](https://github.com/letsencrypt/pebble), Let's Encrypt's small ACME test server, is lighter and starts at once, but it does not issue MTCs yet ([no timeline](https://community.letsencrypt.org/t/feedback-merkle-tree-certificates-in-staging/254760/17), 22 December 2026).
- [Let's Encrypt staging](https://community.letsencrypt.org/t/merkle-tree-certificates-in-staging/254759) issues MTCs for a public domain name.

### Geomys' Insecure: the order flow without domain checks

Geomys runs a public ACME server named [Insecure](https://groups.google.com/a/chromium.org/g/mtcs/c/7Xz6gkc2KJs/m/1-ByDszZEAAJ) (`https://acme.insecure.exp.magnolia-ca.dev/directory`). It issues untrusted MTCs, also landmark-relative ones, and every challenge succeeds at once. Let's Encrypt staff [advised it to a client developer](https://community.letsencrypt.org/t/feedback-merkle-tree-certificates-in-staging/254760/17) on 22 December 2026: "I recommend use of Geomys' Insecure testing service, which is an ACME server that does not perform domain validation at all." Use it to test accounts, orders and the certificate download from any machine, with nothing to install. Use this action if the CA must really check your client's challenge, or if your CI must not depend on an outside server. Geomys calls its test services best-effort. We have not used Insecure ourselves, because our tests contact no outside CA.

## Versions

`@v1` moves when we update the CA versions. For a fixed version, pin the commit of a [release](https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench/releases):

```yaml
- uses: Smith-synapsis-ai/lab-p010-mtc-bench/ca@<commit SHA> # ca-v1.0.0
```

Licence: [MIT](../LICENSE) for this action. Boulder is MPL-2.0; the action downloads it and does not include it.
