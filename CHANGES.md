# Локальный кандидат · Local candidate

Номер выпуска не назначен. Ревизия поставки записана в REVISION. Редакция каталога 0.2 и идентификаторы сохранены. Лицензия Apache-2.0. Инструкции по [установке, обновлению и удалению](docs/start.md).

## Изменения

- При пересечении наборов входов сверяйте общую правку до передачи. Пересоберите бэклог из исходных данных, если раньше такая правка получила несколько допусков.
- Check shared changes across overlapping input sets before handoff. Rebuild the backlog from the original data if the same change was previously approved twice.

- При повторной приёмке сверяйте правку также по другим правилам. Совместимый audit и program приостанавливают выводы при несогласованных признаках и окнах.

- Для максимально глубокого аудита выберите Exhaustive. Продолжайте сохранённую очередь в пределах полномочий. Сверьте [окна событий](docs/program.md), в том числе при поздних требованиях.
- [Передача](docs/backlog.md) учитывает одну правку с разными проверками. Спорное улучшение из старого отчёта требует повторного экспорта и сверки. В [Drift](docs/drift.md) пробел рядом с опровержением на прежней ревизии не восстанавливает основание для сравнения.

- При неоднозначном входе сверьте исходную карту до переноса решения или подтверждения исправления. После противоречия на той же ревизии [Drift](docs/drift.md) требует нового основания. Поздние обязательства попадают в ведомость Exhaustive даже при неизвестной применимости. Приостановленная правка удерживает свой дубль. В Markdown переносы строк внутри полей показаны как `\n`.

- Новое решение владельца по задаче B требует сверки объекта. Запишите `scope` из `ownerScope` только после подтверждения. См. [переход со старых данных](docs/backlog.md). Одинаковая работа по разным правилам удерживается до независимой сверки. Проверьте каждое проявление после объединения.
- [Brief](docs/brief.md) проверяет полный адрес и сохраняет прежнюю причину при позднем обязательстве. Для старого `ref` повторите экспорт и выберите новую ссылку после сверки компонента и основания. Перепроверьте условия и все зарегистрированные цели [обязательств](docs/expected.md).

- [Brief](docs/brief.md) связывает причины, предложения и проверенные задачи. Новые экспорты включают авторские черновики в causeIndex. Храните их приватно. Старые заметки читаются, связь по совпадению номера не устанавливается. Для истории добавьте --previous. Независимые ответы и решения владельца по-прежнему нужны отдельно.
- Для [обязательных проверок](docs/expected.md) есть program --mandates. Перед завершением сверьте регламенты и поздние требования. Сохраняйте прежние сессии с их версией поставки. Старые результаты не подтверждают дополнительное покрытие.

- Исправлены пакетный ввод `program --solo`, импорт индекса со счётчиком скрытых имён и фильтрация имён в истории. Сопоставление строк в цепочках и `locate` следует адресам Git по LF. Старые курсоры поиска отклоняются. Храните исходный комплект рядом с незавершённым сеансом. Для повторной проверки скрытых путей и адресов начните с новой карты. Не передавайте прежние отчёты без проверки имён файлов.

- [Quick](docs/quick.md) остаётся проверкой одного изменения. [Standard](docs/standard.md) начинает с операций и 17 направлений. Для отдельного запроса есть [12 факторов](docs/factors.md).
- В новом Exhaustive проверяйте [план по объектам](docs/expected.md) до запуска. При работе без делегирования доступны групповые ответы --solo. Адреса и решение по каждому объекту сохраняются в экспорте. Очередь и результат проверки различаются.
- [Brief](docs/brief.md) оформляет наблюдения инженера в JSON, Markdown и автономный HTML. [Drift](docs/drift.md) сравнивает обязательства, включая выполненные без задач.
- Карта исключает потенциально чувствительные имена и метки. Счётчик redacted требует уточнить границы доступной выборки.

## Примеры запросов

| Режим | Запрос | Пример данных |
|---|---|---|
| Quick | Сравни этот PR с указанной базой. Что сломается у вызывающей стороны? | [Изменение](tests/fixtures/dispatch/change.diff) |
| Standard | Проведи аудит проекта. Что сохранить и какие первые задачи обоснованы? | [Записи инженера](examples/brief.json) |
| Exhaustive | Выполни всю доступную программу. Покажи проверки объектов, сценарии отказа, неизвестное и остаток. | [Карта](examples/exhaustive.json) |
| Drift | Какие обязательства выполняются по-прежнему и что нужно подтвердить заново? | [Раньше](examples/drift-before.json) и [теперь](examples/drift-after.json) |

