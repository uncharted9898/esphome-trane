#!/usr/bin/env python3
"""Install or resume the Trane Docker collector on a Linux systemd host."""
import argparse
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import urllib.request

NAME = "trane-collector"
IMAGE = "local/trane-collector:3"
APP = Path("/root/tranelogs")
DATA = Path("/data/trane")
SCRIPT = "trane_log_collector.py"
REV = "35a51c7ee72c328f0e843dcc56669fb16759eb2f"
SHA = "8130550d3b6e8dec30da920ee5d9a90f6883668dd89018e6b34605ecb0780f22"
URL = f"https://raw.githubusercontent.com/uncharted9898/esphome-trane/{REV}/tools/{SCRIPT}"
DOCKERFILE = """FROM python:3.13-slim
RUN pip install --no-cache-dir aioesphomeapi==46.34.0 && python -c "from aioesphomeapi.log_runner import async_run"
WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
HEALTHCHECK --interval=30s --timeout=5s --start-period=90s --retries=2 CMD python -c "import os,time,sys; sys.exit(not 0 <= time.time()-os.stat('/data/trane/trane.live').st_mtime < 75)"
"""


def output(*cmd):
    return subprocess.check_output(cmd, text=True).strip()


def run(*cmd, **kwargs):
    subprocess.run(cmd, check=True, **kwargs)


def prepare_script(target=None):
    target = target or APP / SCRIPT
    if target.is_file() and target.stat().st_size:
        print(f"Keeping {target}")
        return
    local = Path(__file__).with_name(SCRIPT)
    if local.is_file():
        content = local.read_bytes()
    else:
        with urllib.request.urlopen(URL, timeout=30) as response:
            content = response.read()
    content = content.rstrip(b"\n") + b"\n"
    if hashlib.sha256(content).hexdigest() != SHA:
        raise RuntimeError("Collector checksum mismatch. Check the pinned revision.")
    import tempfile
    with tempfile.NamedTemporaryFile(dir=APP, delete=False) as stream:
        stream.write(content)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        if target.exists() and target.stat().st_size:
            raise RuntimeError("Collector changed during installation")
        os.replace(stream.name, target)
    finally:
        Path(stream.name).unlink(missing_ok=True)


def inspect_existing(address):
    ids = output("docker", "ps", "-aq").split()
    existing = None
    for item in json.loads(output("docker", "inspect", *ids)) if ids else []:
        cmd = item["Config"]["Cmd"] or []
        if item["Name"] != "/" + NAME:
            if item["State"]["Running"] and SCRIPT in " ".join(cmd):
                raise RuntimeError("Another collector is running: " + item["Name"])
            continue
        mounts = {m["Destination"]: (m["Source"], m["RW"]) for m in item["Mounts"]}
        if (cmd != command(address) or item["HostConfig"]["NetworkMode"] != "host"
                or mounts.get("/app") != (str(APP), False)
                or mounts.get("/data/trane") != (str(DATA), True)):
            raise RuntimeError("Existing container configuration differs. See docs/collector.md.")
        existing = item
    return existing


def command(address):
    return ["python", SCRIPT, address, "-o", "/data/trane/trane.jsonl"]


def install(address):
    existing = inspect_existing(address)
    APP.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(parents=True, exist_ok=True)
    prepare_script()
    if existing:
        if existing["HostConfig"]["RestartPolicy"]["Name"] != "unless-stopped":
            run("docker", "update", "--restart=unless-stopped", NAME)
        if not existing["State"]["Running"]:
            run("docker", "start", NAME)
        return
    if not output("docker", "image", "ls", "-q", IMAGE):
        run("docker", "build", "-t", IMAGE, "-", input=DOCKERFILE, text=True)
    args = ["docker", "run", "-d", "--name", NAME, "--restart", "unless-stopped",
            "--network", "host", "--init", "--log-driver", "json-file",
            "--log-opt", "max-size=10m", "--log-opt", "max-file=3",
            "-v", f"{APP}:/app:ro", "-v", f"{DATA}:/data/trane"]
    if os.environ.get("ESPHOME_NOISE_PSK"):
        args.extend(["-e", "ESPHOME_NOISE_PSK"])
    run(*args, IMAGE, *command(address))


