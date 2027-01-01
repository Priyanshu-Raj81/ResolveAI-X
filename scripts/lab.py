"""Start, exercise and remove only this workspace's disposable Compose project."""

import argparse
import json
import os
import re
import secrets
import subprocess
from pathlib import Path

from init_monitoring import initialize

ROOT = Path(__file__).resolve().parents[1]
LAB = ROOT / ".rx-lab"
CURRENT = LAB / "current"
HOST = (
    "npipe:////./pipe/docker_engine"
    if os.name == "nt"
    else "unix:///var/run/docker.sock"
)
PORTS = {
    "order": 8000,
    "payment": 8000,
    "control": 8000,
    "prometheus": 9090,
    "alertmanager": 9093,
    "jaeger": 16686,
    "grafana": 3000,
}
FAULTS = {
    "redis": "RedisUnavailable",
    "database": "DatabaseUnavailable",
    "payment": "PaymentUnavailable",
    "config": "InvalidConfiguration",
    "pool": "PoolExhausted",
    "latency": "HighLatency",
}


def prepare():
    LAB.mkdir(mode=0o700, exist_ok=True)
    name = "rx-lab-" + secrets.token_hex(8)
    directory = LAB / name
    initialize(directory)
    (directory / "fixture").mkdir()
    (directory / "fixture/current").touch()
    env = {
        f"RX_{role}_PASSWORD": secrets.token_hex(32)
        for role in ("REDIS", "ADMIN", "ORDER", "PAYMENT")
    }
    (directory / "env.json").write_text(json.dumps(env))
    with CURRENT.open("x") as marker:
        marker.write(name)


class Lab:
    def __init__(self):
        name = CURRENT.read_text()
        if not re.fullmatch(r"rx-lab-[0-9a-f]{16}", name):
            raise RuntimeError("Invalid lab marker")
        self.directory = LAB / name
        self.signal = self.directory / "fixture/current"
        self.command = [
            "docker",
            "--host",
            HOST,
            "compose",
            "--env-file",
            str(self.signal.parent / "empty.env"),
            "-p",
            name,
        ]
        (self.signal.parent / "empty.env").touch()
        for file in ("compose.yaml", "compose.monitoring.yaml", "compose.lab.yaml"):
            self.command.extend(["-f", file])
        self.env = {
            key: value
            for key, value in os.environ.items()
            if not key.upper().startswith(("RX_", "COMPOSE_", "DOCKER_", "PAYMENT_"))
        }
        self.env.update(json.loads((self.directory / "env.json").read_text()))
        self.env.update(
            RX_MONITOR_DIR=f"./.rx-lab/{name}",
            RX_DB_NAME="resolveai_x_test",
            RX_DB_CONNECT_TIMEOUT="3",
        )
        for prefix in (
            "RX_DB",
            "RX_REDIS",
            "ORDER",
            "PAYMENT",
            "CONTROL",
            "PROM",
            "ALERT",
            "JAEGER",
            "GRAFANA",
        ):
            self.env[prefix + "_PORT"] = "0"

    def compose(self, *args, capture=False):
        return subprocess.run(
            [*self.command, *args],
            env=self.env,
            cwd=ROOT,
            text=True,
            check=True,
            stdout=subprocess.PIPE if capture else None,
        ).stdout

    def urls(self):
        services = self.compose("ps", "--format", "json", capture=True)
        urls = {}
        for line in services.splitlines():
            item = json.loads(line)
            service = item["Service"]
            for port in item.get("Publishers") or []:
                if (
                    port["TargetPort"] == PORTS.get(service)
                    and port["URL"] == "127.0.0.1"
                ):
                    urls[service] = f"http://127.0.0.1:{port['PublishedPort']}"
        return urls


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "action", choices=["up", "status", "check", "reset", "down", "demo", *FAULTS]
    )
    action = parser.parse_args().action
    if action == "up" and not CURRENT.exists():
        prepare()
    lab = Lab()
    if action == "down":
        lab.compose("down", "--volumes", "--timeout", "8")
        CURRENT.unlink()
        for filename in ("webhook", "grafana", "env.json"):
            (lab.directory / filename).unlink()
    elif action == "reset":
        lab.signal.write_text("")
    elif action == "check":
        lab.compose(
            "exec",
            "-T",
            "prometheus",
            "promtool",
            "check",
            "config",
            "/etc/prometheus/prometheus.yml",
        )
        lab.compose(
            "exec",
            "-T",
            "prometheus",
            "promtool",
            "test",
            "rules",
            "/etc/prometheus/rules.test.yml",
        )
        lab.compose(
            "exec",
            "-T",
            "alertmanager",
            "amtool",
            "check-config",
            "/etc/alertmanager/config.yml",
        )
    elif action == "status":
        lab.compose("ps", "-a")
    elif action == "up":
        lab.signal.write_text("")
        lab.compose("up", "-d", "--no-build")
        print(lab.urls())
    else:
        from exercise import demonstrate

        demonstrate(lab, FAULTS if action == "demo" else {action: FAULTS[action]})


if __name__ == "__main__":
    main()
