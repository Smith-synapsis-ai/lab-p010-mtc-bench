# The bench harness

`run.sh <ca>` starts one MTC-issuing CA inside the runner (`ca/boulder.sh` or `ca/cactus.sh`), installs every
component, lets every ACME client get and renew a certificate, serves the first certificate it got with every
server, connects to every server with every verifier, runs two negative controls that must fail, then the scenarios.
Nothing here ever talks to a public CA.

## Adding a component

One executable bash file per component in `clients/`, `servers/`, `verifiers/` or `scenarios/`; the file name is the
component id. It sources `../lib.sh` and answers these subcommands (unknown subcommand: exit 2):

| Kind | Subcommand | What it must do |
|---|---|---|
| all | `meta` | print one line of JSON: `{"name": "…", "homepage": "…", "kind": "client"}` (no network) |
| all | `install` | install it (pinned version, checksum or commit; the Chrome verifiers are the exception: they install Google's current Stable or Beta package, because that is what people run, and the exact version is recorded per run); print the exact version on the LAST line |
| client | `steps` | print the ordered steps, e.g. `issue renew` |
| client | `<step>` | run that step against `$DIR_URL` for `$DOMAIN` (HTTP-01, port 80, standalone). On success write the PEM it would serve to `$CERTS/<id>.crt` and the key to `$CERTS/<id>.key` (`save_cert`). Exit 0 = success |
| server | `variants` | print the variant names, e.g. `default seclevel0` |
| server | `start <variant> <port> <crt> <key> <name>` | start in the background, exit 0 only once it listens; on failure print the server's own error lines |
| server | `stop <variant> <port>` | stop it (best effort) |
| verifier | `verify <port> <name> <ca_pem>` | connect to `localhost:<port>` with SNI `<name>`, trust only `<ca_pem>`, check chain and hostname. Exit 0 = verified |
| scenario | `run` | run its own checks with `probe`, recording `kind=scenario id=<id> step=<step>` |

Exit codes: `0` pass, `77` not applicable (say why in one line), `124` timeout, anything else = fail.

Environment from `run.sh`: `CA`, `DIR_URL`, `PROFILE` (`mtcshortlived` on Boulder, empty on cactus), `SUFFIX`,
`DOMAIN` (clients), `CA_PEM`, `OTHER_CA_PEM` (Boulder), `ACCOUNT_KEY_EC` (cactus: it refuses ML-DSA-44 account keys),
`CACTUS_CLI`, `CACTUS_LOG_URL` (cactus), `RESULTS`, `WORK`, `CERTS`, `OPENSSL_MTC`, `BENCH`; for scenarios also
`REF_ID`, `REF_CRT`, `REF_KEY`, `REF_NAME` (the certificate the servers serve).
Helpers in `lib.sh`: `probe`, `record`, `wait_port`, `free_port80`, `make_mldsa_key`, `make_csr`, `save_cert`.

## Records

`$RESULTS/results.jsonl`, one JSON object per line: `kind` is `ca`, `meta`, `install`, `version`, `client`,
`cert`, `server`, `verifier`, `control` or `scenario`; with `id`, `step`, `server`, `variant`, `exit`, `secs` and
`log` (the file in `$RESULTS` whose first line is the command). Private keys never go into `$RESULTS`; the workflow
refuses to upload an artifact that contains one.

## CA versions

`pins.env` holds the Boulder and cactus versions. `ca/boulder.sh` and `ca/cactus.sh` read it, for the bench and for the action in [`../ca/`](../ca). It also holds the release and checksum of Boreal ACME, which only its client file reads. After a change of a CA version, run both `bench.yml` (with `only=lego`) and `ca-selftest.yml` on a branch.

## Trying a change

`gh workflow run bench.yml -f only=<ids> -f cas=boulder,cactus` runs only those components (plus lego and
openssl-mtcbranch, which every run needs). Only full runs (empty `only`) commit data.
