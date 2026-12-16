"""Boot a pinned ARM guest on hosted Windows, optionally exercising guest Docker."""

import contextlib
import hashlib
import http.server
import os
from pathlib import Path
import re
import runpy
import secrets
import shutil
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import urllib.request


URL = "https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/aarch64/alpine-netboot-3.23.2-aarch64.tar.gz"
SHA256 = "a1427c715165877c05bff0c827e6dfcc91d33b581a3ecb52e3e0d20db3ff987c"
ROOT_URL = "https://dl-cdn.alpinelinux.org/alpine/v3.23/releases/aarch64/alpine-minirootfs-3.23.2-aarch64.tar.gz"
ROOT_SHA = "0a6c278a906bb7dc1c14f3dae426b4494280cdc421697977459bd37f91287d09"


class AlpinePackages(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def do_GET(self):
        if self.path == "/verify-http":
            try:
                self.server.windows_http(self.server.fixture_port, self.server.token)
            except RuntimeError:
                self.send_error(502)
                return
            self.server.verified = True
            self.send_response(200)
            self.end_headers()
            self.wfile.write(b"verified")
            return
        if not re.fullmatch(r"/(main|community)/aarch64/(APKINDEX\.tar\.gz|[A-Za-z0-9_+.-]+\.apk)", self.path):
            self.send_error(404)
            return
        try:
            with urllib.request.urlopen("https://dl-cdn.alpinelinux.org/alpine/v3.23" + self.path,
                                        timeout=60) as source:
                self.send_response(200)
                if source.length is not None:
                    self.send_header("Content-Length", str(source.length))
                self.end_headers()
                shutil.copyfileobj(source, self.wfile)
                self.server.served += 1
        except OSError:
            print("stage:package-transfer-failed", flush=True)
            self.close_connection = True


@contextlib.contextmanager
def package_source():
    # The only inbound forward is a runner-loopback HTTP fixture, never the engine.
    with http.server.ThreadingHTTPServer(("127.0.0.1", 0), AlpinePackages) as server:
        with socket.socket() as reservation:
            reservation.bind(("127.0.0.1", 0))
            server.fixture_port = reservation.getsockname()[1]
        server.windows_http = runpy.run_path(str(Path(__file__).with_name("probe-ci-wsl2.py")))["windows_http"]
        server.token = secrets.token_hex(16)
        server.verified = False
        server.served = 0
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()
            print(f"Signed Alpine index/package transfers: {server.served}")


def entry(name: bytes, payload: bytes) -> bytes:
    # Linux accepts a second newc archive after the vendor's compressed initramfs.
    fields = (1, 0o100755, 0, 0, 1, 0, len(payload), 0, 0, 0, 0, len(name) + 1, 0)
    header = b"070701" + b"".join(b"%08x" % value for value in fields) + name + b"\0"
    return header + bytes(-len(header) % 4) + payload + bytes(-len(payload) % 4)


def image_disks(work: Path) -> list[str]:
    config = work / "empty-docker-config"
    config.mkdir()
    env = {**os.environ, "DOCKER_CONFIG": str(config)}
    devices = []
    for index, image in enumerate(("nginx:1.27-alpine", "python:3.12-slim", "postgres:16-alpine")):
        disk = f"image{index}"
        print(f"Preparing public linux/arm64 {image}", flush=True)
        subprocess.run(["crane", "pull", "--platform", "linux/arm64", "docker.io/library/" + image, disk],
                       cwd=work, env=env, check=True, timeout=180)
        if (work / disk).stat().st_size % 512:
            raise RuntimeError("Expected sector-aligned Docker image tar")
        devices.extend(["-drive", f"file={disk},format=raw,readonly=on,if=none,id={disk}",
                        "-device", f"virtio-blk-device,drive={disk},serial={disk}"])
    return devices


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
                       "-device", "virtio-blk-device,drive=modules,serial=modules",
                       *image_disks(work),
                       "-netdev", "user,id=out,ipv6=off", "-device", "virtio-net-device,netdev=out"]
        with (package_source() if docker else contextlib.nullcontext()) as server:
            if docker:
                init = init.replace("@REPO@", f"http://10.0.2.2:{server.server_port}").replace("@TOKEN@", server.token)
                devices[devices.index("user,id=out,ipv6=off")] += (
                    f",hostfwd=tcp:127.0.0.1:{server.fixture_port}-10.0.2.15:18081"
                )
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
        lines = result.stdout.splitlines()
        for line in lines:
            if re.fullmatch(rb"stage:[a-z-]{1,41}|(?:guest|init)-exit:[0-9]{1,3}", line):
                print(line.decode("ascii"))
        required = [marker.encode()]
        if docker:
            required.extend([b"stage:daemon-stopped", b"guest-exit:0", b"init-exit:0"])
        if result.returncode or not all(item in lines for item in required):
            output = (result.stdout.rsplit(b"stage:", 1)[-1] + result.stderr).lower()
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
            if not server.verified:
                raise RuntimeError("Missing Windows IPv4 loopback fixture verification")
            print("[PASS] Windows ARM64 loopback returned the exact container HTTP response")
            print("[PASS] ARM64 QEMU Docker, Compose scratch build, execution, cleanup and shutdown")
        else:
            print("[PASS] Native Windows ARM64 QEMU booted and stopped offline aarch64 Linux; Docker not tested")


if __name__ == "__main__":
    main()
