# Kubernetes: условный этап

**Исторический документ этапа 0.** В задаче от 2026-11-18 этот план заменен
обязательным Minikube. kind НЕ используется. Актуальные команды:
[DevOps runbook](DEVOPS-RUNBOOK.md), статус: [STATE](STATE.md).

Не запускаем kind параллельно Compose и мониторингу на машине с малой свободной RAM.
Сначала `./scripts/check-kind.ps1`: проверяет свободную память и установленные команды,
ничего не устанавливает. Конфигурация кластера: ../infra/kind.yaml.

Если инструменты уже установлены и ресурсов достаточно, после остановки Compose:

```powershell
kind create cluster --name learning-shop --config infra/kind.yaml
kind load docker-image learning-shop:local --name learning-shop
kubectl cluster-info --context kind-learning-shop
```

Это только создание кластера, НЕ развертывание магазина. Deployment/Service/Secret,
хранилища и миграционные Jobs требуют отдельного проверенного переноса Compose.
Не считать магазин развернутым в Kubernetes без манифестов и E2E.
Удаление кластера и установка системных инструментов без согласования не выполняются.
