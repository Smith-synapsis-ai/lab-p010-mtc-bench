# Extra helpers for the client files (source it after lib.sh).
FRONT_CA=/usr/local/share/ca-certificates/bench-front.crt   # the bench's HTTPS front, written by ca/tls-front.sh
WEBROOT="$WORK/webroot"; CHALLENGES="$WEBROOT/.well-known/acme-challenge"

# Some clients default to Let's Encrypt when a setting is missing. Make those names unreachable in this runner,
# so a mistake here can never send a request to a public CA.
block_public_cas() {
  grep -q 'acme-v02.api.letsencrypt.org' /etc/hosts && return 0
  printf '127.0.0.1 %s\n' acme-v02.api.letsencrypt.org acme-staging-v02.api.letsencrypt.org acme.zerossl.com \
    | sudo tee -a /etc/hosts >/dev/null
}

# with_webroot <command ...>: run a client that writes HTTP-01 files to $CHALLENGES while a plain web server serves them on port 80.
with_webroot() {
  local rc=0
  mkdir -p "$CHALLENGES"; chmod -R a+rwX "$WEBROOT"
  sudo setsid -f python3 -I -m http.server 80 --directory "$WEBROOT" >"$WORK/webroot.log" 2>&1 </dev/null
  wait_port 80 || { echo "bench: no web server on port 80"; return 1; }
  "$@" || rc=$?
  free_port80
  return "$rc"
}

# keep_mtc <crt> <key> <id> [new]: the last check of every step. The client said "done"; is the file an MTC?
# With "new", the certificate must also differ from the one kept before (a renewal that renewed nothing is a failure).
keep_mtc() {
  local alg
  alg="$(sudo cat "$1" | openssl x509 -noout -text 2>/dev/null | awk '/Signature Algorithm/{print $3; exit}')"
  if [ "$alg" != 1.3.6.1.5.5.7.6.67 ]; then
    echo "bench: the client got a certificate, but not a Merkle Tree Certificate (signature algorithm: ${alg:-unreadable})"
    return 1
  fi
  if [ "${4:-}" = new ] && [ -s "$CERTS/$3.crt" ] && sudo cmp -s "$1" "$CERTS/$3.crt"; then
    echo "bench: the certificate is the same as before; nothing was renewed"
    return 1
  fi
  echo "bench: got a Merkle Tree Certificate (signature algorithm $alg)"
  save_cert "$1" "$2" "$3"
}

# need_cert <id>: a renewal needs an earlier success; without one the step is "not applicable".
need_cert() { [ -s "$CERTS/$1.crt" ] || { echo "bench: not applicable, the first issue gave no certificate to renew"; exit 77; }; }

# own_csr <id>: an ML-DSA-44 key and a CSR for $DOMAIN made with OpenSSL, for the clients' "use my CSR" options.
own_csr() { make_mldsa_key "$WORK/$1-own.key" && make_csr "$DOMAIN" "$WORK/$1-own.key" "$WORK/$1-own.csr"; }
