import pytest

from app.core import rate_limit, redis_backend
from app.core.config import get_settings
from app.services import analytics_service
from tests.conftest import SAMPLE_DIR, create_workspace, upload_dataset


@pytest.fixture()
def fake_redis(monkeypatch):
    monkeypatch.setattr(get_settings(), "redis_url", "fakeredis://")
    monkeypatch.setattr(redis_backend, "_client", None)
    r = redis_backend.client()
    r.flushall()
    yield r
    r.flushall()
    monkeypatch.setattr(redis_backend, "_client", None)


def test_rate_limit_is_shared_between_workers(fake_redis):
    # Two limiter objects = two worker processes; with Redis they must share one window.
    w1 = rate_limit.RedisRateLimiter(rate_limit.RateLimiter())
    w2 = rate_limit.RedisRateLimiter(rate_limit.RateLimiter())
    results = [(w1 if i % 2 else w2).allow("auth:1.2.3.4", 5)[0] for i in range(7)]
    assert results == [True] * 5 + [False] * 2
    ok, retry = w1.allow("auth:1.2.3.4", 5)
    assert not ok and 1 <= retry <= 61
    assert w2.allow("auth:5.6.7.8", 5)[0]  # other clients unaffected
    assert fake_redis.zcard("iq:rl:auth:1.2.3.4") == 5  # rejected hits are not counted


def test_rate_limit_falls_back_when_redis_is_down(monkeypatch):
    class Down:
        def pipeline(self):
            raise ConnectionError("redis down")

    monkeypatch.setattr(redis_backend, "client", lambda: Down())
    lim = rate_limit.RedisRateLimiter(rate_limit.RateLimiter())
    assert [lim.allow("k", 2)[0] for _ in range(3)] == [True, True, False]


def test_kpi_cache_shared_through_redis(client, user, fake_redis, monkeypatch):
    ws = create_workspace(client, user)
    upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")
    first = client.get(f"/api/v1/workspaces/{ws}/analytics/overview", headers=user["headers"])
    assert first.status_code == 200, first.text
    assert any(k.startswith(b"iq:kpi:") for k in fake_redis.keys())
    # Another worker has an empty in-process cache but must get the same numbers from Redis without recomputing.
    analytics_service._cache.clear()
    calls = []
    real = analytics_service.kpis.sales_kpis
    monkeypatch.setattr(analytics_service.kpis, "sales_kpis", lambda *a, **k: calls.append(1) or real(*a, **k))
    second = client.get(f"/api/v1/workspaces/{ws}/analytics/overview", headers=user["headers"])
    assert second.json() == first.json() and calls == []


def test_kpi_cache_survives_redis_outage(client, user, monkeypatch):
    class Down:
        def get(self, *_):
            raise ConnectionError("redis down")

    ws = create_workspace(client, user)
    upload_dataset(client, user, ws, SAMPLE_DIR / "Sales_Sample_3k.csv", name="Sales")
    monkeypatch.setattr(redis_backend, "client", lambda: Down())
    r = client.get(f"/api/v1/workspaces/{ws}/analytics/overview", headers=user["headers"])
    assert r.status_code == 200 and r.json()["sales"]