def verify(address, timeout=60, interval=2):
    # Only count bytes appended after startup. Follow rotation across UTC midnight.
    offsets = {p: p.stat().st_size for p in DATA.glob("trane-????-??-??-??.jsonl")}
    deadline = time.monotonic() + timeout
    ticks = set()
    while time.monotonic() < deadline:
        time.sleep(interval)
        for path in DATA.glob("trane-????-??-??-??.jsonl"):
            try:
                with path.open("rb") as stream:
                    stream.seek(offsets.get(path, 0))
                    while True:
                        line = stream.readline()
                        if not line.endswith(b"\n"):
                            break
                        offsets[path] = stream.tell()
                        try:
                            row = json.loads(line)
                        except ValueError:
                            continue
                        if (row.get("source") == address and row.get("type") == "can"
                                and isinstance(row.get("device_tick_ms"), int)):
                            ticks.add(row["device_tick_ms"])
            except FileNotFoundError:
                continue
        if len(ticks) >= 3:
            if output("docker", "inspect", "-f", "{{.State.Running}}", NAME) == "true":
                print(f"Verified live CAN traffic from {address} ({len(ticks)} distinct new ticks)")
                return
    raise RuntimeError("No verified live capture. Container retained. Check docker logs --tail 30 trane-collector")


def upgrade(address, expected=None):
    """Explicit migration from a recognized or operator-pinned script. Keep the stopped container."""
    existing = inspect_existing(address)
    target = APP / SCRIPT
    if not existing:
        if expected is not None:
            raise RuntimeError("Expected an existing collector container")
        install(address)
        verify(address)
        return
    if target.is_symlink() or not target.is_file():
        raise RuntimeError("Expected a regular collector script")
    previous = hashlib.sha256(target.read_bytes()).hexdigest()
    if expected is not None and previous != expected:
        raise RuntimeError(f"Installed collector checksum mismatch. Found {previous}")
    if previous == SHA and existing["Config"]["Image"] == IMAGE:
        install(address)
        verify(address)
        return
    if expected is None and previous != "da49eeadfc2dede9facaf50096fd7e67af9d19a6c15cdf6647ecb5aef2189fbb":
        raise RuntimeError("Unrecognized collector. Preserving the existing deployment.")
    if any(v.startswith("ESPHOME_NOISE_PSK=") for v in existing["Config"]["Env"] or []):
        if not os.environ.get("ESPHOME_NOISE_PSK"):
            raise RuntimeError("Provide ESPHOME_NOISE_PSK before upgrading the encrypted collector.")
    # Resolve dependencies and authenticate the replacement before downtime.
    import tempfile
    with tempfile.TemporaryDirectory(dir=APP) as stage:
        replacement = Path(stage) / SCRIPT
        prepare_script(replacement)
        run("docker", "build", "-t", IMAGE, "-", input=DOCKERFILE, text=True)
        current = inspect_existing(address)
        if (not current or current["Id"] != existing["Id"]
                or current["State"]["Running"] != existing["State"]["Running"]
                or target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != previous):
            raise RuntimeError("Deployment changed during build. Aborting upgrade.")
        suffix = str(time.time_ns())
        saved = APP / (SCRIPT + "." + suffix)
        old = NAME + "-backup-" + suffix
        was_running = existing["State"]["Running"]
        if was_running:
            run("docker", "stop", NAME)
        renamed = False
        try:
            run("docker", "rename", NAME, old)
            renamed = True
            if target.is_symlink() or hashlib.sha256(target.read_bytes()).hexdigest() != previous:
                raise RuntimeError("Script changed during shutdown. Aborting upgrade.")
            os.link(target, saved)
            os.replace(replacement, target)
            install(address)
            verify(address)
        except BaseException:
            if renamed:
                if NAME in output("docker", "ps", "-a", "--format", "{{.Names}}").splitlines():
                    run("docker", "stop", NAME)
                    run("docker", "rename", NAME, NAME + "-failed-" + suffix)
                if saved.exists():
                    os.replace(saved, target)
                run("docker", "rename", old, NAME)
            if was_running:
                run("docker", "start", NAME)
            raise
        print(f"Rollback pair: {old} and {saved}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="ESPHome bridge IP or resolvable hostname")
    parser.add_argument("--upgrade", action="store_true", help="replace a recognized v2 with rollback")
    parser.add_argument("--expected-current-sha256", type=str.lower,
                        help="approve exactly this installed script digest for --upgrade")
    args = parser.parse_args()
    pin = args.expected_current_sha256
    if pin is not None and (not args.upgrade or len(pin) != 64 or set(pin) - set("0123456789abcdef")):
        parser.error("--expected-current-sha256 requires --upgrade and 64 hex digits")
    if os.geteuid():
        parser.error("Run as root")
    os.umask(0o077)
    with open("/run/trane-collector-install.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if not shutil.which("docker"):
            if not Path("/etc/debian_version").exists() or not shutil.which("apt-get"):
                parser.error("Install Docker Engine first")
            run("apt-get", "update")
            run("apt-get", "install", "-y", "--no-remove", "docker.io")
        run("systemctl", "enable", "--now", "docker")
        if args.upgrade:
            upgrade(args.address, pin)
            return
        install(args.address)
        print("Checking for new CAN frames for up to 60 seconds...", flush=True)
        verify(args.address)
        print(output("docker", "inspect", "-f", "Restart={{.HostConfig.RestartPolicy.Name}}", NAME))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
