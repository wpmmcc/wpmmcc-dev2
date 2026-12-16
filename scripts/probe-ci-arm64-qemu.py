"""Boot a pinned ARM guest on hosted Windows, optionally exercising guest Docker."""

import hashlib
import os
from pathlib import Path
import secrets
import subprocess
import sys
import tarfile
import tempfile
import urllib.request


URL = "https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/aarch64/alpine-netboot-3.23.2-aarch64.tar.gz"
SHA256 = "a1427c715165877c05bff0c827e6dfcc91d33b581a3ecb52e3e0d20db3ff987c"
ROOT_URL = "https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/aarch64/alpine-minirootfs-3.23.2-aarch64.tar.gz"
ROOT_SHA = "0a6c278a906bb7dc1c14f3dae426b4494280cdc421697977459bd37f91287d09"


def entry(name: bytes, payload: bytes) -> bytes:
    # Linux accepts a second newc archive after the vendor's compressed initramfs.
    fields = (1, 0o100755, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name) + 1, 0)
    header = b"070701" + b"".join(b"%08x" % value for value in fields) + name + b"\0"
    return header + bytes(-len(header) % 4) + payload + bytes(-len(payload) % 4)


def main() -> None:
    if os.name != "nt" or os.environ.get("RUNNER_ARCH") != "ARM64" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Expected the Windows ARM64 GitHub runner")
    qemu = Path(sys.argv[1]) / "clangarm64/bin/qemu-system-aarch64.exe"
    docker = sys.argv[2:] == ["--docker"]
    if sys.argv[2:] and not docker:
        raise ValueError("Unexpected probe mode")
    with tempfile.TemporaryDirectory(dir=os.environ["RUNNER_TEMP"]) as tmp:
        work = Path(tmp)
        bundle = work / "netboot.tar.gz"
        with urllib.request.urlopen(URL, timeout=60) as response, bundle.open("wb") as output:
            while chunk := response.read(1024 * 1024):
                output.write(chunk)
                # Alpine 3.23.2 aarch64 netboot includes 402 MiB of kernel and module archives.
                if output.tell() > 416 * 1024 * 1024:
                    raise RuntimeError("Unexpected netboot archive size")
        with bundle.open("rb") as source:
            if hashlib.file_digest(source, "sha256").hexdigest() != SHA256:
                raise RuntimeError("Netboot archive checksum mismatch")
        with tarfile.open(bundle, "r:gz") as archive:
            parts = [("vmlinuz", "kernel"), ("initramfs", "initrd")]
            if docker:
                parts.append(("modloop", "modules"))
            for prefix, target in parts:
                member, = [m for m in archive if m.isfile() and Path(m.name).name == prefix + "-lts"]
                (work / target).write_bytes(archive.extractfile(member).read())
        marker = "wpmmcc-boot-" + secrets.token_hex(12)
        init = f"""#!/bin/sh
set -eu
test "$(/bin/busybox uname -m)" = aarch64
echo {marker}
/bin/busybox poweroff -f
"""
        extra = b""
        devices = ["-nic", "none"]
        if docker:
            with urllib.request.urlopen(ROOT_URL, timeout=60) as response:
                root = response.read(8 * 1024 * 1024)
            if hashlib.sha256(root).hexdigest() != ROOT_SHA:
                raise RuntimeError("ARM rootfs checksum mismatch")
            extra = entry(b"root.tar.gz", root)
            init = Path(__file__).with_name("ci-arm64-docker.sh").read_text(encoding="utf-8").replace("@MARKER@", marker)
            devices = ["-drive", "file=modules,format=raw,readonly=on,if=none,id=modules",
                       "-device", "virtio-blk-device,drive=modules",
                       "-netdev", "user,id=out,ipv6=off", "-device", "virtio-net-device,netdev=out"]
        with (work / "initrd").open("ab") as stream:
            stream.write(bytes(-stream.tell() % 4))
            stream.write(extra + entry(b"ci-init", init.encode()) + entry(b"TRAILER!!!", b""))
        result = subprocess.run(
            [qemu, "-machine", "virt,accel=tcg", "-cpu", "max", "-m", "3072" if docker else "1024",
             "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
             *devices, "-rtc", "base=utc", "-no-reboot", "-kernel", "kernel", "-initrd", "initrd",
             "-append", "console=ttyAMA0 rdinit=/ci-init panic=1"],
            cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=900 if docker else 240,
        )
        for line in result.stdout.splitlines():
            if line.startswith(b"stage:") and line[6:].replace(b"-", b"").isalpha() and len(line) < 48:
                print(line.decode("ascii"))
        if result.returncode or marker.encode() not in result.stdout.splitlines():
            output = (result.stdout + result.stderr).lower()
            hints = ("dns", "temporary error", "network unreachable", "bad address", "certificate",
                     "connection refused", "permission denied", "no such package", "no such file",
                     "unable to select packages", "untrusted signature", "no space left", "not found",
                     "operation not permitted", "failed to start daemon", "failed to mount", "timeout",
                     "read-only file system", "not supported", "unable to lock", "cannot connect")
            print("Guest diagnostics:", [hint for hint in hints if hint.encode() in output])
            raise RuntimeError(f"ARM64 guest probe incomplete: exit={result.returncode}, "
                               f"kernel_started={b'Linux version' in result.stdout}, "
                               f"init_started={b'Run /ci-init' in result.stdout}")
        if docker:
            print("[PASS] ARM64 QEMU Docker, Compose scratch build, execution, cleanup and shutdown")
        else:
            print("[PASS] Native Windows ARM64 QEMU booted and stopped offline aarch64 Linux; Docker not tested")


if __name__ == "__main__":
    main()
