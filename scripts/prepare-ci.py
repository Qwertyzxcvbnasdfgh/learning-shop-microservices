"""Operator bootstrap: export committed source and issue namespace-scoped credentials."""
import base64
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess

ROOT = Path(__file__).resolve().parents[1]


def command(*args):
    env = os.environ.copy()
    if args[0] == 'git':
        # The initial .git was created by the sandbox account; trust only these
        # exact local paths for this process and its upload-pack child.
        trusted = [ROOT, ROOT / '.git', ROOT / '.local/git/learning-shop.git']
        env['GIT_CONFIG_COUNT'] = str(len(trusted))
        for index, path in enumerate(trusted):
            env[f'GIT_CONFIG_KEY_{index}'] = 'safe.directory'
            env[f'GIT_CONFIG_VALUE_{index}'] = path.as_posix()
    return subprocess.check_output(args, cwd=ROOT, env=env).decode().strip()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--controller-only', action='store_true')
    parser.add_argument('--credentials-only', action='store_true')
    parser.add_argument('--diagnose-empty-git', action='store_true')
    args = parser.parse_args()
    local = ROOT / '.local'
    ci = local / 'ci'
    ci.mkdir(parents=True, exist_ok=True)
    (local / 'jenkins-shared').mkdir(exist_ok=True)
    env = dict(line.split('=', 1) for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines() if '=' in line and not line.startswith('#'))
    (ci / 'runtime.env').write_text('ADMIN_KEY=' + env['ADMIN_KEY'] + '\n')
    jenkins_env = local / 'jenkins.env'
    if not jenkins_env.exists():
        jenkins_env.write_text('JENKINS_ADMIN_PASSWORD=' + secrets.token_urlsafe(32) + '\n')
    node_info = json.loads(command('docker', 'inspect', 'learning-shop-minikube'))
    networks = list(node_info[0]['NetworkSettings']['Networks'])
    if len(networks) != 1:
        raise RuntimeError('Expected one Minikube network')
    existing_env = [line for line in jenkins_env.read_text().splitlines() if not line.startswith('MINIKUBE_NETWORK=')]
    jenkins_env.write_text('\n'.join(existing_env) + '\nMINIKUBE_NETWORK=' + networks[0] + '\n')
    if args.controller_only:
        print('Controller configuration prepared; agent checkout/deployment is not bootstrapped')
        return
    if not args.credentials_only:
        head = subprocess.run(['git', '-c', f'safe.directory={ROOT.as_posix()}', 'rev-parse', '--verify', 'HEAD'],
                              cwd=ROOT, capture_output=True)
        if head.returncode and not args.diagnose_empty_git:
            raise RuntimeError('Git has no commit; checkout blocked. Local commit requires user permission.')
        source = local / 'git/learning-shop.git'
        source.parent.mkdir(exist_ok=True)
        if source.exists() and head.returncode == 0:
            command('git', '-C', str(source), 'fetch', str(ROOT), 'main:main')
        elif not source.exists():
            command('git', 'clone', '--bare', '--no-hardlinks', str(ROOT), str(source))
    admin = json.loads(command('kubectl', 'config', 'view', '--flatten', '--raw', '-o', 'json'))
    cluster = dict(admin['clusters'][0]['cluster'])
    cluster['server'] = 'https://learning-shop-minikube:8443'
    token = command('kubectl', '-n', 'learning-shop', 'create', 'token', 'jenkins-deployer', '--duration=8h')
    kubeconfig = dict(apiVersion='v1', kind='Config', clusters=[dict(name='shop', cluster=cluster)],
                      users=[dict(name='deployer', user={'token': token})], contexts=[dict(name='shop', context={
                          'cluster': 'shop', 'user': 'deployer', 'namespace': 'learning-shop'})], **{'current-context': 'shop'})
    (ci / 'kubeconfig').write_text(json.dumps(kubeconfig))
    print('Prepared 8h namespace token; no admin cluster credentials exposed to Jenkins')
    if not args.credentials_only:
        print('Committed Git source exported' if head.returncode == 0 else
              'DIAGNOSTIC: actual empty repository exported; Jenkins checkout must fail until a commit is approved')


if __name__ == '__main__':
    main()
