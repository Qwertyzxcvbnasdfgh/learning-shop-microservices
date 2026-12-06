# Учебный интернет-магазин

## Текущая модернизация DevOps (2026-11-18)

Обязательный стек: **FastAPI + PostgreSQL + Docker + Jenkins + Minikube + Ansible**.
Целевой запуск — Minikube, прежний Compose сохранен как fallback.
Фактическая готовность и блокировки: [STATE](docs/STATE.md).
Команды запуска, Jenkins Build Now, Ansible, backup/restore и остановка:
[DevOps runbook](docs/DEVOPS-RUNBOOK.md). Доказательства проверок:
[модернизация](docs/DEVOPS-MIGRATION.md). Наличие Jenkinsfile/YAML не означает
успешный pipeline: проверять записанные результаты реального запуска.

Следующие разделы описывают сохраненный прежний Compose/монолитный вариант.

Изучаем архитектуру от монолита до микросервисов. Среда: Windows, VS Code,
Codex, PowerShell. Файлы проекта остаются в Windows. Docker Desktop может
использовать внутренний WSL2 backend; Ubuntu и Remote WSL не используются.

Реализуется учебный API-магазин: монолит и четыре микросервиса из одной кодовой базы.
Пользователи, каталог, корзина, заказы, имитация оплаты; настоящих платежей нет.

## Быстрый старт — Windows PowerShell

```powershell
py -3.13 -m venv .venv313
.\.venv313\Scripts\python.exe -m pip install -r requirements-dev.txt
.\scripts\init-env.ps1
.\scripts\run-local.ps1
```

В другом терминале:

```powershell
.\.venv313\Scripts\python.exe scripts/e2e.py
.\.venv313\Scripts\python.exe -m pytest -q
```

Монолит: http://127.0.0.1:8000/docs. Остановить сервер: Ctrl+C.
Виртуальное окружение активировать необязательно: используем полный путь к Python.
Не менять глобальную ExecutionPolicy ради запуска скриптов; при блокировке использовать
процессный `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/run-local.ps1`.

## Микросервисы — SQLite + RabbitMQ

```powershell
.\scripts\init-env.ps1
docker compose build users
docker compose up -d --no-build --wait --wait-timeout 180
$env:SHOP_URL = 'http://127.0.0.1:18080'
.\.venv313\Scripts\python.exe scripts/e2e.py
docker compose ps
```

Gateway: http://127.0.0.1:18080. OpenAPI сервисов:
`/schemas/users`, `/schemas/catalog`, `/schemas/orders`, `/schemas/payments`.
Swagger Gateway показывает его собственные маршруты; полные контракты — по этим URL.
Администратор создаёт товары с `X-Admin-Key` из локального .env.
Остальные операции пользователя требуют `Authorization: Bearer <token>`.
E2E сам создаёт тестовые данные и не печатает токены/пароли.

## PostgreSQL — тот же API, отдельные базы и роли

```powershell
.\scripts\init-env.ps1
docker compose stop
docker compose -f compose.yaml -f compose.postgres.yaml up -d --no-build --wait --wait-timeout 180
$env:SHOP_URL = 'http://127.0.0.1:18080'
.\.venv313\Scripts\python.exe scripts/e2e.py
$env:SHOP_POSTGRES = '1'
.\.venv313\Scripts\python.exe scripts/check-failures.py
```

SQLite и PostgreSQL — отдельные учебные наборы данных; автоматического переноса нет.
Каждый сервис при запуске применяет `alembic upgrade head` к своей базе.
Инициализация ролей PostgreSQL выполняется только на новом volume.
Не меняйте уже используемые пароли в .env без отдельной процедуры изменения паролей БД.

## Проверки, нагрузка и мониторинг

```powershell
.\scripts\ci.ps1
# Проверки + сборка + локальный deploy PostgreSQL + E2E:
.\scripts\ci.ps1 -Deploy
$env:SHOP_URL = 'http://127.0.0.1:18080'
.\.venv313\Scripts\python.exe scripts/check-failures.py
New-Item -ItemType Directory -Force artifacts | Out-Null
.\scripts\run-load.ps1
docker compose -f compose.yaml -f compose.postgres.yaml -f compose.monitoring.yaml --profile monitoring up -d --no-build prometheus grafana
```

Prometheus: http://127.0.0.1:9090; Grafana: http://127.0.0.1:3000,
логин `admin`, пароль — локальный ADMIN_KEY. Источник Prometheus настроен автоматически.
Dashboard Learning Shop настраивается автоматически (RPS и p95).
Пример PromQL: `sum(rate(shop_requests_total[1m]))`.
Locust сейчас измеряет чтение каталога и health, не пропускную способность оформления заказов.
Локальный CI выполняет проверки без регистрации, облака и публикаций.

Безопасная остановка с сохранением volumes:

```powershell
docker compose -f compose.yaml -f compose.postgres.yaml -f compose.monitoring.yaml --profile monitoring stop
```

Не использовать `down -v` или очистку Docker без согласования.
В текущей задаче Minikube обязателен: [инструкции](docs/DEVOPS-RUNBOOK.md).

- [План обучения](docs/ROADMAP.md)
- [Состояние и команды](docs/STATE.md)
- [Архитектура](docs/ARCHITECTURE.md)
- [Аудит среды](docs/ENVIRONMENT.md)
- [Учебный разбор](docs/LEARNING.md)
- [Контракты и компромиссы](docs/DECISIONS.md)
- [Результаты проверок](docs/VALIDATION.md)

Только бесплатные локальные инструменты. Оплата всегда имитируется.
Четыре этапа новой программы разрешены для автономного выполнения.

Қазақша: алдымен ортаны тексереміз, кейін монолиттен микросервистерге өтеміз.
