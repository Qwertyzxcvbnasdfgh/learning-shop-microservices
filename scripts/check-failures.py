"""Explicitly stops/restarts only this project's services; restores them in finally."""
import os
import subprocess
import time

import httpx

from e2e import purchase

base = os.getenv('SHOP_URL', 'http://127.0.0.1:18080')
files = ['-f', 'compose.yaml']
if os.getenv('SHOP_POSTGRES') == '1':
    files += ['-f', 'compose.postgres.yaml']


def compose(*args):
    subprocess.run(['docker', 'compose', *files, *args], check=True)


def wait_ready(path='/products'):
    with httpx.Client(timeout=6, trust_env=False) as c:
        for _ in range(30):
            try:
                if c.get(base + path).status_code == 200:
                    return
            except httpx.TransportError:
                pass
            time.sleep(1)
    raise AssertionError('API did not recover')


def main():
    try:
        compose('stop', 'catalog')
        start = time.monotonic()
        with httpx.Client(timeout=8, trust_env=False) as c:
            assert c.get(base + '/products').status_code == 503
        assert time.monotonic() - start < 8
        print('PASS: catalog unavailable -> bounded 503')
    finally:
        compose('start', 'catalog')
    wait_ready()
    try:
        compose('stop', 'rabbit')
        result, headers = purchase(base, wait=False)
        assert result['status'] == 'pending'
        print('PASS: payment persisted while broker down; order pending')
    finally:
        compose('start', 'rabbit')
    # A bounded worker budget may have expired; explicit restart is an operator recovery action.
    compose('restart', 'payment-relay', 'order-consumer')
    with httpx.Client(timeout=8, trust_env=False) as c:
        for _ in range(90):
            r = c.get(base + '/orders/' + result['order_id'], headers=headers)
            assert r.status_code == 200, r.text
            if r.json()['status'] == 'paid':
                print('PASS: outbox delivered after broker recovery; order paid')
                return
            time.sleep(1)
    raise AssertionError('Outbox recovery timed out')


if __name__ == '__main__':
    main()
