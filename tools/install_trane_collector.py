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
REV = "1b7377fc695fa6320b5b9fe7d616cf63c625b04c"
SHA = "e7b7503c78ea823ea8316d7fdbfe79b24e619eb08850201948d5995278e3b415"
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


def prepare_script():
    target = APP / SCRIPT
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("address", help="ESPHome bridge IP or resolvable hostname")
    args = parser.parse_args()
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
        install(args.address)
        print("Checking for new CAN frames for up to 60 seconds...", flush=True)
        verify(args.address)
        print(output("docker", "inspect", "-f", "Restart={{.HostConfig.RestartPolicy.Name}}", NAME))


if __name__ == "__main__":
    try:
        main()
    except (OSError, RuntimeError, subprocess.CalledProcessError) as exc:
        sys.exit(str(exc))
