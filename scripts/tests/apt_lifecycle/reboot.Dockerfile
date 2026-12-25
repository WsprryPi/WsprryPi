FROM debian:trixie-slim
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends qemu-system-arm linux-image-arm64 busybox-static cpio python3 kmod && apt-get clean
RUN apt-get update && apt-get install -y --no-install-recommends e2fsprogs
