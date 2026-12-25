FROM wspr-apt-enrollment:linked AS station
RUN apt-get update && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends systemd-sysv dbus libgpiod3 && apt-get clean
FROM wspr-phase1-reboot:local
COPY --from=station / /guest/
