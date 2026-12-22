#!/usr/bin/env bash
# Print what the certificate is, then serve it and verify it.
# usage: inspect-serve.sh <cert.pem> <key.pem> <mtc-ca.pem> <server-name>
set -uo pipefail
here="$(cd "$(dirname "$0")" && pwd)"; . "$here/lib.sh"
crt="$(realpath "$1")"; key="$(realpath "$2")"; ca="$(realpath "$3")"; name="$4"
new="${OPENSSL_MTC:?}/bin/openssl"
export LD_LIBRARY_PATH=   # each openssl finds its own libraries (rpath)

probe versions bash -c "openssl version; $new version; nginx -v; go version; lsb_release -ds"
probe x509-text-distro   openssl x509 -in "$crt" -noout -text
probe x509-text-mtcbranch "$new" x509 -in "$crt" -noout -text
probe ca-text openssl x509 -in "$ca" -noout -text

# --- servers ---
"$new" s_server -accept 9443 -cert "$crt" -key "$key" -www >"$RESULTS/server-openssl-mtcbranch.log" 2>&1 &
openssl s_server -accept 9444 -cert "$crt" -key "$key" -www >"$RESULTS/server-openssl-distro.log" 2>&1 &

nginx_conf() { # <file> <port> <extra>
  cat >"$1" <<C
pid $1.pid;
error_log $1.err;
events {}
http { access_log off; server { listen $2 ssl; server_name $name; ssl_certificate $crt; ssl_certificate_key $key; $3
  location / { return 200 "ok\n"; } } }
C
}
t="$(mktemp -d)"
nginx_conf "$t/default.conf" 9445 ""
nginx_conf "$t/seclevel0.conf" 9446 "ssl_ciphers DEFAULT:@SECLEVEL=0;"
probe nginx-start-default   sudo nginx -c "$t/default.conf"
probe nginx-start-seclevel0 sudo nginx -c "$t/seclevel0.conf"
sleep 2

# --- verifiers x servers ---
for s in openssl-mtcbranch:9443 openssl-distro:9444 nginx-default:9445 nginx-seclevel0:9446; do
  sn="${s%%:*}"; p="${s##*:}"
  if ! nc -z localhost "$p"; then echo "server $sn is not listening"; continue; fi
  probe "verify-openssl-mtcbranch--$sn" "$new" s_client -connect "localhost:$p" -servername "$name" \
    -verify_hostname "$name" -mtc_cas "$ca" -verify_return_error
  probe "verify-openssl-distro--$sn" openssl s_client -connect "localhost:$p" -servername "$name" \
    -verify_hostname "$name" -CAfile "$ca" -verify_return_error
  probe "verify-go--$sn" "${WORK:?}/bin/goclient" "localhost:$p" "$name" "$ca"
  probe "verify-curl--$sn" curl -sS -v --cacert "$ca" --connect-to "$name:443:localhost:$p" "https://$name/"
done

# --- negative controls: these two must FAIL, or a green result above means nothing ---
python3 -I - "$crt" "$t/tampered.pem" <<'PY'
import base64, re, sys
b = bytearray(base64.b64decode(re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END", open(sys.argv[1]).read(), re.S).group(1)))
b[-200] ^= 1  # inside the last cosignature's bytes
open(sys.argv[2], "w").write("-----BEGIN CERTIFICATE-----\n" + base64.encodebytes(bytes(b)).decode() + "-----END CERTIFICATE-----\n")
PY
"$new" s_server -accept 9447 -cert "$t/tampered.pem" -key "$key" -www >"$RESULTS/server-tampered.log" 2>&1 &
sleep 2
probe control-tampered-cert "$new" s_client -connect localhost:9447 -servername "$name" -mtc_cas "$ca" -verify_return_error
if [ -n "${OTHER_MTC_CA:-}" ]; then
  probe control-wrong-ca "$new" s_client -connect localhost:9443 -servername "$name" -mtc_cas "$OTHER_MTC_CA" -verify_return_error
fi
exit 0
