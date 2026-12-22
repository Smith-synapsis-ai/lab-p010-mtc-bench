#!/usr/bin/env bash
# Landmark-relative certificates (cactus only; Boulder does not make them yet).
# lego gets a standalone MTC; cactus-cli turns it into its landmark-relative form (same certificate, no signatures:
# an inclusion proof up to a subtree that the verifier must already know); OpenSSL's MTC branch serves it, and
# verifiers check it with and without the landmark data.
# The request is a CSR whose subjectAltName is marked critical, as in Boulder's certificates: cactus e07fde7 leaves it
# non-critical for lego's own CSR (empty subject), and BoringSSL's libpki refuses that before it looks at the MTC part.
# Steps ending in "-without-landmarks" or "-wrong-hash" must fail (recorded with expect=fail).
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
O="$OPENSSL_MTC/bin/openssl"
L="$WORK/landmark"
LOG_NUMBER="${CACTUS_LOG_URL:-}"; LOG_NUMBER="${LOG_NUMBER##*/}"   # empty on Boulder
self="$0"
NAME="landmark-$SUFFIX"
CRT="$L/cert.pem" KEY="$L/cert.key"

p() {
  local step="$1" extra=(); shift
  case "$step" in *-without-landmarks | *-wrong-hash) extra=(expect=fail) ;; esac
  probe "scenario--landmark-relative--$step" kind=scenario id=landmark-relative step="$step" "${extra[@]}" -- "$@"
}

sclient() { # <port> <extra s_client options...>
  local port="$1"; shift
  "$O" s_client -connect "localhost:$port" -servername "$NAME" -verify_hostname "$NAME" -verify_return_error "$@" </dev/null
}

case "${1:-}" in
  meta) echo '{"name":"Landmark-relative certificate","homepage":"https://datatracker.ietf.org/doc/draft-ietf-plants-merkle-tree-certs/","kind":"scenario"}' ;;
  install)
    [ "$CA" = cactus ] || { echo "not applicable: Boulder does not make landmark-relative certificates yet; this set-up runs on cactus only"; exit 77; }
    echo "${CA_VERSION:-$CA}, OpenSSL MTC branch ${OPENSSL_MTC_REF:0:7}" ;;

  _issue) # four certificates in a row, so that the landmark subtree holds more than one entry; the second one is used
    for n in filler1 "" filler2 filler3; do
      d="${n:+$n-}$NAME"
      make_mldsa_key "$L/$d.key" && chmod 600 "$L/$d.key"
      openssl req -new -key "$L/$d.key" -subj / -addext "subjectAltName=critical,DNS:$d" -out "$L/$d.csr" || exit 1
      sudo "$WORK/bin/lego" run --server "$DIR_URL" --accept-tos --email "bench@$SUFFIX" --path "$WORK/lego" \
        --http --csr "$L/$d.csr" || exit 1
    done
    sudo cat "$WORK/lego/certificates/$NAME.crt" >"$CRT" && cp "$L/$NAME.key" "$KEY"
    ;;

  _obtain) # a landmark has to be allocated after the certificate's log entry (every 10 s in this set-up)
    for i in $(seq 1 20); do
      if "$CACTUS_CLI" cert landmark-relative "$CRT" "$CACTUS_LOG_URL" >"$L/lr.pem" 2>"$L/lr.err"; then
        cat "$L/lr.err"
        echo "standalone certificate: $(openssl x509 -in "$CRT" -outform DER | wc -c) bytes"
        echo "landmark-relative certificate: $(openssl x509 -in "$L/lr.pem" -outform DER | wc -c) bytes"
        "$CACTUS_CLI" cert text "$L/lr.pem"
        cp "$L/lr.pem" "$RESULTS/landmark-relative.pem"
        exit 0
      fi
      sleep 3
    done
    cat "$L/lr.err"; exit 1 ;;

  _landmarks) # the CA's landmark list, and the subtree hashes worked out from the log's own tiles
    curl -sSf "$CACTUS_LOG_URL/landmarks" -o "$L/landmarks" || exit 1
    echo "landmark list:"; cat "$L/landmarks"
    python3 -I - "$CACTUS_LOG_URL" "$CA_PEM" "$L" "$LOG_NUMBER" <<'PY'
