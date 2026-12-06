"""Manual authenticated build trigger and result report. CSRF protection stays enabled."""
import argparse
import json
import time
from pathlib import Path

import httpx


def main():
    p = argparse.ArgumentParser()
    p.add_argument('--wait', action='store_true')
    p.add_argument('--verify-rollback', action='store_true')
    args = p.parse_args()
    password = dict(line.split('=', 1) for line in Path('.local/jenkins.env').read_text().splitlines())['JENKINS_ADMIN_PASSWORD']
    with httpx.Client(base_url='http://127.0.0.1:18081', auth=('student', password),
                      timeout=15, trust_env=False, follow_redirects=True) as c:
        crumb = c.get('/crumbIssuer/api/json')
        crumb.raise_for_status()
        data = crumb.json()
        c.headers[data['crumbRequestField']] = data['crumb']
        job = c.get('/job/learning-shop/api/json', params={'tree': 'property[parameterDefinitions[name]]'})
        job.raise_for_status()
        parameterized = any(p.get('parameterDefinitions') for p in job.json().get('property', []))
        if args.verify_rollback and not parameterized:
            raise SystemExit('Run the ordinary build once to load Declarative parameters before rollback verification')
        response = c.post('/job/learning-shop/buildWithParameters', data={
            'VERIFY_ROLLBACK': 'true' if args.verify_rollback else 'false'}) if parameterized else c.post('/job/learning-shop/build')
        response.raise_for_status()
        print('Manual authenticated Jenkins build submitted')
        if not args.wait:
            return
        queue_url = response.headers['Location']
        for _ in range(120):
            q = c.get(queue_url.rstrip('/') + '/api/json').json()
            if q.get('cancelled'):
                raise SystemExit('Jenkins queue cancelled')
            if q.get('executable'):
                build_url = q['executable']['url']
                break
            time.sleep(2)
        else:
            raise SystemExit('Build did not obtain an agent; inspect Jenkins queue')
        for _ in range(1200):
            build = c.get(build_url + 'api/json').json()
            if not build['building']:
                result = {k: build[k] for k in ('number', 'result', 'duration', 'url')}
                suffix = '-rollback' if args.verify_rollback else ''
                Path(f'artifacts/jenkins-result{suffix}.json').write_text(json.dumps(result, indent=2))
                Path(f'artifacts/jenkins-console{suffix}.log').write_text(c.get(build_url + 'consoleText').text)
                print(json.dumps(result))
                if args.verify_rollback:
                    rollback = c.get(build_url + 'artifact/artifacts/rollback.json')
                    rollback.raise_for_status()
                    assert build['result'] == 'FAILURE' and rollback.json()['schema_downgraded'] is False
                    assert rollback.json()['status'] == 'application_images_restored'
                    print('Verified intentional Jenkins failure with application-only rollback')
                elif build['result'] != 'SUCCESS':
                    raise SystemExit(1)
                return
            time.sleep(2)
        raise SystemExit('Build wait timed out')


if __name__ == '__main__':
    main()
