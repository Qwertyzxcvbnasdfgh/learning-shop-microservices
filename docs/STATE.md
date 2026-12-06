# STATE — 2026-11-18

Текущая задача: FastAPI + PostgreSQL + Docker + Jenkins + Minikube + Ansible.
Модернизация НЕ завершена: единственный оставшийся обязательный блок — успешный
полный Jenkins pipeline и проверка его post-failure rollback. Не объявлять SUCCESS.

Проверено сейчас:
- Windows/PowerShell, Python3.13.14, Docker29.8.1, portable Minikube1.39.0 (SHA256 verified).
- Minikube profile learning-shop-minikube, Kubernetes1.36.1/containerd, 2CPU/2048Mi.
  Node Ready, все 9 Pods магазина 1/1 Ready; PostgreSQL/Rabbit StatefulSets и два PVC Bound.
- Целевой образ learning-shop:k8s-secure (официальный Python3.13 Alpine).
  Установщики/ensurepip удалены из runtime, зависимости приложения сохранены.
- Backup backups/20261118T105418Z: четыре БД + globals + Compose snapshots.
  Изолированный restore всех таблиц совпал по SHA256; исходные 7 volumes сохранены.
  Rabbit cold archive проверен; исходные две очереди пусты при переносе.
- Старые 5 users/products/orders/payments перенесены в НОВЫЕ PVC с проверкой всех строк.
- Ansible container control node core2.20.11, collection kubernetes.core6.6.0:
  preflight дважды changed=0; deploy ok=7 changed=1; повтор secure deploy changed=0 failed=0.
- pytest: 21 passed, 1 httpx deprecation warning. pip check OK. pip-audit: 0 findings.
  Trivy secure runtime: 0 HIGH/CRITICAL и 0 secrets; никаких ignore IDs/unfixed/TLS bypass.
- E2E paid до и после Minikube stop/start. Все row hashes БД пережили restart.
  Последний заказ: 8a78e0b5-d2aa-4007-b097-52ee3548773c (paid).
- PostgreSQL Pod restart сохранил все строки; persistent Rabbit test message пережил Pod restart.
  Catalog scale0 ->503->restore; missing-image rollout -> image-only rollback прошел.
- Исправлены ложные Rabbit CLI probe timeouts: TCP AMQP probes; readiness workers
  сбрасывается при disconnect/start; graceful SIGTERM. После cluster restart все Pods Ready,
  рестарты=1 ожидаемы из-за stop/start, не OOM.
- Ограниченный Docker broker: настоящие Docker CLI build/export/Minikube import прошли;
  generic container create / volume delete отклонены. Jenkins/agent БЕЗ socket/admin kubeconfig.
- Jenkins LTS controller и WebSocket agent реально запущены/проверены: анонимный API закрыт,
  пароль и CSRF работают. Build #1 FAILURE: checkout exit128, refs/heads/main отсутствует.

Блокировка:
- Исходный Git main БЕЗ КОММИТОВ. Есть запрос пользователю на разрешение локальных
  коммитов без push, ответ НЕ получен. AGENTS запрещает коммиты без запроса. Не коммитить.
- Empty bare export создан только для диагностики; не считать его успешным checkout.
- После разрешения: прочитать commit skill, проверить/stage только публичные файлы,
  создать локальный commit, prepare-ci.py (без diagnostic flag), запустить Jenkins,
  вручную выполнить ordinary SUCCESS и VERIFY_ROLLBACK test (FAILURE + rollback.json),
  подтвердить E2E/Ready после возврата и обновить этот статус.
- ci/approved-migrations.json фиксирует существующую 0001; новые/измененные migrations
  блокируют CI до отдельного backup/restore и review. Авто downgrade нет.

Сейчас Minikube и Gateway http://127.0.0.1:18080 работают (tunnel PID5908).
Jenkins controller/agent/broker остановлены для RAM; home/work volumes сохранены.
Проверенный Jenkins URL http://127.0.0.1:18081 после запуска, логин student,
пароль в игнорируемой .local/jenkins.env. Мониторинг/Locust выключены.
RAM была 0.28–0.81GiB при нагрузке, после остановки CI/Minikube 4.19GiB;
совместный проверочный запуск не имел OOM. Новые тяжелые компоненты не добавлять.
Sandbox exec helper_unknown_error; терминал агента требует расширенного доступа.

Запуск/остановка/restore: docs/DEVOPS-RUNBOOK.md. Подробные доказательства:
docs/DEVOPS-MIGRATION.md; artifacts/*.json/xml/log (игнорируются Git).
Полезные команды:
```powershell
. ./scripts/minikube-env.ps1
./scripts/start-minikube.ps1
./scripts/gateway-tunnel.ps1
# После разрешенного Git commit:
./.venv313/Scripts/python.exe scripts/prepare-ci.py
docker compose -f compose.jenkins.yaml --env-file .local/jenkins.env up -d --no-build
./.venv313/Scripts/python.exe scripts/jenkins-build.py --wait
./.venv313/Scripts/python.exe scripts/jenkins-build.py --wait --verify-rollback
# Сохранить все данные и остановить:
docker compose -f compose.jenkins.yaml --env-file .local/jenkins.env stop --timeout 30
& $Minikube stop -p $Profile
```

## Текущая задача: GitHub Actions и подготовка публичной публикации — 2026-12-06

Jenkins/Minikube/Ansible и связанные файлы не менялись. Добавлены общий scripts/smoke.py, scripts/up.ps1 с проверками Docker/стендов/порта/памяти, GitHub Actions workflow, monitoring healthchecks, smoke unit tests, README и игнорирование локальных секретов/дампов. E2E и concurrency helper генерируют тестовые пароли в runtime.

Фактически проверено:
- pytest: 23 passed, 1 существующее предупреждение Starlette TestClient/httpx.
- Новый smoke unit-набор: 2 passed; offline smoke получил понятный timeout и exit code 1.
- pip check чист; ci/guard_migrations.py подтвердил checksums.
- Docker Compose merged config валиден; workflow YAML разобран, triggers/permissions/concurrency/cleanup проверены.
- Docker build прошёл: learning-shop:public-ci-check.
- Сканированы 90 файлов рабочего дерева и 129 достижимых Git объектов: совпадений паттернов для приватных ключей, известных provider tokens/JWT, kubeconfig credential fields, static DB credential URLs, дампов БД и literal secrets нет. .env.example содержит только generate-local-value; .env игнорируется.
- Minikube profile learning-shop-minikube отсутствует; запущенных контейнеров магазина/Jenkins/Minikube нет; порт 18080 свободен; Docker Engine 29.8.1 доступен.

Блокировка полного compose-up и реального scripts/smoke.py: свободная RAM замерена 2.06 GiB, scripts/up.ps1 корректно отказался стартовать при пороге 3 GiB. Полный интеграционный smoke и GitHub Actions не выполнялись. Для Compose-прогона освободить RAM до 3 GiB или более; Minikube/Jenkins останавливать не требуется по текущей проверке. На 8080 слушает посторонний процесс, проект его не использует.

Локально созданы два логических коммита: 97c4463 (CI/smoke) и 20bb095 (документация/public hygiene). После них повторный скан охватил 90 tracked files и 129 достижимых Git objects; совпадений нет. Осталось: после освобождения RAM выполнить scripts/up.ps1 и scripts/smoke.py; пользователь создаёт пустой GitHub repo и сам инициирует push после отдельного сообщения push. Зелёный GitHub Actions пока не подтверждён.