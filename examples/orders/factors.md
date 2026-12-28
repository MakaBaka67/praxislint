# Parcel Desk · Twelve-Factor App

**Synthetic assessment / Учебный разбор** · `parcel-1` · [Service](service.txt) · [Delivery](delivery.txt) · [Method](../../docs/factors.md)

The API, relay and reservation worker run as separate processes from one release. The database and broker are backing services. The evidence covers their use, not their internals. No aggregate score.

API, посредник и обработчик резерва запускаются отдельно из одной сборки. Для БД и брокера оценено подключение. Внутреннее устройство этих систем за пределами выборки. Общий балл не выставляется.

| Factor | Evidence | Decision | Вывод |
|---|---|---|---|
| I · Codebase | delivery.txt:2–3 | Keep one revision for all three roles. Check the release record on each rollout. | Сохранить связь трёх ролей с одним коммитом. Сверять запись выпуска при развёртывании. |
| II · Dependencies | delivery.txt:2 | Keep locked dependencies and pinned base. Verify any host tools outside the image. | Сохранить фиксацию зависимостей и базы. Уточнить внешние системные утилиты. |
| III · Config | delivery.txt:4 | Environment settings serve all roles. Check actual secret injection separately. | Настройки всех ролей в окружении. Проверить способ выдачи секретов. |
| IV · Backing services | delivery.txt:4 | Keep replaceable DB and broker addresses. Rehearse switching endpoints. | Адреса заменяемы. Проверить переключение БД и брокера. |
| V · Build, release, run | delivery.txt:2–3 | Promote the same digest with a named configuration revision. Keep that mapping for rollback. | Сохранить связь образа и версии настроек для отката. |
| VI · Processes | delivery.txt:4, service.txt:6–9 | State is external. T1 still needs a durable identity for replay. | Состояние вынесено. Для повтора в T1 нужен устойчивый ключ в БД. |
| VII · Port binding | delivery.txt:4 | API port is configured. Verify the listener. Relay and worker initiate outbound connections only in this map. | Проверить привязку порта API. По карте фоновым ролям входящий порт не нужен. |
| VIII · Concurrency | service.txt:3,7–10 | Roles can run independently. Exercise concurrent duplicate delivery before scaling workers. | До масштабирования обработчиков проверить одновременную доставку дубля. |
| IX · Disposability | delivery.txt:5, service.txt:9 | A graceful drain cannot cover a crash. Verify T1 on abrupt worker exit. Startup time unknown. | Проверить T1 при аварийном завершении. Штатная остановка этот случай не покрывает. Время запуска неизвестно. |
| X · Dev/prod parity | delivery.txt:3 | Stage and production versions align. Request local environment versions before concluding parity. | Версии stage и production совпадают. Про локальную среду данных нет. |
| XI · Logs | delivery.txt:6 | Retain stdout for every role. Extend correlation beyond the API without logging bodies. | Сохранить stdout и передавать ID запроса дальше API без записи тел. |
| XII · Admin processes | delivery.txt:6–7 | Restore uses the release image. Time a one-off run and reconcile outstanding orders. | Восстановление использует образ релиза. Замерить запуск и сверить открытые заказы. |

[The Twelve-Factor App](https://12factor.net/) · [Catalog sources](../../docs/sources.md)
