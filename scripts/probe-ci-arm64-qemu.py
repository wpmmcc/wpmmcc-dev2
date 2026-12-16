"""Boot a checksum-pinned offline Linux guest on GitHub's Windows ARM64 runner."""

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


def entry(name: bytes, payload: bytes) -> bytes:
    # Linux accepts a second newc archive after the vendor's compressed initramfs.
    fields = (1, 0o100755, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name) + 1, 0)
    header = b"070701" + b"".join(b"%08x" % value for value in fields) + name + b"\0"
    return header + bytes(-len(header) % 4) + payload + bytes(-len(payload) % 4)


def main() -> None:
    if os.name != "nt" or os.environ.get("RUNNER_ARCH") != "ARM64" or os.environ.get("GITHUB_ACTIONS") != "true":
        raise RuntimeError("Expected the Windows ARM64 GitHub runner")
    qemu = Path(sys.argv[1]) / "clangarm64/bin/qemu-system-aarch64.exe"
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
            for prefix, target in (("vmlinuz", "kernel"), ("initramfs", "initrd")):
                member, = [m for m in archive if m.isfile() and Path(m.name).name == prefix + "-lts"]
                (work / target).write_bytes(archive.extractfile(member).read())
        marker = "wpmmcc-boot-" + secrets.token_hex(12)
        init = f"""#!/bin/sh
set -eu
test "$(/bin/busybox uname -m)" = aarch64
echo {marker}
/bin/busybox poweroff -f
"""
        with (work / "initrd").open("ab") as stream:
            stream.write(bytes(-stream.tell() % 4))
            stream.write(entry(b"ci-init", init.encode()) + entry(b"TRAILER!!!", b""))
        result = subprocess.run(
            [qemu, "-machine", "virt,accel=tcg", "-cpu", "max", "-m", "1024",
             "-nodefaults", "-display", "none", "-serial", "stdio", "-monitor", "none",
             "-nic", "none", "-no-reboot", "-kernel", "kernel", "-initrd", "initrd",
             "-append", "console=ttyAMA0 rdinit=/ci-init panic=1"],
            cwd=work, stdin=subprocess.DEVNULL, capture_output=True, timeout=240,
        )
        if result.returncode or marker.encode() not in result.stdout.splitlines():
            raise RuntimeError(f"ARM64 guest boot not confirmed: exit={result.returncode}, "
                               f"kernel_started={b'Linux version' in result.stdout}, "
                               f"init_started={b'Run /ci-init' in result.stdout}")
        print("[PASS] Native Windows ARM64 QEMU booted and stopped offline aarch64 Linux; Docker not tested")


if __name__ == "__main__":
    main()
