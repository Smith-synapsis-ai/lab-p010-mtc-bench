#!/usr/bin/env bash
# cert-manager on a one-node k3s cluster inside this runner; both pinned (release files checked by SHA-256).
#   issue          a Certificate with cert-manager's default key (RSA 2048)
#   issue-mldsa44  a Certificate with algorithm MLDSA (alpha feature gate; its docs say ACME is untested)
#   renew          the same Certificate again, triggered the way "cmctl renew" does it (status condition Issuing=True)
#   issue-own-csr  a CertificateRequest carrying an ML-DSA-44 CSR made with OpenSSL, for a second name
#                  (Boulder's test config allows 2 certificates per registered domain)
# The controller runs on the host network so that it reaches the bench CA on localhost, like every other client.
# HTTP-01 uses cert-manager's own solver pod; socat passes port 80 to it, in place of an ingress controller.
set -uo pipefail
. "$(dirname "$0")/../lib.sh"
. "$BENCH/client-helpers.sh"
CM_VERSION="${CM_VERSION:-1.22.0}"
CM_SHA256="${CM_SHA256:-31988d40b809e2a07393c3fbcb954601bc262fb50e2c6bfb394f8acf57a348fd}"
K3S_VERSION="${K3S_VERSION:-v1.35.12+k3s1}"
K3S_SHA256="${K3S_SHA256:-441bc6a6df0a6a6dae20a7519ac574b4c460676c5e910bdfe4e4218c74e33d24}"
M="$WORK/cert-manager"
k() { sudo "$M/k3s" kubectl "$@"; }

issuer() {
  mkdir -p "$M"
  cat >"$M/issuer.yaml" <<Y
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata: {name: bench}
spec:
  acme:
    server: $DIR_URL
    email: bench@$SUFFIX
    caBundle: $(base64 -w0 "$FRONT_CA")
    ${PROFILE:+profile: $PROFILE}
    privateKeySecretRef: {name: bench-account}
    solvers:
      - http01: {ingress: {ingressClassName: none, serviceType: ClusterIP}}
Y
  k apply -f "$M/issuer.yaml" && k wait --for=condition=Ready clusterissuer/bench --timeout=60s
}

# solver_port80: once cert-manager has started its solver pod, pass port 80 to it.
solver_port80() {
  local ip
  for _ in $(seq 1 60); do
    ip="$(k get svc -l acme.cert-manager.io/http01-solver=true -o jsonpath='{.items[0].spec.clusterIP}' 2>/dev/null)"
    if [ -n "$ip" ]; then
      sudo setsid -f socat TCP-LISTEN:80,fork,reuseaddr "TCP:$ip:8089" >/dev/null 2>&1 </dev/null
      return 0
    fi
    sleep 1
  done
}

