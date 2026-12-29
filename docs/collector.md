# Persistent Trane Link capture with Docker

Run on a Linux systemd host with local Docker Engine, Python 3.9+ and curl. If Docker is missing on Debian or Ubuntu, the installer uses apt to install docker.io without removing packages. Allow space for daily archives and uncompressed hourly files. The collector does not prune old days. Reserve the bridge IP in DHCP. The ESPHome bridge must already emit TRANE_CAN_LIVE on the native API.

## Install or resume

Run as root. Replace the documentation address with the bridge IP. The installer enables Docker at boot and starts one named container.

```bash
(
  set -eu
  installer=$(mktemp)
  trap 'rm -f "$installer"' EXIT
  curl -fsSL https://raw.githubusercontent.com/uncharted9898/esphome-trane/dev/tools/install_trane_collector.py -o "$installer"
  python3 "$installer" 192.0.2.10
)
```

From a checkout use `sudo python3 tools/install_trane_collector.py 192.0.2.10`. For an encrypted API, export ESPHOME_NOISE_PSK in the root shell before first creation and unset it afterward. Docker administrators can inspect container environment variables. Reruns preserve existing container credentials.

The installer keeps an existing nonempty /root/tranelogs/trane_log_collector.py. Otherwise it verifies a sibling collector or downloads and verifies the pinned repository version. It reuses local/trane-collector:1 when present. A new build uses python:3.13-slim and installs aioesphomeapi once. Fresh builds resolve current dependencies. Docker runs the following command from /app with host networking, an init process, and restart policy unless-stopped.

```bash
python trane_log_collector.py 192.0.2.10 -o /data/trane/trane.jsonl
```

The application directory mounts read-only at /app. /data/trane mounts read-write at the same path. Docker logs rotate at 10 MB with three files. This limit excludes actual captures. The collector appends hourly trane-YYYY-MM-DD-HH.jsonl files using the container clock (UTC by default), archives prior days into trane-YYYY-MM-DD.tar.gz on rollover or startup, and removes archived chunks after verification. Partial days can therefore produce small archives.

## Verification and recovery

A December 29 recovery showed that a running process and a Recording banner could coexist with a 165-byte startup file. The container could not resolve the .local name. The numeric bridge address worked on TCP 6053 and yielded 41,985 bytes in five seconds. The installer checks for three distinct newly written CAN ticks from the requested source within about one minute. This is a startup check. Docker restarts exited collectors but cannot detect a running process with stalled capture.

```bash
systemctl is-enabled docker
docker inspect -f 'Running={{.State.Running}} Restart={{.HostConfig.RestartPolicy.Name}} Restarts={{.RestartCount}}' trane-collector
docker logs --tail 30 trane-collector
ls -lht /data/trane | head
df -h /data/trane
```

Rerun the installer after reboot to verify traffic. A matching running container is left running. A stopped matching container is started. A manual docker stop suppresses automatic startup until docker start trane-collector. On timeout the container remains available for inspection. Check the address, API encryption, bridge logging and disk space. Do not run a second foreground writer against the same files.

If the address, credentials or mounts change, first verify the container belongs to this collector. Stop it and retain it for rollback with the following commands, then run the installer again with the corrected settings.

```bash
docker stop trane-collector
docker rename trane-collector "trane-collector-backup-$(date +%s)"
```

To roll back, stop and rename the replacement, rename the saved container back to trane-collector and start it. The bind-mounted capture directory stays in place throughout.
