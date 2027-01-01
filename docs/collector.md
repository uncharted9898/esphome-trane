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

The installer keeps an existing nonempty /root/tranelogs/trane_log_collector.py. Otherwise it verifies a sibling collector or downloads and verifies the pinned repository version. It reuses local/trane-collector:3 when present. A new build uses python:3.13-slim and installs aioesphomeapi once. New images pin aioesphomeapi 46.34.0. Transitive packages and the Python base image can still change. Docker runs the following command from /app with host networking, an init process, and restart policy unless-stopped.

```bash
python trane_log_collector.py 192.0.2.10 -o /data/trane/trane.jsonl
```

The application directory mounts read-only at /app. /data/trane mounts read-write at the same path. Docker logs rotate at 10 MB with three files. This limit excludes actual captures. The collector appends hourly trane-YYYY-MM-DD-HH.jsonl files using the container clock (UTC by default), archives prior days into trane-YYYY-MM-DD.tar.gz on rollover or startup, and removes archived chunks after verification. Partial days can therefore produce small archives.

## Verification and recovery

A December 29 recovery showed that a running process and a Recording banner could coexist with a 165-byte startup file. The container could not resolve the .local name. The numeric bridge address worked on TCP 6053 and yielded 41,985 bytes in five seconds. The installer checks for three distinct newly written CAN ticks from the requested source within about one minute. This is a startup check. Version 3 also tracks distinct valid CAN ticks and exits after 120 seconds without progress so Docker can restart it.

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

## Upgrade, status and export

From the repository root on the Docker host, substitute the actual numeric IP. A normal invocation preserves the installed script. By default the explicit upgrade accepts the shipped v2 digest and resumes a matching v3 installation. Other checksums stop the migration before downtime. Supply the existing encryption environment if applicable.

```bash
sudo python3 tools/install_trane_collector.py --upgrade 192.0.2.10
sudo python3 tools/trane_storage.py status
sudo docker inspect -f '{{.State.Health.Status}}' trane-collector
sudo python3 tools/trane_storage.py export 2026-12-15 /root/trane-since-dec15.tar.gz
```

For an earlier manual installation, compare the script with your retained copy or previously recorded SHA-256. Use the approved digest literally. Never substitute the output of a fresh checksum command directly into the upgrade. The image tag alone cannot identify the bind-mounted script.

```bash
sha256sum /root/tranelogs/trane_log_collector.py
# After review, replace APPROVED_DIGEST with the full 64 hexadecimal characters.
sudo python3 tools/install_trane_collector.py --upgrade --expected-current-sha256 APPROVED_DIGEST 192.0.2.10
```

The pin applies only to the existing installation. Omit it on subsequent normal runs. The installer still checks the Docker command, host network, mounts and replacement checksum. It rechecks the container identity, running state and current script after building. A mismatch aborts before stopping the service. A failed migration can leave a stopped failed container for diagnosis. Check the active name and live frames before retrying.

Upgrade prebuilds the image, retains the old container and script, then verifies new ticks. On failed verification it restores the previous script and container. For later manual rollback stop and rename the new container, restore the saved script to /root/tranelogs/trane_log_collector.py **before** starting the saved container, then rename it back and verify. Both containers use the same script mount. Never start both.

Progress touches trane.live at most once per five seconds. Status returns nonzero at 75 seconds or below 1 GiB free. The Linux writer lock covers the output base. Docker unhealthy alone does not restart a container. The collector watchdog handles an idle subscription while the event loop runs. A blocked filesystem or frozen process still needs host supervision. Startup archive recovery can delay live collection.

Midnight compression runs off the API event loop. Source cleanup requires matching contents and a readable gzip trailer. Conflicts leave the originals for manual comparison. An interrupted temporary archive can be rebuilt from retained chunks. No historical daily bundle is pruned. Export includes archived days intact plus unarchived hourly JSONL through the last complete line, inclusive by filename date. Use a fresh destination outside the capture directory. Retry if rotation races export. Keep exports private.
