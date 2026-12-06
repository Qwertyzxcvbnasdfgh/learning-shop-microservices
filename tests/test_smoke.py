import pytest

from scripts import smoke


def _target(name, health="up"):
    return {
        "labels": {"job": "shop", "instance": f"{name}:8000"},
        "health": health,
        "lastError": "",
    }


def test_check_targets_requires_every_shop_service_up(monkeypatch):
    names = ["users", "catalog", "orders", "payments", "gateway"]
    response = {"status": "success", "data": {"activeTargets": [_target(name) for name in names]}}
    monkeypatch.setattr(smoke, "expect_status", lambda *args, **kwargs: response)

    assert smoke.check_targets("http://prometheus") == sorted(names)


def test_check_targets_reports_missing_and_down_services(monkeypatch):
    response = {
        "status": "success",
        "data": {"activeTargets": [_target("users"), _target("gateway", "down")]},
    }
    monkeypatch.setattr(smoke, "expect_status", lambda *args, **kwargs: response)

    with pytest.raises(RuntimeError, match="Prometheus shop targets not UP"):
        smoke.check_targets("http://prometheus")
