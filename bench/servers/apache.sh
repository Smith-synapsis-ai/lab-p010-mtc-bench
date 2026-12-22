#!/usr/bin/env bash
# Apache httpd with mod_ssl from the Ubuntu archive, built against the distro OpenSSL.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"

dir() { echo "$WORK/apache-$1-$2"; }

case "${1:-}" in
  meta) echo '{"name":"Apache httpd (mod_ssl)","homepage":"https://httpd.apache.org/","kind":"server"}' ;;
  install)
    if ! command -v apache2 >/dev/null; then
      sudo ln -sf /dev/null /etc/systemd/system/apache2.service   # port 80 belongs to the ACME clients: never autostart
      sudo apt-get install -y -q apache2 >/dev/null || exit 1
    fi
    apache2 -v
    echo "$(apache2 -v | sed -n 's|.*Apache/\([0-9.]*\).*|\1|p') with $(openssl version | cut -d' ' -f1-2)"
    ;;
  variants) echo "default seclevel0" ;;
  start)
    variant="$2" port="$3" crt="$4" key="$5" name="$6"
    d="$(dir "$variant" "$port")"; mkdir -p "$d/htdocs"; echo ok >"$d/htdocs/index.html"; extra=""
    [ "$variant" = seclevel0 ] && extra="SSLCipherSuite DEFAULT:@SECLEVEL=0"
    M=/usr/lib/apache2/modules
    cat >"$d/httpd.conf" <<C
ServerRoot $d
DefaultRuntimeDir $d
PidFile $d/httpd.pid
ErrorLog $d/error.log
ServerName $name
User www-data
Group www-data
LoadModule mpm_event_module $M/mod_mpm_event.so
LoadModule authz_core_module $M/mod_authz_core.so
LoadModule ssl_module $M/mod_ssl.so
DocumentRoot $d/htdocs
<Directory $d/htdocs>
  Require all granted
</Directory>
Listen $port https
<VirtualHost *:$port>
  ServerName $name
  SSLEngine on
  SSLCertificateFile $crt
  SSLCertificateKeyFile $key
  $extra
</VirtualHost>
C
    echo "# variant $variant: ${extra:-distro defaults}"
    sudo apache2 -f "$d/httpd.conf" -k start || { sudo cat "$d/error.log" 2>/dev/null; exit 1; }
    wait_port "$port" || { echo "Apache is not listening on $port"; sudo cat "$d/error.log" 2>/dev/null; exit 1; }
    ;;
  stop) sudo apache2 -f "$(dir "$2" "$3")/httpd.conf" -k stop 2>/dev/null || true ;;
  *) usage_error "${1:-}" ;;
esac
