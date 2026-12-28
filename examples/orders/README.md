# Parcel Desk · One order, two reservations

[English report](report.en.md) · [Отчёт на русском](report.ru.md) · [Twelve-Factor App](factors.md) · [Drift](drift.json)

**Synthetic walkthrough.** This is a prepared sample, with no live service or independent review. The store ordered two units. Its API retried safely, yet the warehouse held four. Follow the [trace](service.txt) across the commit and the broker acknowledgement. Compare [release policy](delivery.txt) with the [next revision](next.txt).

**Учебный пример.** Все данные вымышлены. Магазин заказал две единицы. Повтор HTTP-запроса безопасен, но повторная доставка сообщения удвоила резерв. Сверьте строки 6–10 в [описании сервиса](service.txt), [условия поставки](delivery.txt) и [изменения](next.txt). Аудит в рабочей среде и независимую приёмку не проводили.

```mermaid
flowchart LR
  Store -->|POST| API
  API -->|order + outbox| DB[(PostgreSQL)]
  DB --> Relay --> Queue --> Worker
  Worker -->|reserve| DB
  DB --> Warehouse
  Worker -. ACK after commit .-> Queue
```

| Check | parcel-1 → parcel-2 | Interpretation / Вывод |
|---|---|---|
| DAT-001 | FAIL → PASS | One row survives the replay, B adds its own two units. Повтор A безопасен, отдельный B создаёт свой резерв. |
| API-003 | PASS → PASS | Status stays read-only. Чтение статуса по-прежнему не меняет данные. |
| DEL-002 | PASS → FAIL | A health probe replaced the reservation check. Проверка доступности больше не проверяет резерв. |

The [English](notes.en.json) and [Russian](notes.ru.json) notes describe 17 areas. `SAMPLE` carries no program coverage or approval to forward T1 or T2. The hand-written [before](before.json) and [after](after.json) report fragments independently illustrate three commitments. Drift does not close tasks. Verify T1 against the crash trace and the distinct order. T2 stays open.

Заметки охватывают 17 направлений. Они не подтверждают прохождение программы или допуск к передаче задач. Для Drift отдельно подготовлены два учебных фрагмента отчётов по трём обязательствам. По T1 повторите трассу со сбоем и контрольным заказом. T2 остаётся открытой. Статус Drift сам по себе не закрывает задачу.

## Reproduce / Воспроизведение

From the extracted kit root, run the following commands. Use `ru` instead of `en` for Russian. Open the included `report.en.html` or `report.ru.html` locally. For PowerShell use the redirection pattern in [setup](../../docs/start.md).

Запустите из корня поставки. Замените `en` на `ru` для русского отчёта. HTML уже входит в комплект. Для сохранения вывода выберите новые имена файлов.

```sh
python3 praxislint.py brief --markdown < examples/orders/notes.en.json
python3 praxislint.py brief --html < examples/orders/notes.en.json
python3 praxislint.py drift --project examples/orders/project.json --previous examples/orders/before.json < examples/orders/after.json
```
