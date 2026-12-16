#!/bin/sh
set -eu
export PATH=/usr/sbin:/usr/bin:/sbin:/bin
/bin/busybox --install -s
trap 'printf "\ninit-exit:%s\n" "$?"; /bin/busybox poweroff -f' EXIT
echo stage:mount
mount -t proc proc /proc
mount -t sysfs sysfs /sys
mount -t devtmpfs devtmpfs /dev
test "$(uname -m)" = aarch64
echo stage:virtio
modprobe -a virtio_mmio virtio_blk virtio_net squashfs || true
for n in $(seq 1 30); do
    if [ -b /dev/vda ] && [ -d /sys/class/net/eth0 ]; then break; fi
    sleep 1
done
echo stage:rootfs
mkdir /guest
mount -t tmpfs -o size=2G tmpfs /guest
tar -xzf /root.tar.gz -C /guest
mkdir -p /guest/modules /guest/run /guest/sys /guest/dev /guest/proc
mount -t squashfs -o ro /dev/vda /guest/modules
ln -s /modules/modules /guest/lib/modules
for fs in dev proc sys; do mount -o bind "/$fs" "/guest/$fs"; done
echo stage:network
ip link set lo up
ip link set eth0 up
ip addr add 10.0.2.15/24 dev eth0
# Keep the script off stdin so Compose cannot consume subsequent shell commands.
cat > /guest/probe.sh <<'GUEST'
trap 'printf "\nguest-exit:%s\n" "$?"' EXIT
echo stage:cgroups
mkdir -p /dev/pts /dev/shm /sys/fs/cgroup
mount -t devpts devpts /dev/pts
mount -t tmpfs tmpfs /dev/shm
mount -t cgroup2 none /sys/fs/cgroup
echo stage:signed-packages
cat > /etc/apk/repositories <<'REPOS'
@REPO@/main
@REPO@/community
REPOS
apk update
echo stage:package-install
apk add docker-engine docker-cli docker-cli-compose docker-cli-buildx
echo stage:engine
dockerd --host unix:///run/docker.sock --storage-driver=vfs --bridge=none \
    --iptables=false --ip6tables=false --ip-forward=false --ip-masq=false >/tmp/daemon.log 2>&1 &
daemon=$!
export DOCKER_HOST=unix:///run/docker.sock
for n in $(seq 1 90); do
    if ! kill -0 "$daemon"; then
        cat /tmp/daemon.log
        exit 1
    fi
    if [ -S /run/docker.sock ] && docker info >/dev/null 2>&1; then break; fi
    sleep 1
done
test "$(docker info --format '{{.OSType}}/{{.Architecture}}')" = linux/aarch64
docker compose version
echo stage:compose-build
mkdir -p /fixture/root/bin /fixture/root/lib
cd /fixture
cp -L /bin/busybox root/bin/
cp -L /lib/ld-musl-aarch64.so.1 root/lib/
printf '%s\n' 'FROM scratch' 'COPY root/ /' 'USER 65534:65534' 'CMD ["/bin/busybox","uname","-m"]' > Dockerfile
cat > compose.yaml <<'YAML'
services:
  check:
    build:
      context: .
      network: none
    network_mode: none
    read_only: true
    cap_drop: [ALL]
YAML
docker compose --progress plain build
printf '\nstage:compose-run\n'
arch=$(docker compose run --no-deps --rm -T check)
printf '\nstage:verify-arch\n'
test "$arch" = aarch64
printf '\nstage:compose-down\n'
docker compose --progress plain down --volumes --rmi local
printf '\nstage:check-containers\n'
remaining=$(docker ps -aq)
test -z "$remaining"
printf '\nstage:daemon-term\n'
kill -TERM "$daemon"
printf '\nstage:daemon-wait\n'
wait "$daemon"
printf '\nstage:daemon-stopped\n'
GUEST
chroot /guest /bin/sh -eu /probe.sh </dev/null
printf '\n%s\n' '@MARKER@'