Для учебной карты без репозитория проверьте первую волну и паузу в новой временной папке. Пример не содержит готовых ответов. Для реального Git-снимка добавьте --repo в preview и старт. Продолжайте по [программе](docs/program.md).

```sh
out=$(mktemp -d) || exit 1
python3 praxislint.py program --mode exhaustive --preview < examples/exhaustive.json > "$out/plan.json"
python3 praxislint.py program --mode exhaustive < examples/exhaustive.json > "$out/state.json"
python3 praxislint.py program --pause < "$out/state.json" > "$out/paused.json"
python3 praxislint.py program --export < "$out/paused.json" > "$out/partial.json"
```

## Ограничения

Это локальный инструмент статической проверки. Инженер отвечает за смысл свидетельств, сопоставление обязательств и проверку адресов. Карта подсказывает возможные входы. Регистрации времени исполнения, внешние системы и отфильтрованные данные требуют отдельной проверки. Фильтры не гарантируют обезличивания. Обрабатывайте только разрешённый снимок, проверяйте данные перед передачей. Без независимой сверки предложения нельзя автоматически передавать как утверждённые задачи. Ни статус завершения, ни число строк не гарантируют выявления всех дефектов.

Сохраняйте старый комплект и входные файлы. Не объединяйте сеансы разных версий. Запускайте новый аудит при смене ревизии, карты или политики. Экспорт Exhaustive без expected требует прежнего комплекта. Drift использует хеш всего каталога и требует сверки при его изменении. Переименование объекта или пропажа источника требуют проверки человеком.

Для запуска нужен синтаксис Python 3.10+, для чтения снимка нужен Git с --no-lazy-fetch. Испытания ограничены локальной средой macOS. Поддержка всех версий Python, ОС, оболочек, средств установки и автоматического запуска агентами не установлена. Сборка из доверенного Git-репозитория командой `python3 release.py /path/to/new-directory` берёт только последний локальный коммит, игнорирует незакоммиченные правки и создаёт два архива с SHA256SUMS.

## English

Choose Exhaustive for the deepest possible audit. Continue across batches within authorized limits. Check conflicting event windows, including late obligations. Review the same proposed edit once and keep all its acceptance checks. Re-export old sessions to resolve disputed improvements. Rebuild Drift from the original reports when conflicting evidence and gaps coexist on the reference revision.

Resolve ambiguous inputs before carrying decisions or accepting repairs. Drift needs a fresh baseline after conflicting results for the same revision. Exhaustive tracks late obligations even when applicability is uncertain. A suspended remedy also holds its duplicate. Markdown shows line breaks within fields as `\n`.

Re-export old program states on copies. Verify the component, contract and full source address before choosing a new task reference. A late obligation can suspend an observation while preserving its history. Identical work across rules requires independent review. For new owner decisions on B items, record `scope` from the reviewed item's `ownerScope` only after explicit approval. Check `lane`, `reviewReasons` and `readyForHandoff` before using the result.

The local correction fixes solo packet input, redacted evidence imports and path filtering in history. Trace addresses and search use Git line numbers. Restart searches with a new cursor. Retain the original kit with its sessions. Regenerate maps before reassessing filtered paths or addresses, and check earlier reports for sensitive filenames before sharing.

Use the [English start](docs/start.md#english) for installation, updates and requests. This local candidate keeps catalog edition 0.2. Find its commit in REVISION. Quick reviews one change. Standard covers significant operations and 17 areas. Exhaustive tracks expected checks by object. Brief renders your observations, and Drift compares prior commitments including positive evidence.

Catalog text, advanced protocols and some CLI output remain in Russian. Static discovery can miss inputs. Filters cannot guarantee redaction. Keep reports private and verify addresses, exclusions, prior identities and task proposals independently. Retain the old kit for earlier sessions. Reassess after changes to project, map or policy. Local tests do not establish support for other platforms, runtimes or agent integrations.
