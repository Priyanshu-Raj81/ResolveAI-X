"""End-to-end verification against URLs discovered from the lab only."""

import json
import time
from uuid import uuid4

import httpx


def wait_for(check, description, timeout=90):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        try:
            result = check()
            if result:
                return result
        except (httpx.TransportError, httpx.HTTPStatusError):
            pass
        time.sleep(2)
    raise RuntimeError(f"Timed out waiting for {description}")


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def checkout(client, urls):
    return client.post(urls["order"] + "/orders", json={"amount_paise": 1250})


def healthy(client, urls):
    ready = client.get(urls["order"] + "/ready").raise_for_status().json()
    if ready.get("redis") != "ok":
        return False
    response = checkout(client, urls).raise_for_status()
    return response if response.json()["payment"]["status"] == "paid" else False


def correlated_trace(client, urls, trace_id):
    result = (
        client.get(urls["jaeger"] + "/api/traces/" + trace_id).raise_for_status().json()
    )
    if not result.get("data"):
        return None
    trace = result["data"][0]
    spans = trace["spans"]
    operations = {span["operationName"] for span in spans}
    if (
        not {
            "order /orders",
            "payment POST /payments",
            "payment /payments",
            "redis DELETE",
            "postgresql transaction",
        }
        <= operations
    ):
        return None
    services = {
        trace["processes"][span["processID"]]["serviceName"]
        for span in spans
        if span["operationName"] == "postgresql transaction"
    }
    if services == {"order", "payment"}:
        return sorted(operations)


def verify_logs(lab, evidence):
    output = lab.compose(
        "logs", "--no-log-prefix", "--no-color", "order", "payment", capture=True
    )
    for item in evidence:
        services = set()
        for line in output.splitlines():
            if item["trace_id"] in line and line.startswith("{"):
                row = json.loads(line)
                if (
                    row.get("request_id") == item["request_id"]
                    and row.get("status_code") == 201
                ):
                    services.add(row["service"])
        require(services == {"order", "payment"}, "Missing correlated checkout logs")
        item["logs"] = sorted(services)


def cycle(lab, client, urls, fault, rule):
    control = urls["control"]
    token = (lab.directory / "webhook").read_text()
    headers = {"Authorization": "Bearer " + token}

    def incidents():
        return client.get(control + "/incidents").raise_for_status().json()

    def change(status):
        client.patch(
            detail, json={"status": status}, headers=headers
        ).raise_for_status()

    def quiet():
        response = client.get(urls["prometheus"] + "/api/v1/alerts").raise_for_status()
        alerts = response.json()["data"]["alerts"]
        return not any(
            alert["labels"]["job"] == "order" and alert["labels"]["alertname"] == rule
            for alert in alerts
        )

    # A previous checkout can still contribute to the rolling p95.
    if fault == "latency":
        time.sleep(12)
    wait_for(quiet, rule + " baseline", 120)
    previous = {row["id"] for row in incidents()}

    def firing():
        if fault == "latency":
            checkout(client, urls)
        for row in incidents():
            if (
                row["id"] not in previous
                and row["service"] == "order"
                and row["name"] == rule
                and row["status"] == "open"
            ):
                return row
        return None

    print("Inject", fault, flush=True)
    try:
        lab.signal.write_text(fault + " " + uuid4().hex)
        row = wait_for(firing, rule)
        detail = control + "/incidents/" + str(row["id"])
        print("Firing", rule, row["id"], row["observed"], flush=True)
        change("acknowledged")
        marker = "redact-me@example.invalid"
        payload = {
            "status": "firing",
            "startsAt": row["started"],
            "labels": {"job": "order", "alertname": rule, "owner": marker},
            "annotations": {"observed": row["observed"], "description": marker},
        }
        duplicate = client.post(
            control + "/webhooks/alertmanager",
            json={"alerts": [payload]},
            headers=headers,
        ).raise_for_status()
        require(
            duplicate.json()["incident_ids"] == [row["id"]],
            "Duplicate created another incident",
        )
        if fault in ("database", "payment", "pool"):
            require(
                checkout(client, urls).status_code == 503, "Expected controlled failure"
            )
        if fault == "redis":
            response = client.get(
                urls["order"] + "/operations/order-counts"
            ).raise_for_status()
            require(
                response.headers.get("X-Cache") == "bypass", "Expected cache bypass"
            )
    finally:
        lab.signal.write_text("")

    wait_for(
        lambda: client.get(detail).raise_for_status().json()["status"] == "recovering",
        rule + " clear",
        150,
    )
    for _ in range(2):
        time.sleep(2)
        response = wait_for(lambda: healthy(client, urls), "healthy paid checkout")
    trace = response.headers["x-trace-id"]
    operations = wait_for(
        lambda: correlated_trace(client, urls, trace), "distributed spans"
    )
    change("resolved")
    result = client.get(detail).raise_for_status()
    require(marker not in result.text, "Unexpected unfiltered field")
    timeline = [event["status"] for event in result.json()["timeline"]]
    require(
        timeline == ["open", "acknowledged", "recovering", "resolved"],
        "Unexpected timeline",
    )
    print("Recovered", rule, trace, flush=True)
    return {
        "incident": row["id"],
        "rule": rule,
        "sample": row["observed"],
        "timeline": timeline,
        "request_id": response.headers["x-request-id"],
        "trace_id": trace,
        "operations": operations,
    }


def demonstrate(lab, faults):
    urls = lab.urls()
    lab.signal.write_text("")
    with httpx.Client(timeout=20, trust_env=False) as client:
        wait_for(lambda: healthy(client, urls), "checkout", 300)
        wait_for(lambda: client.get(urls["control"] + "/ready").is_success, "control")
        password = (lab.directory / "grafana").read_text()
        dashboards = wait_for(
            lambda: (
                client.get(
                    urls["grafana"] + "/api/search?type=dash-db",
                    auth=("admin", password),
                )
                .raise_for_status()
                .json()
            ),
            "Grafana dashboards",
            180,
        )
        require(
            {"rx-checkout", "rx-dependencies"} <= {d["uid"] for d in dashboards},
            "Missing dashboards",
        )
        evidence = []
        for fault, rule in faults.items():
            evidence.append(cycle(lab, client, urls, fault, rule))
            verify_logs(lab, evidence[-1:])
            (lab.directory / "results.json").write_text(
                json.dumps(evidence, indent=2) + "\n"
            )
        print("Verified", len(evidence), "cycles with log and trace correlation")
