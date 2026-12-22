#!/usr/bin/env bash
# A throwaway KVM virtual machine on a GitHub runner. The clock of that machine moves by months; the runner itself
# keeps the real time, so the GitHub job (its tokens, its TLS connections) is not disturbed.
# usage: vm.sh boot | push <local dir> <guest dir> | run <command> | fetch <guest dir> <local dir>
set -euo pipefail
V="${VMDIR:-${RUNNER_TEMP:-/tmp}/vm}"; mkdir -p "$V"
IMG="ubuntu-26.04-server-cloudimg-amd64.img"; URL="https://cloud-images.ubuntu.com/releases/26.04/release"
key="$V/id"
opts=(-i "$key" -o StrictHostKeyChecking=no -o UserKnownHostsFile=/dev/null -o LogLevel=ERROR
      -o ServerAliveInterval=30 -o ServerAliveCountMax=20)
guest=root@127.0.0.1
case "${1:-}" in
  boot)
    sudo apt-get update -q >/dev/null
    sudo apt-get install -y -q --no-install-recommends qemu-system-x86 qemu-utils genisoimage >/dev/null
    cd "$V"
    curl -sSfLO "$URL/$IMG"
    curl -sSfL "$URL/SHA256SUMS" | grep "[ *]$IMG\$" | sha256sum -c -
    qemu-img create -q -f qcow2 -b "$IMG" -F qcow2 disk.qcow2 45G
    [ -f "$key" ] || ssh-keygen -q -t ed25519 -N '' -f "$key"
    printf 'instance-id: renew64\nlocal-hostname: renew64\n' >meta-data
    printf '#cloud-config\ndisable_root: false\nssh_authorized_keys:\n  - %s\n' "$(cat "$key.pub")" >user-data
    genisoimage -quiet -output seed.iso -volid cidata -joliet -rock user-data meta-data
    sudo qemu-system-x86_64 -enable-kvm -cpu host -smp "$(nproc)" -m 11G -display none -daemonize \
      -serial "file:$V/serial.log" -drive file=disk.qcow2,if=virtio,cache=unsafe \
      -drive file=seed.iso,if=virtio,format=raw,readonly=on \
      -netdev user,id=n0,hostfwd=tcp:127.0.0.1:2222-:22 -device virtio-net-pci,netdev=n0
    for _ in $(seq 1 60); do ssh "${opts[@]}" -p 2222 "$guest" true 2>/dev/null && break; sleep 3; done
    ssh "${opts[@]}" -p 2222 "$guest" 'cloud-init status --wait; uname -a; date -u; df -h /'
    ;;
  push) tar -C "$2" --exclude=.git -cf - . | ssh "${opts[@]}" -p 2222 "$guest" "mkdir -p '$3' && tar -C '$3' -xf -" ;;
  run) shift; ssh "${opts[@]}" -p 2222 "$guest" "$@" ;;
  fetch) mkdir -p "$3"; ssh "${opts[@]}" -p 2222 "$guest" "tar -C '$2' -cf - ." | tar -C "$3" -xf - ;;
  *) echo "usage: vm.sh boot|push|run|fetch" >&2; exit 2 ;;
esac
