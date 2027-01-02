"""Caller to dependency edges. Keep telemetry transport out of checkout impact."""

import os
import re
from datetime import datetime

import httpx
import networkx as nx
from fastapi import HTTPException

SERVICES = {"order", "payment", "control"}
STORES = {"postgresql", "redis", "sqlite"}
TELEMETRY = {
    ("order", "collector"),
    ("payment", "collector"),
    ("control", "collector"),
    ("collector", "jaeger"),
    ("grafana", "prometheus"),
    ("prometheus", "alertmanager"),
    ("alertmanager", "control"),
    ("control", "jaeger"),
}
OPERATIONS = {
    "postgresql readiness": "postgresql",
    "postgresql transaction": "postgresql",
    "postgresql select": "postgresql",
    "sqlite incidents": "sqlite",
    "redis PING": "redis",
    "redis GET": "redis",
    "redis SET": "redis",
    "redis DELETE": "redis",
    "payment GET /ready": "payment",
    "payment POST /payments": "payment",
}


def read_traces(trace_id: str | None) -> list[dict]:
    base = os.getenv("RX_JAEGER_URL", "http://127.0.0.1:16686")
    traces = []
    try:
        with httpx.Client(base_url=base, timeout=5, trust_env=False) as client:
            if trace_id:
                replies = [client.get(f"/api/traces/{trace_id}")]
            else:
                replies = [
                    client.get(
                        "/api/traces",
                        params={"service": service, "limit": 30, "lookback": "1h"},
                    )
                    for service in sorted(SERVICES)
                ]
            for response in replies:
                if trace_id and response.status_code == 404:
                    raise HTTPException(404, "Trace not found.")
                data = response.raise_for_status().json()["data"]
                if not isinstance(data, list):
                    raise ValueError
                traces.extend(data)
    except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
        raise HTTPException(503, "Trace source unavailable or malformed.") from exc
    if trace_id and not traces:
        raise HTTPException(404, "Trace not found.")
    return traces


def trace_edges(trace: dict) -> set[tuple[str, str]]:
    """Use only known processes, CHILD_OF links and fixed local client spans."""
    processes = trace["processes"]
    spans = trace["spans"]
    owners = {
        span["spanID"]: processes[span["processID"]]["serviceName"] for span in spans
    }
    edges = set()
    for span in spans:
        owner = owners[span["spanID"]]
        if owner not in SERVICES:
            continue
        target = OPERATIONS.get(span["operationName"])
        if target and owner != target:
            edges.add((owner, target))
        for ref in span.get("references", []):
            if (
                ref["refType"] != "CHILD_OF"
                or ref.get("traceID", trace["traceID"]) != trace["traceID"]
            ):
                continue
            caller = owners.get(ref["spanID"])
            if caller in SERVICES and caller != owner:
                edges.add((caller, owner))
    return edges


def build_graph(traces: list[dict]) -> nx.DiGraph:
    graph = nx.DiGraph()
    graph.add_nodes_from(sorted(SERVICES | STORES))
    seen = set()
    for trace in traces:
        try:
            key = trace["traceID"]
            if not re.fullmatch(r"[0-9a-f]{16}([0-9a-f]{16})?", key) or key in seen:
                continue
            edges = trace_edges(trace)
        except (TypeError, KeyError, AttributeError):
            continue
        seen.add(key)
        for source, target in sorted(edges):
            if not graph.has_edge(source, target):
                graph.add_edge(source, target, traces=0, example_trace_id=key)
            graph[source][target]["traces"] += 1
    graph.graph["trace_count"] = len(seen)
    return graph


def compare_alerts(
    graph: nx.DiGraph, focus: str, incidents: list[dict], anchor: int | None
):
    """Pair journal events by observed job. Missing paths never prove independence."""
    if anchor is None:
        return []
    first = next((r for r in incidents if r["id"] == anchor), None)
    if first is None or first["service"] != focus:
        raise HTTPException(404, "Select an incident for the focus service.")
    start = datetime.fromisoformat(first["started"])
    related = nx.ancestors(graph, focus) | nx.descendants(graph, focus) | {focus}
    comparisons = []
    for row in incidents:
        if row["id"] == anchor:
            continue
        job = row["service"]
        delta = (datetime.fromisoformat(row["started"]) - start).total_seconds()
        shared = nx.descendants(graph, focus) & nx.descendants(graph, job)
        if not graph.degree(focus) or not graph.degree(job):
            relation = "unknown"
        elif job in related:
            relation = "connected"
        elif shared:
            relation = "shared_dependency"
        else:
            relation = "possibly_unrelated"
        comparisons.append(
            {
                "id": row["id"],
                "service": job,
                "alert": row["name"],
                "onset_delta_seconds": delta,
                "within_five_minutes": abs(delta) <= 300,
                "relation": relation,
                "shared": sorted(shared),
            }
        )
    return sorted(comparisons, key=lambda item: abs(item["onset_delta_seconds"]))


def analyze(
    graph: nx.DiGraph, focus: str, incidents: list[dict], anchor: int | None = None
) -> dict:
    if focus not in graph:
        raise HTTPException(422, "Unknown application or store.")
    distances = nx.single_source_shortest_path_length(graph.reverse(copy=False), focus)
    upstream = sorted(set(distances) - {focus})
    downstream = list(nx.dfs_preorder_nodes(graph, focus))[1:]
    affected = sorted(SERVICES & set(distances))
    shared = {
        node: sorted(graph.predecessors(node))
        for node in graph
        if graph.in_degree(node) > 1
    }
    nodes = set(graph) | {node for edge in TELEMETRY for node in edge}
    links = [
        {"source": u, "target": v, "evidence": "trace", **graph[u][v]}
        for u, v in sorted(graph.edges)
    ]
    links.extend(
        {"source": u, "target": v, "evidence": "configured_monitoring"}
        for u, v in sorted(TELEMETRY)
    )
    return {
        "focus": focus,
        "trace_count": graph.graph["trace_count"],
        "nodes": [
            {
                "id": node,
                "type": "service"
                if node in SERVICES
                else "store"
                if node in STORES
                else "monitoring",
            }
            for node in sorted(nodes)
        ],
        "edges": links,
        "upstream": upstream,
        "downstream": downstream,
        "upstream_hops": distances,
        "shared_dependencies": shared,
        "blast_radius": {
            "potential_services": affected,
            "count": len(affected),
            "total_services": len(SERVICES),
        },
        "alerts": compare_alerts(graph, focus, incidents, anchor),
        "caveat": "Observed paths and onset times suggest possible impact only. Missing spans can hide links. Correlation does not establish causation.",
    }
