"""Bounded end-to-end check for the local Compose shop and monitoring stack."""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.request

try:
    from .e2e import purchase
except ImportError:  # direct execution as python scripts/smoke.py
    from e2e import purchase


def get_json(url: str, timeout: float = 3.0) -> tuple[int, object]:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with opener.open(request, timeout=timeout) as response:
        payload = response.read().decode("utf-8")
        try:
            return response.status, json.loads(payload)
        except json.JSONDecodeError:
            return response.status, payload


def wait_for(label: str, check, timeout: float) -> object:
    deadline = time.monotonic() + timeout
    last_error = "not ready yet"
    while time.monotonic() < deadline:
        try:
            result = check()
            if result:
                print(f"[OK] {label}")
                return result
            last_error = "check returned not-ready"
        except Exception as exc:  # startup errors are reported at the deadline
            last_error = f"{type(exc).__name__}: {exc}"
        time.sleep(2)
    raise RuntimeError(f"Timeout waiting for {label} ({timeout:.0f}s); last error: {last_error}")


def expect_status(url: str, expected: int, predicate=lambda _: True):
    status, body = get_json(url)
    if status != expected or not predicate(body):
        raise RuntimeError(f"{url}: expected HTTP {expected} and valid response; got HTTP {status}: {body}")
    return body


def check_targets(prometheus: str):
    body = expect_status(prometheus.rstrip("/") + "/api/v1/targets?state=active", 200,
                         lambda value: isinstance(value, dict) and value.get("status") == "success")
    active = body["data"]["activeTargets"]
    targets = {target.get("labels", {}).get("instance", "").split(":")[0]: target
               for target in active if target.get("labels", {}).get("job") == "shop"}
    expected = {"users", "catalog", "orders", "payments", "gateway"}
    missing = expected - targets.keys()
    down = {name: targets[name].get("lastError", "health=" + targets[name].get("health", "unknown"))
            for name in expected & targets.keys() if targets[name].get("health") != "up"}
    if missing or down:
        raise RuntimeError(f"Prometheus shop targets not UP; missing={sorted(missing)}, down={down}")
    return sorted(expected)


def main() -> int:
    gateway = os.getenv("SHOP_URL", "http://127.0.0.1:18080").rstrip("/")
    prometheus = os.getenv("PROMETHEUS_URL", "http://127.0.0.1:9090").rstrip("/")
    grafana = os.getenv("GRAFANA_URL", "http://127.0.0.1:3000").rstrip("/")
    timeout = float(os.getenv("SMOKE_TIMEOUT", "180"))
    try:
        wait_for("Gateway /health", lambda: expect_status(gateway + "/health", 200,
                 lambda body: isinstance(body, dict) and body.get("status") == "ok"), timeout)
        wait_for("Gateway /docs", lambda: expect_status(gateway + "/docs", 200,
                 lambda body: isinstance(body, str) and "Swagger UI" in body), timeout)
        wait_for("Prometheus /-/ready", lambda: expect_status(prometheus + "/-/ready", 200,
                 lambda body: body == "Prometheus Server is Ready.\n" or body == "Prometheus Server is Ready."), timeout)
        wait_for("Grafana /api/health", lambda: expect_status(grafana + "/api/health", 200,
                 lambda body: isinstance(body, dict) and body.get("database") == "ok"), timeout)
        targets = wait_for("Prometheus shop scrape targets", lambda: check_targets(prometheus), timeout)
        result, _ = purchase(gateway, wait=True)
        if result["status"] != "paid":
            raise RuntimeError(f"Purchase did not reach paid status: {result['status']}")
        print(f"[OK] End-to-end purchase paid (order {result['order_id']})")
        print(f"[OK] Prometheus targets UP: {', '.join(targets)}")
        print("Smoke checks passed.")
        return 0
    except Exception as exc:
        print(f"[FAIL] {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
