# Learning Shop — учебный магазин на микросервисах

> **Учебный проект, не production.** Оплата только имитируется; настоящие карты и платежные API не используются. Для локальной работы применяются демонстрационные секреты из .env, не предназначенные для production.

![GitHub Actions](https://github.com/Qwertyzxcvbnasdfgh/learning-shop-microservices/actions/workflows/ci.yml/badge.svg)

Учебный monorepo: FastAPI API Gateway, сервисы Users/Catalog/Orders/Payments, SQLite в Compose-варианте, RabbitMQ с outbox/workers и Prometheus/Grafana. Отдельный сохранённый локальный стенд содержит PostgreSQL, Jenkins, Minikube и Ansible.

## Архитектура локального Compose-варианта

~~~text
Браузер / клиент
       |
       v
Gateway :18080 ---> Users ----> SQLite users
       |           Catalog --> SQLite catalog
       +----------> Orders ---> SQLite orders ----> RabbitMQ <---- payment-relay
       +----------> Payments -> SQLite payments                    |
       |                                                            v
       +------------------------------------------------------ order-consumer

Prometheus :9090 --scrape--> Gateway, Users, Catalog, Orders, Payments
Grafana :3000 --------query--> Prometheus
~~~

## Быстрый запуск Windows PowerShell

Требуются Docker Desktop с работающим Engine и Python 3.13 для локальных тестов/smoke. Единственная команда старта собирает приложение и запускает сайт вместе с мониторингом:

~~~powershell
./scripts/up.ps1
~~~

Если PowerShell блокирует локальный скрипт, запускайте без изменения системной ExecutionPolicy:

~~~powershell
powershell -NoProfile -ExecutionPolicy Bypass -File ./scripts/up.ps1
~~~

Скрипт откажется запускать Compose, если обнаружит работающие контейнеры Minikube/Jenkins либо занятый порт 18080. При первом запуске локально создаётся .env со случайными значениями; файл игнорируется Git. Данные хранятся в Docker volumes.

| Компонент | URL |
|---|---|
| Магазин / Swagger UI | http://127.0.0.1:18080/docs |
| Gateway health | http://127.0.0.1:18080/health |
| Grafana | http://127.0.0.1:3000 (пользователь admin, пароль из локального .env: ADMIN_KEY) |
| Prometheus | http://127.0.0.1:9090 |

Запустить общий smoke (gateway, OpenAPI, покупка до paid, Prometheus targets, Grafana):

~~~powershell
./.venv313/Scripts/python.exe scripts/smoke.py
~~~

Если окружение Python ещё не создано:

~~~powershell
py -3.13 -m venv .venv313
./.venv313/Scripts/python.exe -m pip install -r requirements-ci.txt
~~~

Остановить сервисы без удаления данных:

~~~powershell
docker compose -f compose.yaml -f compose.postgres.yaml -f compose.monitoring.yaml --profile monitoring stop
~~~

Повторно запустить: ./scripts/up.ps1. Не используйте down -v или docker system prune для локальных данных.

### PostgreSQL вместо SQLite (опциональный Compose-вариант)

Стандартный быстрый запуск использует SQLite для меньшей нагрузки. Для учебного запуска с PostgreSQL используйте тот же .env и сохранённые Compose volumes:

~~~powershell
docker compose -f compose.yaml -f compose.postgres.yaml -f compose.monitoring.yaml --profile monitoring up -d --build --wait --wait-timeout 240
~~~

Каждый сервис применяет Alembic при старте. Не переключайте существующие данные между SQLite и PostgreSQL автоматически: это разные наборы данных.

## Тесты и CI

~~~powershell
./.venv313/Scripts/python.exe -m pip check
./.venv313/Scripts/python.exe ci/guard_migrations.py
./.venv313/Scripts/python.exe -m pytest -q
./.venv313/Scripts/python.exe scripts/e2e.py
~~~

GitHub Actions запускается на push и pull_request в main. Он проверяет зависимости (pip check), блокировку неутверждённых миграций, pytest (JUnit сохраняется как artifact), собирает Docker image, создаёт временный .env из .env.example, поднимает приложение и мониторинг, запускает scripts/smoke.py, при ошибке сохраняет диагностику Compose и всегда удаляет CI-стек вместе с его временными volumes. Jenkins, Minikube и Ansible в GitHub Actions не запускаются. Зелёный статус появится только после выполнения workflow на GitHub; локальные проверки не являются подтверждением GitHub Actions.

Перед публикацией замените OWNER/REPO в URL бейджа своим владельцем и названием репозитория.

## Отдельный локальный DevOps-стенд

Jenkinsfile, compose.jenkins.yaml, k8s/ и ansible/ относятся к отдельному стенду и не нужны для Compose quick start или GitHub Actions. По сохранённому состоянию Jenkins Build #1 завершился ошибкой: checkout не нашёл refs/heads/main; успешный полный Jenkins pipeline и rollback pipeline не подтверждены. Ранее документированные проверки Minikube/Ansible — исторические результаты, не доказательство, что стенд запущен сейчас. См. [docs/STATE.md](docs/STATE.md) и [DevOps runbook](docs/DEVOPS-RUNBOOK.md).

Оплату, пользовательские пароли и демонстрационные значения нельзя считать пригодными для реального магазина.

Дополнительные материалы: [архитектура](docs/ARCHITECTURE.md), [контракты и решения](docs/DECISIONS.md), [учебный разбор](docs/LEARNING.md), [план](docs/ROADMAP.md), [состояние](docs/STATE.md), [локальный DevOps runbook](docs/DEVOPS-RUNBOOK.md).