import base64, hashlib, re, sys, time, urllib.request
url, ca_pem, out, log = sys.argv[1:5]
get = lambda p: urllib.request.urlopen(f"{url}/{p}", timeout=20).read()

def node(l, r): return hashlib.sha256(b"\x01" + l + r).digest()
def mth(h):  # RFC 9162 tree hash of a list of leaf hashes
    if len(h) == 1: return h[0]
    k = 1
    while k * 2 < len(h): k *= 2
    return node(mth(h[:k]), mth(h[k:]))

for attempt in range(5):  # the partial tile of a checkpoint disappears when the log grows
    try:
        lines = get("checkpoint").decode().split("\n")
        size, root = int(lines[1]), base64.b64decode(lines[2])
        assert size < 256 * 1000, "log too large for this simple reader"
        data = b""
        for t in range((size + 255) // 256):
            width = min(256, size - 256 * t)
            data += get(f"tile/0/{t:03d}" + (f".p/{width}" if width < 256 else ""))
        break
    except OSError as e:
        print("retry:", e); time.sleep(2)
else:
    sys.exit("could not read the log")
leaves = [data[i:i + 32] for i in range(0, len(data), 32)]
assert len(leaves) == size and mth(leaves) == root, "the tiles do not hash to the checkpoint root"
print(f"checkpoint: size {size}, root matches the tiles")

# The CA id: the RELATIVE-OID in the CA certificate's subject (id-rdna-trustAnchorID, 1.3.6.1.5.5.7.25.3)
der = base64.b64decode(re.search(r"-----BEGIN CERTIFICATE-----(.*?)-----END", open(ca_pem).read(), re.S).group(1))
i = der.index(bytes.fromhex("06082b06010505071903")) + 10
assert der[i] == 0x0D
arcs, v = [], 0
for b in der[i + 2:i + 2 + der[i + 1]]:
    v = v << 7 | b & 127
    if b < 128: arcs.append(str(v)); v = 0
ca_id = ".".join(arcs)

# Landmark list: "<newest number>\n" then "<tree size> <expiry>" newest first. Each landmark covers
# [previous size, size) with at most two subtrees.
rows = open(f"{out}/landmarks").read().split("\n")
newest, sizes = int(rows[0]), [int(r.split()[0]) for r in rows[1:] if r]
def subtrees(s, e):  # the draft's "finding subtrees": one or two subtrees that cover [s, e)
    if e - s == 1: return [(s, e)]
    last = e - 1
    split = (s ^ last).bit_length() - 1
    mask = (1 << split) - 1
    mid = last & ~mask
    left_split = (~s & mask).bit_length()
    return [(s & ~((1 << left_split) - 1), mid), (mid, e)]
good, bad = [], []
for new, old in zip(sizes, sizes[1:]):
    if new == old: continue
    for s, e in subtrees(old, new):
        h = mth(leaves[s:e])
        good.append(f"{ca_id} {log} {s} {e} {base64.b64encode(h).decode()}")
        bad.append(f"{ca_id} {log} {s} {e} {base64.b64encode(hashlib.sha256(h).digest()).decode()}")
open(f"{out}/subtrees", "w").write("\n".join(good) + "\n")
open(f"{out}/subtrees-wrong", "w").write("\n".join(bad) + "\n")
open(f"{out}/ca-id", "w").write(ca_id)
print("subtree hashes (CA id, log, start, end, hash):"); print("\n".join(good))
PY
    ;;

  _serve) # <port> <crt> [more s_server options]
    port="$2" crt="$3"; shift 3
    setsid -f "$O" s_server -accept "$port" -cert "$crt" -key "$KEY" "$@" -www >"$WORK/s_server-landmark-$port.log" 2>&1 </dev/null
    wait_port "$port" || { cat "$WORK/s_server-landmark-$port.log"; exit 1; }
    ;;

  _openssl) port="$2"; shift 2; sclient "$port" "$@" ;;

  _negotiated) # <port> <landmark-relative|standalone> <s_client options>: which form did this client get?
    port="$2" want="$3"; shift 3
    sclient "$port" "$@" >"$L/neg.log" 2>&1; rc=$?
    cat "$L/neg.log"; [ "$rc" = 0 ] || exit "$rc"
    got="$(openssl x509 -in "$L/neg.log" -noout -fingerprint -sha256)"
    if [ "$got" = "$(openssl x509 -in "$L/lr.pem" -noout -fingerprint -sha256)" ]; then form=landmark-relative; else form=standalone; fi
    echo "the server sent the $form certificate"
    [ "$form" = "$want" ]
    ;;

  run)
    mkdir -p "$L"
    p issue "$self" _issue || exit 0
    p obtain "$self" _obtain || exit 0
    p landmark-data "$self" _landmarks || exit 0
    id="$(cat "$L/ca-id")"
    lm=(-mtc_cas "$CA_PEM" -mtc_landmarks "$id:$LOG_NUMBER:$L/landmarks")

    p serve "$self" _serve 9701 "$L/lr.pem" || exit 0
    p openssl-mtcbranch "$self" _openssl 9701 "${lm[@]}" -mtc_subtrees "$L/subtrees"
    p openssl-mtcbranch-without-landmarks "$self" _openssl 9701 -mtc_cas "$CA_PEM"
    p openssl-mtcbranch-wrong-hash "$self" _openssl 9701 "${lm[@]}" -mtc_subtrees "$L/subtrees-wrong"
    p openssl-stock "$BENCH/verifiers/openssl-distro.sh" verify 9701 "$NAME" "$CA_PEM"
    p curl-stock "$BENCH/verifiers/curl.sh" verify 9701 "$NAME" "$CA_PEM"
    if [ -x "$WORK/bin/mtcclient" ]; then
      p boringssl-libpki "$WORK/bin/mtcclient" --subtrees "$L/subtrees" localhost 9701 "$NAME" "$CA_PEM"
      p boringssl-libpki-without-landmarks "$WORK/bin/mtcclient" --pki localhost 9701 "$NAME" "$CA_PEM"
      p boringssl-libpki-wrong-hash "$WORK/bin/mtcclient" --subtrees "$L/subtrees-wrong" localhost 9701 "$NAME" "$CA_PEM"
      p boringssl-libssl-without-landmarks "$WORK/bin/mtcclient" localhost 9701 "$NAME" "$CA_PEM"
    fi

    # One server, both forms: clients that ask for the landmark group (trust_anchors extension) get the small one.
    num="$(sed -n 's/^landmark-relative: landmark \([0-9]*\),.*/\1/p' "$L/lr.err")"
    p decorate "$O" generate_tai_chain -chain "$L/lr.pem" -oid "$id.1.$LOG_NUMBER.$num" \
      -group "$id.2.$LOG_NUMBER.{$num-}" -out "$L/lr-tai.pem"
    if p serve-both "$self" _serve 9702 "$CRT" -tai_chains "$L/lr-tai.pem" -tai_keys "$KEY"; then
      p both-client-with-landmarks "$self" _negotiated 9702 landmark-relative "${lm[@]}" -mtc_subtrees "$L/subtrees"
      p both-client-no-landmarks-gets-standalone "$self" _negotiated 9702 standalone -mtc_cas "$CA_PEM"
    fi
    pkill -f "s_server -accept 970[12] " 2>/dev/null || true
    ;;
  *) usage_error "${1:-}" ;;
esac
