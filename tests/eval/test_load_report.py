import base64
import json
import sys
from collections import Counter

import httpx
import pytest

from app.core.config import Settings
from eval.load import report


@pytest.mark.parametrize(
    ("timings", "p50", "p95"),
    [
        (Counter(), None, None),
        (Counter({0.25: 1}), 0.25, 0.25),
        (Counter({2.0: 1, 0.1: 10, 0.5: 9}), 0.1, 0.5),
        (Counter({0.2: 96, 10.0: 4}), 0.2, 0.2),
    ],
)
def test_nearest_rank_percentiles(timings, p50, p95):
    assert report.percentile(timings, 0.5) == p50
    assert report.percentile(timings, 0.95) == p95


@pytest.fixture
def report_args(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    traces = tmp_path / "traces.json"
    traces.write_text(
        json.dumps(
            {
                "started_at": "2026-12-18T12:00:00+00:00",
                "finished_at": "2026-12-18T12:00:05+00:00",
                "trace_ids": ["first", "first", "second", "unpriced", "pending"],
            }
        ),
        encoding="utf-8",
    )
    stats = tmp_path / "stats.json"
    stats.write_text(
        json.dumps(
            [
                {"method": "GET", "name": "/health"},
                {
                    "method": "POST",
                    "name": "/ask",
                    "num_requests": 20,
                    "num_failures": 1,
                    "response_times": {"100": 10, "500": 9, "2000": 1},
                },
            ]
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(
        sys, "argv", ["report", "--trace-file", str(traces), "--stats-file", str(stats)]
    )
    return tmp_path / "eval/results/load_2026-12-18.md"


def stub_langfuse(monkeypatch, handler, *, enabled=True):
    settings = Settings(
        _env_file=None,
        langfuse_enabled=enabled,
        langfuse_host="https://langfuse.test",
        langfuse_public_key="test-public",
        langfuse_secret_key="test-secret",
    )
    real_client = httpx.Client
    monkeypatch.setattr(report, "get_settings", lambda: settings)
    monkeypatch.setattr(
        report.httpx,
        "Client",
        lambda **kwargs: real_client(transport=httpx.MockTransport(handler), **kwargs),
    )


def root(trace_id, end):
    return {
        "traceId": trace_id,
        "type": "SPAN",
        "name": "ask",
        "isRootObservation": True,
        "startTime": "2026-12-18T12:00:00Z",
        "endTime": end,
        "totalCost": None,
    }


def test_report_uses_paginated_observations_and_costs_per_trace(report_args, monkeypatch):
    cursors = []

    def handler(request):
        assert request.url.path == "/api/public/v2/observations"
        auth = base64.b64encode(b"test-public:test-secret").decode()
        assert request.headers["Authorization"] == f"Basic {auth}"
        params = request.url.params
        assert params["fields"] == "core,basic,usage"
        assert params["fromStartTime"] == "2026-12-18T11:59:00+00:00"
        assert params["toStartTime"] == "2026-12-18T12:01:05+00:00"
        cursor = params.get("cursor")
        cursors.append(cursor)
        if cursor is None:
            return httpx.Response(
                200,
                json={
                    "data": [
                        root("first", "2026-12-18T12:00:00.500Z"),
                        {"traceId": "first", "type": "GENERATION", "totalCost": 0.003},
                        root("pending", None),
                        root("unrelated", "2026-12-18T12:00:55Z"),
                    ],
                    "meta": {"cursor": "next"},
                },
            )
        return httpx.Response(
            200,
            json={
                "data": [
                    {"traceId": "first", "type": "GENERATION", "totalCost": 0.001},
                    root("second", "2026-12-18T12:00:02Z"),
                    root("unpriced", "2026-12-18T12:00:03Z"),
                    {"traceId": "unpriced", "type": "GENERATION", "totalCost": None},
                ],
                "meta": {"cursor": None},
            },
        )

    stub_langfuse(monkeypatch, handler)
    report.main()

    result = report_args.read_text(encoding="utf-8")
    assert cursors == [None, "next"]
    assert "Traces distintos capturados: 4" in result
    assert "| Langfuse (span ask) | 3 | 2.000 | 3.000 | 0.002000 | 2 |" in result
    assert "Há traces sem latência" in result


@pytest.mark.parametrize(
    ("enabled", "status_code", "expected_status"),
    [
        (False, None, "Langfuse desativado ou sem credenciais"),
        (True, 503, "Falha ao consultar o Langfuse"),
    ],
)
def test_report_falls_back_to_locust_stats(
    report_args, monkeypatch, enabled, status_code, expected_status
):
    def handler(request):
        assert status_code is not None, "The report should skip Langfuse when disabled."
        return httpx.Response(status_code)

    stub_langfuse(monkeypatch, handler, enabled=enabled)
    report.main()

    result = report_args.read_text(encoding="utf-8")
    assert "registradas pelo Locust: 20" in result
    assert "Falhas HTTP ou de resposta: 1" in result
    assert "| Locust (tempo HTTP) | 20 | 0.100 | 0.500 | indisponível | 0 |" in result
    assert expected_status in result
