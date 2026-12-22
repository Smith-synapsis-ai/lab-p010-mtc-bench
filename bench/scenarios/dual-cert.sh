#!/usr/bin/env bash
# One name, two certificates: the MTC and an ECDSA P-256 certificate from a throwaway CA made in this runner.
# Which certificate does each TLS client get, and does it accept it?
# The clients that know nothing about MTCs trust only the ECDSA CA (as a normal trust store would); the OpenSSL MTC
# branch trusts both. Exit 0 = the client connected and verified. The log says which certificate was served, and the
# record has it too (served=MTC|ECDSA).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
D="$WORK/dual-cert"
O="$OPENSSL_MTC/bin/openssl"
SECLEVEL0="DEFAULT:@SECLEVEL=0"
CLIENTS="openssl-mtcbranch openssl-distro openssl-no-mldsa openssl-tls12 curl go"

make_ecdsa() {
  mkdir -p "$D"
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -keyout "$D/ca.key" -out "$D/ca.pem" -days 2 \
    -subj "/CN=bench ECDSA CA" -addext "keyUsage=critical,keyCertSign,cRLSign" 2>/dev/null &&
  openssl req -x509 -CA "$D/ca.pem" -CAkey "$D/ca.key" -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes \
    -keyout "$D/ec.key" -out "$D/ec.crt" -days 2 -subj "/CN=$REF_NAME" -addext "subjectAltName=DNS:$REF_NAME" \
    -addext "basicConstraints=critical,CA:FALSE" -addext "keyUsage=critical,digitalSignature" 2>/dev/null
}

# start <set-up> <port>: both certificates in one server. All servers on the distro OpenSSL need security level 0 to load
# the MTC. The -ecdsa-first set-ups make the server prefer its own order, with ECDSA before ML-DSA.
SIGALGS="ECDSA+SHA256:mldsa44:RSA-PSS+SHA256"
start() {
  local setup="$1" port="$2" c="$D/$1" M=/usr/lib/apache2/modules extra=""
  case "$setup" in
    nginx|nginx-ecdsa-first)
      [ "$setup" = nginx-ecdsa-first ] &&
        extra="ssl_prefer_server_ciphers on; ssl_conf_command SignatureAlgorithms $SIGALGS;"
      cat >"$c.conf" <<C
pid $c.pid;
error_log $c.err;
events {}
http { access_log off; server { listen $port ssl; server_name $REF_NAME; ssl_ciphers $SECLEVEL0; $extra
  ssl_certificate $REF_CRT; ssl_certificate_key $REF_KEY;
  ssl_certificate $D/ec.crt; ssl_certificate_key $D/ec.key;
  location / { return 200 "ok\n"; } } }
C
      cat "$c.conf"
      sudo nginx -c "$c.conf" || { sudo cat "$c.err"; return 1; } ;;
    apache|apache-ecdsa-first)
      [ "$setup" = apache-ecdsa-first ] && extra="SSLHonorCipherOrder on
  SSLOpenSSLConfCmd SignatureAlgorithms $SIGALGS"
      mkdir -p "$c/htdocs"; echo ok >"$c/htdocs/index.html"
      cat >"$c.conf" <<C
ServerRoot $c
DefaultRuntimeDir $c
PidFile $c/httpd.pid
ErrorLog $c.err
ServerName $REF_NAME
User www-data
Group www-data
LoadModule mpm_event_module $M/mod_mpm_event.so
LoadModule authz_core_module $M/mod_authz_core.so
LoadModule ssl_module $M/mod_ssl.so
DocumentRoot $c/htdocs
Listen $port https
<VirtualHost *:$port>
  ServerName $REF_NAME
  SSLEngine on
  SSLCipherSuite $SECLEVEL0
  $extra
  SSLCertificateFile $REF_CRT
  SSLCertificateKeyFile $REF_KEY
  SSLCertificateFile $D/ec.crt
  SSLCertificateKeyFile $D/ec.key
</VirtualHost>
C
      cat "$c.conf"
      sudo apache2 -f "$c.conf" -k start || { sudo cat "$c.err"; return 1; } ;;
    haproxy|haproxy-ecdsa-listed-first)
      ( umask 077; cat "$REF_CRT" "$REF_KEY" >"$D/mtc.pem"; cat "$D/ec.crt" "$D/ec.key" >"$D/ec.pem" )
      local order="crt $D/mtc.pem crt $D/ec.pem"
      [ "$setup" = haproxy-ecdsa-listed-first ] && order="crt $D/ec.pem crt $D/mtc.pem"
      cat >"$c.cfg" <<C
global
  ssl-security-level 0
defaults
  mode http
  timeout connect 5s
  timeout client 20s
  timeout server 20s
frontend dual
  bind :$port ssl $order
  http-request return status 200 content-type text/plain string "ok"
C
      cat "$c.cfg"
      haproxy -D -p "$c.pid" -f "$c.cfg" || return 1 ;;
    openssl-mtcbranch)
      # s_server of the OpenSSL MTC branch: the only server here that knows what an MTC is.
      setsid -f "$O" s_server -accept "$port" -cert "$REF_CRT" -key "$REF_KEY" -dcert "$D/ec.crt" -dkey "$D/ec.key" -www \
        >"$c.err" 2>&1 </dev/null
      sleep 1 ;;
    caddy|caddy-ecdsa-listed-first)
      local first="tls $REF_CRT $REF_KEY" second="tls $D/ec.crt $D/ec.key"
      [ "$setup" = caddy-ecdsa-listed-first ] && { extra="$first"; first="$second"; second="$extra"; }
      cat >"$c.caddyfile" <<C
{
  admin off
  auto_https off
}
https://$REF_NAME:$port {
  $first
  $second
  respond "ok"
}
C
      cat "$c.caddyfile"
      HOME="$D" setsid -f "$WORK/caddy-server/caddy" run --config "$c.caddyfile" --adapter caddyfile >"$c.err" 2>&1 </dev/null
      sleep 1 ;;
  esac
  wait_port "$port" || { echo "$setup is not listening on $port"; sudo cat "$c.err" 2>/dev/null; return 1; }
}

