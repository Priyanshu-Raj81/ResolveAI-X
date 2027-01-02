"""Bounded synthetic Jaeger responses exercise the actual control API."""

import secrets
from copy import deepcopy

import httpx
import pytest

from control import dependencies
from control.main import create_app
from tests.client import client_for


def trace():
    return {
        "traceID": "a" * 32,
        "processes": {
            key: {"serviceName": key} for key in ["order", "payment", "control"]
        },
        "spans": [
            {"spanID": "1", "processID": "order", "operationName": "order /orders"},
            {
                "spanID": "2",
                "processID": "order",
                "operationName": "payment POST /payments",
            },
            {
                "spanID": "3",
                "processID": "payment",
                "operationName": "payment /payments",
                "references": [{"refType": "CHILD_OF", "spanID": "2"}],
            },
            {
                "spanID": "4",
                "processID": "order",
                "operationName": "postgresql transaction",
            },
            {
                "spanID": "5",
                "processID": "payment",
                "operationName": "postgresql transaction",
            },
            {"spanID": "6", "processID": "order", "operationName": "redis DELETE"},
            {
                "spanID": "7",
                "processID": "control",
                "operationName": "sqlite incidents",
            },
        ],
    }


def test_graph_and_blast_radius():
    example = trace()
    other = deepcopy(example)
    other["traceID"] = "b" * 32
    graph = dependencies.build_graph([example, example, other])
    assert graph["order"]["payment"]["traces"] == 2
    assert graph.number_of_edges() == 5
    result = dependencies.analyze(graph, "postgresql", [])
    assert result["shared_dependencies"] == {"postgresql": ["order", "payment"]}
    assert result["blast_radius"]["potential_services"] == ["order", "payment"]
    assert result["upstream_hops"] == {"postgresql": 0, "order": 1, "payment": 1}
    assert set(dependencies.analyze(graph, "order", [])["downstream"]) == {
        "payment",
        "postgresql",
        "redis",
    }
    assert dependencies.analyze(graph, "redis", [])["upstream"] == ["order"]


def test_parent_links_and_incomplete_traces():
    example = trace()
    example["spans"][1]["operationName"] = "redacted"
    graph = dependencies.build_graph([example])
    assert graph.has_edge("order", "payment")
    example["spans"][2]["references"][0]["refType"] = "FOLLOWS_FROM"
    graph = dependencies.build_graph([example])
    assert not graph.has_edge("order", "payment")
    assert dependencies.analyze(graph, "payment", [])["upstream"] == []
    assert dependencies.build_graph([{}, None]).number_of_edges() == 0


def test_onsets_and_unrelated_alerts():
    rows = [
        {
            "id": i,
            "service": service,
            "name": "HighLatency",
            "started": f"2027-01-01T00:{minute:02d}:00+00:00",
        }
        for i, service, minute in [
            (1, "order", 2),
            (2, "payment", 1),
            (3, "control", 15),
        ]
    ]
    result = dependencies.analyze(dependencies.build_graph([trace()]), "order", rows, 1)
    earlier, separate = result["alerts"]
    assert earlier["onset_delta_seconds"] == -60 and earlier["shared"] == ["postgresql"]
    assert (
        separate["relation"] == "possibly_unrelated"
        and not separate["within_five_minutes"]
    )
    missing = dependencies.analyze(dependencies.build_graph([]), "order", rows, 1)
    assert all(alert["relation"] == "unknown" for alert in missing["alerts"])


@pytest.mark.anyio
async def test_graph_api(monkeypatch, tmp_path):
    def respond(self, path, **params):
        return httpx.Response(
            200, request=httpx.Request("GET", "http://jaeger"), json={"data": [trace()]}
        )

    monkeypatch.setattr(httpx.Client, "get", respond)
    async with client_for(
        create_app(tmp_path / "incidents", secrets.token_hex(32))
    ) as client:
        response = await client.get("/dependencies?focus=payment")
        assert response.status_code == 200
        assert response.json()["upstream"] == ["order"]
        assert response.json()["trace_count"] == 1
        assert (await client.get("/dependencies?trace_id=secret")).status_code == 422
        assert (await client.get("/dependencies?focus=bad")).status_code == 422
        assert (await client.get("/dependencies?incident_id=1")).status_code == 404

        def offline(*args, **kwargs):
            raise httpx.ConnectError("private diagnostic")

        monkeypatch.setattr(httpx.Client, "get", offline)
        reply = await client.get("/dependencies")
        assert reply.status_code == 503 and "private" not in reply.text
