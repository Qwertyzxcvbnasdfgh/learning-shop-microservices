# Модернизация обязательного DevOps-стека

2026-11-18. Существующие сервисы и Compose сохраняются. Исторические тесты не
считаются текущими проверками. Данные до переноса копируются и восстанавливаются изолированно.

Итог последнего запуска: Minikube Node Ready, 9/9 Pods Ready, Ansible повтор changed=0,
E2E paid, Minikube stop/start сохранил row hashes. pytest 21 passed, pip-audit 0 findings,
Trivy текущего Alpine runtime 0 HIGH/CRITICAL и 0 secret findings. Jenkins controller/
agent/CSRF и ограниченный Docker CLI build/export/import проверены реально.
Jenkins build #1 FAILURE: исходный Git без коммитов; успешного полного pipeline нет.
Первый локальный commit ожидает разрешения по AGENTS; push/публикаций нет.
Последующие записи ниже — история проверок и исправленных проблем.

До: Windows -> Docker Compose -> API/Gateway + PostgreSQL + RabbitMQ/workers.

Цель:
```text
Windows PowerShell -> Minikube (Docker driver)
                     learning-shop namespace
                     API/Gateway + PostgreSQL/RabbitMQ StatefulSets/PVC + workers

Jenkins (Docker, persistent home) -> отдельный агент
  -> checkout/test/pip-audit
  -> ограниченный Docker build API -> scan Trivy -> доставка образа
  -> Ansible (контейнер/control node, namespace RBAC) -> rollout -> E2E
  -> rollback только приложения, без downgrade схемы/удаления PVC
```

Критерии приемки до реализации:
1. Проверены ресурсы и инструменты; сохранен Compose rollback вариант.
2. PostgreSQL backup проверен восстановлением в отдельную БД/volume.
3. Minikube node Ready, все Pods Ready, данные перенесены без потери,
   E2E paid, перезапуск Pod/кластера сохраняет данные.
4. Jenkins запускает реальный pipeline из UI/API с checkout, тестами, двумя
   сканерами, Docker build, Ansible deploy, rollout, E2E и отчетом.
5. Повторный Ansible дает отсутствие ненужных изменений; провал deployment
   восстанавливает предыдущие образы приложения и НЕ откатывает схему.

Исходные ограничения аудита: Windows 11 Home, 15.77 ГиБ RAM, свободно 4.83 ГиБ,
Docker Engine был остановлен; запрошен запуск Docker Desktop. Minikube/Ansible нет,
kubectl 1.36.1 и Java 21 присутствуют. Git main без коммитов: настоящий checkout
требует разрешения создать локальный коммит. Контекст/конфигурации/секреты хранятся
в игнорируемой .local; portable tools — в .tools, без изменения PATH системы.

Прогресс и доказательства дополняются по результатам команд.

## Подтверждено в новом запуске

- Docker Desktop/Engine запущен. Старые workers автоматически возобновились при
  старте Engine по прежней restart policy и затем были остановлены для backup.
- Backup `backups/20261118T105418Z`: pg_dump четырех БД, globals и копии Compose.
  Изолированное восстановление подтвердило SHA-256 содержимого всех таблиц.
  По 5 users/products/orders/payments; исходные volumes сохранены.
- Отдельный restore-container/volume сохранен остановленным; он не является целевой БД.
- Холодный архив RabbitMQ проверен чтением 57 записей архива.
  В исходном RabbitMQ обе очереди orders.payments и orders.dead пусты (0 ready/unacked),
  поэтому необработанных сообщений для переноса в новый PVC нет.
- Minikube v1.39.0 скачан portable в .tools, SHA-256 официального релиза совпал.
- Подготовлены public manifests, локальные Secrets, Ansible playbooks и Jenkinsfile.

## Открытые блокировки

- После Docker/build свободная RAM Windows снижалась до 1.14 ГиБ; Minikube пока
  не запускался, чтобы не выдавать OOM-нестабильность за готовый кластер.
  Предложено освободить память; рабочие программы пользователя не закрываем.
- Git HEAD отсутствует. Запрошено разрешение на локальные коммиты; без него
  настоящий Jenkins checkout блокирован. До ответа коммиты не создаются.
- Повторная проверка: Minikube status host/kubelet/apiserver Running; Node Ready,
  Kubernetes1.36.1, все 8 kube-system Pods Ready, restarts=0, standard StorageClass есть.
  Первая команда start вернула nonzero на ожидании, но реальная готовность затем подтверждена.
- Новые зависимости: FastAPI0.163.2, Starlette1.10.0, Pydantic2.14.3, pytest9.2.0,
  pip26.3. Полный набор: 20 passed; pip check без конфликтов; pip-audit AFTER: 0 findings.
- Ansible preflight после исправления inventory: ok=4, changed=0, failed=0, без warning inventory.
- Новая загрузка Jenkins-образа прервалась сетевым short-read/EOF; повторяется отдельным pull.
- Магазин в Minikube, Jenkins pipeline и rollback пока НЕ подтверждены.
- Новый этап: PostgreSQL/RabbitMQ StatefulSets 1/1 Ready, 0 restarts; два PVC Bound.
  Четыре БД восстановлены в новые PVC; сравнение всех строк с backup совпало.
  Новый образ learning-shop:k8s-bootstrap собран отдельно от Compose fallback.
  Jenkins base image успешно получен повторным pull, сборка plugins продолжается.
- Ansible deploy выполнен: ok=7 changed=1 failed=0; повтор: ok=7 changed=0 failed=0.
  Все девять Pods нового магазина первоначально Ready. E2E в Minikube: заказ
  9d6124b0-c06f-4af0-9963-627caaa26a8b, paid.
- PostgreSQL Pod restart: все row hashes сохранились. RabbitMQ test message
  пережил Pod restart. Catalog scale-to-zero дал 503 и восстановился.
- Намеренно отсутствующий образ Catalog дал failed rollout; image-only rollback
  вернул прежние образы, без downgrade схемы. Это проверка helper, НЕ Jenkins post hook.
- Во время тестов CLI Rabbit liveness давал ложные таймауты >10s и повторно
  перезапускал брокер (не OOM); workers уходили в retry/backoff, один E2E остался
  pending. Probes заменяются TCP AMQP; повторная проверка выполняется.
- Jenkins controller/agent реально работают, controller без socket, агент WebSocket
  connected. Анонимный API закрыт, пароль и CSRF проверены. Реальный build #1:
  FAILURE, checkout exit128: couldn't find remote ref refs/heads/main. Причина —
  исходный Git без коммитов. Без разрешения коммиты не создаются.
- Trivy исходного Debian runtime: HIGH findings (в том числе OS без fixed version)
  и старые vendored packaging libs; secret findings=0. Gate НЕ отключен.
  Официальный Alpine runtime + обновление pip/setuptools/wheel строится и сканируется.
