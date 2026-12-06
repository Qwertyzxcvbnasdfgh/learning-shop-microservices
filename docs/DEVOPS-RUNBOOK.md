# Windows: обязательный стек

Статус: инструкции готовятся и проверяются по STATE.md. Наличие файла не доказывает,
что pipeline или Kubernetes уже работают. Источники остаются в Windows.

## Запуск Minikube и безопасный перенос

```powershell
. ./scripts/minikube-env.ps1
./scripts/start-minikube.ps1
./scripts/bootstrap-k8s.ps1 -Backup backups/20261118T105418Z
docker build -t learning-shop:k8s-secure .
& $Minikube image load -p $Profile learning-shop:k8s-secure
./.venv313/Scripts/python.exe scripts/prepare-ci.py --credentials-only
./scripts/run-ansible.ps1 -Playbook preflight
./scripts/run-ansible.ps1 -Playbook deploy -Image learning-shop:k8s-secure
./scripts/run-ansible.ps1 -Playbook deploy -Image learning-shop:k8s-secure
./scripts/gateway-tunnel.ps1
$env:SHOP_URL = 'http://127.0.0.1:18080'
./.venv313/Scripts/python.exe scripts/e2e.py
```

`bootstrap-k8s` работает только с backup, у которого restore_verified=true.
Импорт проверяет хеш dump и строки всех таблиц; существующие отличающиеся данные
не перезаписываются. Пароли сохраняются из прежнего .env. Docker volumes остаются
нетронутыми: Minikube PVC — НОВОЕ хранилище, а не псевдоним старого Docker volume.
Для исходного RabbitMQ подтверждено отсутствие сообщений ready/unacked; холодный
архив сохранен отдельно. При непустых очередях требуется отдельный перенос/дренирование.

## Jenkins

Требует настоящего локального Git commit. Коммиты создаются только после разрешения.
`prepare-ci.py` экспортирует только committed Git в readonly bare repo для агента;
весь проект с .env, backup и admin kubeconfig в Jenkins не монтируется.

```powershell
. ./scripts/minikube-env.ps1
./.venv313/Scripts/python.exe scripts/prepare-ci.py
docker compose -f compose.jenkins.yaml --env-file .local/jenkins.env build
docker compose -f compose.jenkins.yaml --env-file .local/jenkins.env up -d
```

Открыть http://127.0.0.1:18081, пользователь `student`, пароль из локального
`.local/jenkins.env` (не публиковать). Открыть job learning-shop -> Build with Parameters
(или Build Now до загрузки параметров). Для обычного запуска VERIFY_ROLLBACK=false.
Проверять Console Output и итог SUCCESS, отчеты находятся в artifacts Jenkins build.
Альтернативный ручной запуск через защищенный API с CSRF crumb:

```powershell
./.venv313/Scripts/python.exe scripts/jenkins-build.py --wait
# Только после успешного обычного build: намеренный failed rollout + post-hook rollback
./.venv313/Scripts/python.exe scripts/jenkins-build.py --wait --verify-rollback
```

Агент получает service-account token на 8 часов, только namespace learning-shop;
нет Secrets/StatefulSets/PVC/cluster-admin прав. Истекший token обновляется prepare-ci.
Jenkins controller/agent не получают Docker socket. Его имеет только доверенный
broker: whitelist build/export тегов learning-shop-ci и фиксированный импорт
в Minikube. container create/exec, volume delete, privileged build/network=host
через API запрещены. Broker сам привилегирован относительно Docker: его код —
часть доверенной локальной инфраструктуры, менять его нужно как администратор.

## Проверки надежности

```powershell
. ./scripts/minikube-env.ps1
./.venv313/Scripts/python.exe scripts/verify-k8s.py postgres
./.venv313/Scripts/python.exe scripts/verify-k8s.py rabbit
./.venv313/Scripts/python.exe scripts/verify-k8s.py failure
./.venv313/Scripts/python.exe scripts/verify-k8s.py rollback
```

Запускать после backup и при отсутствии активного deploy. Rollback восстанавливает
только образы приложений, не делает Alembic downgrade. Все probes и security gates
остаются включенными. Исчезнувший/неуспешный scanner означает блокировку pipeline.

## Остановка и повторный запуск

```powershell
docker compose -f compose.jenkins.yaml --env-file .local/jenkins.env stop --timeout 30
. ./scripts/minikube-env.ps1
& $Minikube stop -p $Profile
# После остановки port-forward прекратит работу; PID сохранен в .local/gateway-tunnel.pid.
# Завтра:
./scripts/start-minikube.ps1
./scripts/gateway-tunnel.ps1
```

CI проверяет checksum одобренной миграции (ci/approved-migrations.json). Новая или
измененная миграция блокирует deploy до отдельного backup/restore и согласования.
Просто перегенерировать этот файл в pipeline запрещено.

Не использовать delete cluster, down -v или prune. Jenkins запускать только на время
CI/CD при недостатке RAM. Prometheus/Grafana/Locust в этот стек по умолчанию не входят.

## Восстановление

Старый Compose остается аварийным fallback со СТАРЫМИ данными на момент переноса:
остановить Minikube/туннель/Jenkins и запустить прежнюю команду Compose PostgreSQL.
Новые заказы Kubernetes автоматически обратно в Compose не копируются.
Для восстановления нового Kubernetes PostgreSQL в существующие непустые БД сначала
создать новый backup и отдельный план: import-k8s-data.py намеренно откажется их затирать.
Изолированное восстановление до миграции доказано manifest.json; повторный backup
исходного Compose делается scripts/backup-data.py при остановленных writers.

Қазақша: резервтік көшірме тек қалпына келтіру тексерілгенде сенімді болады.
Rollback қолданба нұсқасын қайтарады; дерекқор схемасын автоматты өзгертпейді.
