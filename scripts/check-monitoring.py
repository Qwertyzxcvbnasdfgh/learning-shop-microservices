import time

import httpx

from e2e import env_file

with httpx.Client(timeout=5, trust_env=False) as c:
    for attempt in range(90):
        try:
            targets = c.get('http://127.0.0.1:9090/api/v1/targets').json()['data']['activeTargets']
            health = c.get('http://127.0.0.1:3000/api/health')
            if len(targets) == 5 and all(t['health'] == 'up' for t in targets) and health.status_code == 200:
                dashboard = c.get('http://127.0.0.1:3000/api/dashboards/uid/learning-shop',
                                  auth=('admin', env_file()['ADMIN_KEY']))
                if dashboard.status_code == 200:
                    assert len(dashboard.json()['dashboard']['panels']) == 2
                    print('PASS: Prometheus 5/5 targets up; Grafana healthy; shop dashboard provisioned')
                    break
        except (httpx.TransportError, KeyError, ValueError):
            pass
        time.sleep(1)
    else:
        raise SystemExit('Monitoring verification timed out')
