"""Generate Kubernetes resources; secrets stay ONLY in ignored .local files."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NS = 'learning-shop'
ROLES = ('users', 'catalog', 'orders', 'payments', 'gateway', 'payment-relay', 'order-consumer')


def meta(name):
    return dict(name=name, namespace=NS, labels={'app.kubernetes.io/part-of': NS})


def env(name):
    return [dict(secretRef=dict(name=f'shop-{name}')), dict(configMapRef=dict(name='shop-config'))]


def pod_security(uid=10001):
    return dict(runAsNonRoot=True, runAsUser=uid, runAsGroup=uid, fsGroup=uid,
                seccompProfile=dict(type='RuntimeDefault'))


def container_security(read_only=True):
    return dict(allowPrivilegeEscalation=False, readOnlyRootFilesystem=read_only,
                capabilities=dict(drop=['ALL']))


def applications(image='learning-shop:k8s-secure'):
    resources = []
    for name in ROLES:
        role = {'payment-relay': 'payments', 'order-consumer': 'orders'}.get(name, name)
        worker = name in ('payment-relay', 'order-consumer')
        c = dict(name=name, image=image, imagePullPolicy='IfNotPresent', envFrom=env(role),
                 resources=dict(requests=dict(cpu='25m', memory='64Mi'), limits=dict(cpu='1', memory='192Mi')),
                 securityContext=container_security(), volumeMounts=[dict(name='tmp', mountPath='/tmp')])
        if worker:
            c['command'] = ['python', '-m', 'shop.worker']
            probe = dict(exec={'command': ['python', '-c', "import pathlib,time; assert time.time()-pathlib.Path('/tmp/worker-heartbeat').stat().st_mtime<90"]},
                         periodSeconds=20, timeoutSeconds=10, failureThreshold=3)
            c['livenessProbe'] = {**probe, 'initialDelaySeconds': 60}
            c['readinessProbe'] = probe
        else:
            c['ports'] = [dict(containerPort=8000, name='http')]
            c['startupProbe'] = dict(httpGet=dict(path='/health', port='http'), periodSeconds=5, failureThreshold=36)
            c['livenessProbe'] = dict(httpGet=dict(path='/health', port='http'), periodSeconds=20, timeoutSeconds=5)
            c['readinessProbe'] = dict(httpGet=dict(path='/ready', port='http'), periodSeconds=5, timeoutSeconds=5, failureThreshold=6)
        spec = dict(automountServiceAccountToken=False, securityContext=pod_security(),
                    terminationGracePeriodSeconds=30, containers=[c], volumes=[dict(name='tmp', emptyDir={})])
        if role != 'gateway' and not worker:
            spec['initContainers'] = [dict(name='migrate', image=image, imagePullPolicy='IfNotPresent',
                command=['alembic', 'upgrade', 'head'], envFrom=env(role), securityContext=container_security(),
                resources=dict(requests=dict(cpu='25m', memory='64Mi'), limits=dict(cpu='1', memory='192Mi')),
                volumeMounts=[dict(name='tmp', mountPath='/tmp')])]
        resources.append(dict(apiVersion='apps/v1', kind='Deployment', metadata=meta(name), spec=dict(
            replicas=1, revisionHistoryLimit=3, progressDeadlineSeconds=180,
            strategy=dict(type='RollingUpdate', rollingUpdate=dict(maxSurge=0, maxUnavailable=1)),
            selector=dict(matchLabels={'app': name}), template=dict(metadata=dict(labels={'app': name}), spec=spec))))
    return resources


def storage():
    result = []
    config = {'AUTO_CREATE': '0', 'USERS_URL': 'http://users:8000', 'CATALOG_URL': 'http://catalog:8000',
              'ORDERS_URL': 'http://orders:8000', 'PAYMENTS_URL': 'http://payments:8000'}
    result += [dict(apiVersion='v1', kind='ConfigMap', metadata=meta('shop-config'), data=config),
               dict(apiVersion='v1', kind='ConfigMap', metadata=meta('postgres-init'),
                    data={'01-shop.sql': (ROOT / 'infra/init-databases.sql').read_text(encoding='utf-8')})]
    for name in ('users', 'catalog', 'orders', 'payments', 'gateway', 'postgres', 'rabbit'):
        stateful = name in ('postgres', 'rabbit')
        port = {'postgres': 5432, 'rabbit': 5672}.get(name, 8000)
        spec = dict(selector={'app': name}, ports=[dict(name='tcp', port=port, targetPort=port)])
        if stateful:
            spec['clusterIP'] = 'None'
        result.append(dict(apiVersion='v1', kind='Service', metadata=meta(name), spec=spec))
    for name, image, uid, mount, port in [('postgres', 'postgres:17-alpine', 70, '/var/lib/postgresql/data', 5432),
                                         ('rabbit', 'rabbitmq:4.0-alpine', 100, '/var/lib/rabbitmq', 5672)]:
        c = dict(name=name, image=image, ports=[dict(containerPort=port)], envFrom=[dict(secretRef=dict(name=f'shop-{name}'))],
                 securityContext=container_security(False), resources=dict(requests=dict(cpu='100m', memory='160Mi'),
                 limits=dict(cpu='1', memory='320Mi')), volumeMounts=[dict(name='data', mountPath=mount)])
        spec = dict(automountServiceAccountToken=False, securityContext=pod_security(uid), containers=[c],
                    terminationGracePeriodSeconds=60)
        if name == 'postgres':
            c['args'] = ['-c', 'shared_buffers=32MB', '-c', 'max_connections=40']
            c['env'] = [dict(name='PGDATA', value=mount + '/pgdata')]
            c['volumeMounts'].append(dict(name='init', mountPath='/docker-entrypoint-initdb.d', readOnly=True))
            spec['volumes'] = [dict(name='init', configMap=dict(name='postgres-init'))]
            probe = dict(exec={'command': ['pg_isready', '-U', 'postgres']}, timeoutSeconds=5, periodSeconds=10)
        else:
            c['env'] = [dict(name='RABBITMQ_NODENAME', value='rabbit@rabbit-0'),
                        dict(name='RABBITMQ_SERVER_ADDITIONAL_ERL_ARGS', value='+S 2:2 +A 4')]
            # CLI probes start a separate Erlang VM and caused false restarts under load.
            # Keep lightweight network probes; AMQP authentication/durability are tested separately.
            probe = dict(tcpSocket=dict(port=5672), timeoutSeconds=3, periodSeconds=10)
        c['startupProbe'] = {**probe, 'failureThreshold': 24}
        c['readinessProbe'] = probe
        c['livenessProbe'] = {**probe, 'failureThreshold': 6}
        result.append(dict(apiVersion='apps/v1', kind='StatefulSet', metadata=meta(name), spec=dict(
            replicas=1, serviceName=name, selector=dict(matchLabels={'app': name}),
            template=dict(metadata=dict(labels={'app': name}), spec=spec),
            volumeClaimTemplates=[dict(metadata=dict(name='data'), spec=dict(accessModes=['ReadWriteOnce'],
                resources=dict(requests=dict(storage='2Gi'))))])))
    return result


def bootstrap():
    return [dict(apiVersion='v1', kind='Namespace', metadata=dict(name=NS, labels={
        'pod-security.kubernetes.io/enforce': 'restricted', 'pod-security.kubernetes.io/audit': 'restricted'})),
        dict(apiVersion='v1', kind='ServiceAccount', metadata=meta('jenkins-deployer'), automountServiceAccountToken=False),
        dict(apiVersion='rbac.authorization.k8s.io/v1', kind='Role', metadata=meta('application-deployer'), rules=[
            dict(apiGroups=['apps'], resources=['deployments'], verbs=['get', 'list', 'watch', 'create', 'update', 'patch']),
            dict(apiGroups=['apps'], resources=['replicasets'], verbs=['get', 'list', 'watch']),
            dict(apiGroups=[''], resources=['pods', 'services'], verbs=['get', 'list', 'watch']),
            dict(apiGroups=[''], resources=['pods/log'], verbs=['get']),
            dict(apiGroups=[''], resources=['pods/portforward'], verbs=['create'])]),
        dict(apiVersion='rbac.authorization.k8s.io/v1', kind='RoleBinding', metadata=meta('jenkins-deployer'),
             subjects=[dict(kind='ServiceAccount', name='jenkins-deployer', namespace=NS)],
             roleRef=dict(apiGroup='rbac.authorization.k8s.io', kind='Role', name='application-deployer'))]


def main():
    public = ROOT / 'k8s'
    local = ROOT / '.local/k8s'
    public.mkdir(exist_ok=True)
    local.mkdir(parents=True, exist_ok=True)
    for name, resources in [('bootstrap', bootstrap()), ('storage', storage()), ('application', applications())]:
        (public / f'{name}.json').write_text(json.dumps(dict(apiVersion='v1', kind='List', items=resources), indent=2), encoding='utf-8')
    secrets = dict(line.split('=', 1) for line in (ROOT / '.env').read_text(encoding='utf-8-sig').splitlines()
                   if line and not line.startswith('#') and '=' in line)
    resources = []
    for role in ('users', 'catalog', 'orders', 'payments', 'gateway'):
        data = dict(SERVICE=role, INTERNAL_KEY=secrets['INTERNAL_KEY'])
        if role == 'catalog':
            data['ADMIN_KEY'] = secrets['ADMIN_KEY']
        if role != 'gateway':
            data['DATABASE_URL'] = f"postgresql+psycopg://{role}:{secrets[role.upper()+'_DB_PASSWORD']}@postgres/{role}"
        if role in ('orders', 'payments'):
            data['AMQP_URL'] = f"amqp://shop:{secrets['RABBIT_PASSWORD']}@rabbit:5672/%2F"
        resources.append(dict(apiVersion='v1', kind='Secret', metadata=meta(f'shop-{role}'), type='Opaque', stringData=data))
    pg = {k: v for k, v in secrets.items() if k.endswith('_DB_PASSWORD')}
    pg['POSTGRES_PASSWORD'] = secrets['DB_PASSWORD']
    resources += [dict(apiVersion='v1', kind='Secret', metadata=meta('shop-postgres'), type='Opaque', stringData=pg),
                  dict(apiVersion='v1', kind='Secret', metadata=meta('shop-rabbit'), type='Opaque', stringData={
                      'RABBITMQ_DEFAULT_USER': 'shop', 'RABBITMQ_DEFAULT_PASS': secrets['RABBIT_PASSWORD']})]
    (local / 'secrets.json').write_text(json.dumps(dict(apiVersion='v1', kind='List', items=resources)), encoding='utf-8')
    print('Generated public manifests and ignored local Secrets; values not printed')


if __name__ == '__main__':
    main()