# wait_for <CertificateRequest jq filter>: 0 when a request is Ready, 1 when one failed; print cert-manager's own messages.
wait_for() {
  local s rc=1
  solver_port80 & local bg=$!
  for _ in $(seq 1 100); do
    s="$(k get certificaterequest -o json | jq -r "[.items[] | select($1) | .status.conditions[]? | select(.type==\"Ready\") | if .status==\"True\" then \"ok\" elif .reason==\"Failed\" then \"failed\" else empty end] | first // empty")"
    if [ "$s" = ok ]; then rc=0; break; fi
    if [ "$s" = failed ]; then break; fi
    sleep 1
  done
  kill "$bg" 2>/dev/null
  [ "$rc" -eq 0 ] || k get certificaterequest,order,challenge -o json | jq -r '.items[] | "\(.kind) \(.metadata.name): \(.status.state // "")\(.status.reason // "") \([.status.conditions[]? | "\(.type)=\(.status) \(.message)"] | join("; "))"'
  return "$rc"
}

# certificate <name> <privateKey YAML>
certificate() {
  cat >"$M/$1.yaml" <<Y
apiVersion: cert-manager.io/v1
kind: Certificate
metadata: {name: $1}
spec:
  secretName: $1
  dnsNames: [$DOMAIN]
  privateKey: $2
  issuerRef: {kind: ClusterIssuer, name: bench}
Y
  cat "$M/$1.yaml"
  k apply -f "$M/$1.yaml" || return 1
  wait_for ".metadata.annotations[\"cert-manager.io/certificate-name\"]==\"$1\"" || return 1
  k wait --for=condition=Ready "certificate/$1" --timeout=30s || { k get certificate "$1" -o json | jq -r '.status.conditions[]?.message'; return 1; }
  save_secret "$1"
}
save_secret() {   # save_secret <name> [new]
  k get secret "$1" -o json | jq -r '.data["tls.crt"]' | base64 -d >"$M/$1.crt"
  (umask 077; k get secret "$1" -o json | jq -r '.data["tls.key"]' | base64 -d >"$M/$1.key")
  keep_mtc "$M/$1.crt" "$M/$1.key" cert-manager ${2:+"$2"}
}

case "${1:-}" in
  meta) echo '{"name":"cert-manager","homepage":"https://cert-manager.io/","kind":"client"}' ;;
  install)
    set -e; block_public_cas; mkdir -p "$M"; cd "$M"
    # cert-manager checks the challenge itself first: the name must resolve on this runner too
    echo "127.0.0.1 cert-manager-$SUFFIX cert-manager-own-$SUFFIX" | sudo tee -a /etc/hosts >/dev/null
    curl -sSfL -o k3s "https://github.com/k3s-io/k3s/releases/download/${K3S_VERSION/+/%2B}/k3s"
    curl -sSfLO "https://github.com/cert-manager/cert-manager/releases/download/v$CM_VERSION/cert-manager.yaml"
    echo "$K3S_SHA256  k3s" | sha256sum -c -; echo "$CM_SHA256  cert-manager.yaml" | sha256sum -c -
    chmod +x k3s
    sudo setsid -f ./k3s server --data-dir "$M/data" --disable traefik,servicelb,metrics-server,local-storage \
      --disable-network-policy >"$M/k3s.log" 2>&1 </dev/null
    timeout 120 bash -c "until sudo '$M/k3s' kubectl get nodes 2>/dev/null | grep -q ' Ready'; do sleep 2; done" || { tail -n 20 "$M/k3s.log"; exit 1; }
    k apply -f cert-manager.yaml >/dev/null
    gate='[{"op":"add","path":"/spec/template/spec/containers/0/args/-","value":"--feature-gates=MLDSAPrivateKeys=true"}]'
    k -n cert-manager patch deployment cert-manager-webhook --type=json -p "$gate"
    k -n cert-manager patch deployment cert-manager --type=json -p "$gate"
    k -n cert-manager patch deployment cert-manager -p '{"spec":{"strategy":{"type":"Recreate","rollingUpdate":null},"template":{"spec":{"hostNetwork":true,"dnsPolicy":"ClusterFirstWithHostNet"}}}}'
    for d in cert-manager-webhook cert-manager-cainjector cert-manager; do
      k -n cert-manager rollout status "deployment/$d" --timeout=180s || { k -n cert-manager get pods; exit 1; }
    done
    "$M/k3s" --version | head -n 1
    echo "$CM_VERSION"
    ;;
  steps) echo "issue issue-own-csr issue-mldsa44 renew" ;;
  issue)
    issuer || exit 1
    certificate bench-default '{}' ;;
  issue-mldsa44)
    issuer || exit 1
    certificate bench-mldsa44 '{algorithm: MLDSA, size: 44}' ;;
  renew)
    need_cert cert-manager
    k get certificate bench-mldsa44 >/dev/null || exit 77
    k get certificate bench-mldsa44 -o json | jq '.status.conditions = [.status.conditions[] | select(.type != "Issuing")]
      + [{type: "Issuing", status: "True", reason: "ManuallyTriggered", message: "Certificate re-issuance manually triggered", lastTransitionTime: (now | todate)}]' \
      >"$M/renew.json"
    k replace --subresource=status -f "$M/renew.json" || exit 1
    wait_for '.metadata.name=="bench-mldsa44-2"' || exit 1
    k wait --for=jsonpath='{.status.revision}'=2 certificate/bench-mldsa44 --timeout=30s || exit 1
    save_secret bench-mldsa44 new ;;
  issue-own-csr)
    issuer || exit 1
    DOMAIN="cert-manager-own-$SUFFIX"
    own_csr cert-manager || exit 1
    cat >"$M/own.yaml" <<Y
apiVersion: cert-manager.io/v1
kind: CertificateRequest
metadata: {name: bench-own}
spec:
  request: $(base64 -w0 "$WORK/cert-manager-own.csr")
  usages: [digital signature]
  issuerRef: {kind: ClusterIssuer, name: bench}
Y
    k apply -f "$M/own.yaml" || exit 1
    wait_for '.metadata.name=="bench-own"' || exit 1
    k get certificaterequest bench-own -o json | jq -r .status.certificate | base64 -d >"$M/own.crt"
    keep_mtc "$M/own.crt" "$WORK/cert-manager-own.key" cert-manager ;;
  *) usage_error "${1:-}" ;;
esac