# check <client> <port>: connect, say which certificate came back, exit 0 only if the client verified it.
check() {
  local client="$1" port="$2" out rc=0 bin=openssl trust=(-CAfile "$D/ca.pem") more=()
  case "$client" in
    openssl-*)
      case "$client" in
        openssl-mtcbranch) bin="$O"; trust=(-mtc_cas "$CA_PEM" -CAfile "$D/ca.pem") ;;
        openssl-no-mldsa) more=(-sigalgs "ECDSA+SHA256:RSA-PSS+SHA256:RSA+SHA256") ;;   # what OpenSSL 3.0 to 3.4 can offer
        openssl-tls12) more=(-tls1_2) ;;
      esac
      echo "# $bin s_client ${trust[*]} ${more[*]}"
      out="$("$bin" s_client -connect "localhost:$port" -servername "$REF_NAME" -verify_hostname "$REF_NAME" \
        "${trust[@]}" "${more[@]}" -verify_return_error </dev/null 2>&1)" || rc=$? ;;
    curl)
      out="$(curl -sS -v --max-time 20 --cacert "$D/ca.pem" --connect-to "$REF_NAME:443:localhost:$port" "https://$REF_NAME/" 2>&1)" || rc=$?
      # Ask again without verification only to read which certificate curl is given.
      out+=$'\n# curl -k, only to see the certificate served:\n'
      out+="$(curl -sS -k --max-time 20 --connect-to "$REF_NAME:443:localhost:$port" -w '%{certs}' -o /dev/null "https://$REF_NAME/" 2>&1)" ;;
    go) out="$("$WORK/bin/goclient" "localhost:$port" "$REF_NAME" "$D/ca.pem" 2>&1)" || rc=$? ;;
  esac
  printf '%s\n' "$out"
  echo "served: $(served_in "$out")"
  return "$rc"
}

# The two certificates have different issuers and keys; each tool prints at least one PEM block or the issuer.
served_in() {
  local pem="$D/served.pem"
  printf '%s\n' "$1" | awk '/-----BEGIN CERTIFICATE-----/{p=1} p{print} /-----END CERTIFICATE-----/{exit}' >"$pem"
  if [ -s "$pem" ]; then
    local got; got="$(fp "$pem")"
    [ "$got" = "$(fp "$REF_CRT")" ] && { echo MTC; return; }
    [ "$got" = "$(fp "$D/ec.crt")" ] && { echo ECDSA; return; }
  fi
  # s_client prints no PEM when it stops at the verification error, but it does print the chain with the issuer.
  grep -qE '^ +i:.*(1\.3\.6\.1\.5\.5\.7\.25\.3|trustAnchorID)' <<<"$1" && { echo MTC; return; }
  grep -q '^ *i:CN=bench ECDSA CA' <<<"$1" && { echo ECDSA; return; }
  # goclient prints no PEM. A verified connection can only be the ECDSA one (its pool holds only that CA).
  grep -q '^verified: yes' <<<"$1" && { echo ECDSA; return; }
  grep -q 'issuer=.*bench ECDSA CA' <<<"$1" && { echo ECDSA; return; }
  grep -q '^handshake without verification: ok' <<<"$1" && { echo MTC; return; }
  echo unknown
}
fp() { openssl x509 -in "$1" -noout -fingerprint -sha256 2>/dev/null; }

case "${1:-}" in
  meta) echo '{"name":"MTC and ECDSA certificate on the same name","homepage":"https://github.com/Smith-synapsis-ai/lab-p010-mtc-bench","kind":"scenario"}' ;;
  install)
    set -e
    for s in nginx apache haproxy caddy; do "$BENCH/servers/$s.sh" install >"$WORK/dual-install-$s.log" 2>&1 || { cat "$WORK/dual-install-$s.log"; exit 1; }; done
    [ -x "$WORK/bin/goclient" ] || "$BENCH/verifiers/go.sh" install
    echo "$(openssl version | cut -d" " -f1-2) on the servers"
    ;;
  run)
    make_ecdsa || { echo "could not make the ECDSA certificate"; exit 1; }
    port=9700
    for setup in nginx nginx-ecdsa-first apache apache-ecdsa-first haproxy haproxy-ecdsa-listed-first \
        caddy caddy-ecdsa-listed-first openssl-mtcbranch; do
      port=$((port + 1))
      probe "scenario--dual-cert--$setup--start" kind=scenario id=dual-cert step="$setup: start" server="$setup" \
        -- "$0" _start "$setup" "$port" || continue
      for client in $CLIENTS; do
        served="$(check "$client" "$port" 2>/dev/null | sed -n 's/^served: //p' | tail -n 1)"
        probe "scenario--dual-cert--$setup--$client" kind=scenario id=dual-cert step="$setup: $client" server="$setup" \
          client="$client" served="$served" -- "$0" _check "$client" "$port"
      done
    done
    ;;
  _start) start "$2" "$3" ;;
  _check) check "$2" "$3" ;;
  *) usage_error "${1:-}" ;;
esac
