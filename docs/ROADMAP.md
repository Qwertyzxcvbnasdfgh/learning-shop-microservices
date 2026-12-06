# Модернизация: обязательный стек

Исторические четыре учебных этапа сохранены в VALIDATION.md/LEARNING.md.
Новая цель пользователя: FastAPI, PostgreSQL, Docker, Jenkins, Minikube, Ansible.

| Этап | Приемка | Текущее состояние |
|---|---|---|
| 1. Аудит/backup | Фактическая среда, backup четырех БД и isolated restore, Compose fallback | Пройдено; старые volumes сохранены |
| 2. Minikube | Node Ready, namespace/RBAC, StatefulSets/PVC, безопасный импорт данных, приложения, E2E | Пройдено: 9 Pods Ready, данные проверены, paid |
| 3. Jenkins | Локальный controller+агент, checkout, tests, pip-audit/Trivy, build/load, Ansible, E2E/rollback | Controller/agent/CSRF проверены; build #1 FAILURE: пустой Git, требуется разрешение на commit |
| 4. Ansible | Container control node, preflight/deploy, повторный запуск без лишних изменений, интеграция Jenkins | Deploy реально выполнен; повтор changed=0; вызов из Jenkinsfile еще не исполнен |
| 5. Финальные проверки | Persistence, Rabbit events, отказ/восстановление, rollback, restart Minikube, отчет | Пройдены отдельно; полный Jenkins SUCCESS и post-hook rollback еще не подтверждены |

Не заменять Minikube другим Kubernetes. Непроверенное не объявлять рабочим.
Нет удаления старых volumes/баз/контейнеров. Schema rollback автоматически запрещен.
