"""Verify that a standard hosted Windows runner can boot a local WSL2 guest."""

import argparse
import gzip
import hashlib
import os
import pathlib
import platform
import re
import shutil
import subprocess
import tempfile
import urllib.request
import uuid

ALPINE_VERSION = "3.23.2"
ROOTFS_SHA256 = {
    "x86_64": "b50bf42e519420ca2be48dd0efa22aa087c708d0602b67d413406533bef9dab5",
    "aarch64": "0a6c278a906bb7dc1c14f3dae426b4494280cdc421697977459bd37f91287d09",
}
ERROR_CODE = re.compile(r"\b(?:WSL_E_[A-Z0-9_]+|HCS_E_[A-Z0-9_]+|0x[0-9A-Fa-f]{8})\b")
KERNEL_RELEASE = re.compile(r"[0-9][0-9A-Za-z.+_-]*-microsoft-standard-WSL2[0-9A-Za-z.+_-]*")


class Blocked(RuntimeError):
    pass


def decode(raw: bytes) -> str:
    return raw.decode("utf-16-le" if b"\x00" in raw else "utf-8", errors="replace").strip("\ufeff \r\n")


def command(wsl: str, stage: str, *args: str) -> str:
    try:
        result = subprocess.run([wsl, *args], capture_output=True, timeout=75, check=False)
    except subprocess.TimeoutExpired:
        raise Blocked(f"{stage}: WSL command timed out") from None
    except OSError:
        raise Blocked(f"{stage}: could not launch wsl.exe") from None
    output = decode(result.stdout)
    if result.returncode:
        codes = sorted(set(ERROR_CODE.findall(output + "\n" + decode(result.stderr))))
        raise Blocked(f"{stage}: exit {result.returncode}, codes: {', '.join(codes) or 'none'}")
    return output


def download_rootfs(arch: str, directory: pathlib.Path) -> pathlib.Path:
    branch = ALPINE_VERSION.rsplit(".", 1)[0]
    url = (f"https://dl-cdn.alpinelinux.org/alpine/v{branch}/releases/{arch}/"
           f"alpine-minirootfs-{ALPINE_VERSION}-{arch}.tar.gz")
    with urllib.request.urlopen(url, timeout=30) as response:
        compressed = response.read(8 * 1024 * 1024)
    if hashlib.sha256(compressed).hexdigest() != ROOTFS_SHA256[arch]:
        raise Blocked("downloaded Linux rootfs did not match the pinned SHA-256")
    archive = directory / "rootfs.tar"
    archive.write_bytes(gzip.decompress(compressed))
    return archive


def probe(wsl: str, arch: str, directory: pathlib.Path) -> str:
    archive = download_rootfs(arch, directory)
    name = f"wpmmcc-ci-wsl2-{uuid.uuid4().hex}"
    guest = directory / "guest"
    guest.mkdir()
    imported = False
    try:
        command(wsl, "import WSL2 guest", "--import", name, str(guest), str(archive), "--version", "2")
        imported = True
        machine = command(wsl, "boot WSL2 guest", "--distribution", name, "--exec", "/bin/busybox", "uname", "-m")
        kernel = command(wsl, "read WSL2 kernel", "--distribution", name, "--exec", "/bin/busybox", "uname", "-r")
        if machine != arch or not KERNEL_RELEASE.fullmatch(kernel):
            raise Blocked("booted guest did not report the matching architecture and a WSL2 kernel")
        return kernel
    finally:
        try:
            command(wsl, "unregister temporary guest", "--unregister", name)
        except Blocked as error:
            if imported or "WSL_E_DISTRO_NOT_FOUND" not in str(error):
                print(f"[BLOCKED] {error}", flush=True)
            if imported:
                raise


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("architecture", choices=ROOTFS_SHA256)
    expected = parser.parse_args().architecture
    actual = {"amd64": "x86_64", "arm64": "aarch64"}.get(platform.machine().lower(), platform.machine().lower())
    wsl = shutil.which("wsl.exe")
    if os.name != "nt" or actual != expected or not wsl:
        print("[BLOCKED] Windows runner architecture mismatch or wsl.exe unavailable")
        return 1
    try:
        with tempfile.TemporaryDirectory(prefix="wpmmcc-ci-wsl2-") as path:
            release = probe(wsl, expected, pathlib.Path(path))
    except Blocked as error:
        print(f"[BLOCKED] {error}")
        return 1
    except (OSError, EOFError):
        print("[BLOCKED] Could not acquire or clean up the temporary Linux rootfs")
        return 1
    print(f"[PASS] Local WSL2 guest booted ({expected}, {release}) and was unregistered; Docker not tested")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
