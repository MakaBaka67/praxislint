# Обязательные проверки и охват объектов

## Ведомость регламентов / Mandatory checks

В начале [программы](program.md) сопоставь карту с документацией, вложенными AGENTS.md, CI и регламентами. Для каждого объекта выпиши применимые предписания. Проверь, куда ведут ссылки и вызываемые сценарии. Отдельно сверь критические профили и входы. В Quick ограничься изменением и прямыми последствиями без ведомости.

При preview и старте добавь к остальным параметрам `--mandates "$out/initial.json"`. Укажи настоящую ревизию, уникальные ID в пределах аудита, относительные адреса файл:строка, конкретный объект и команду или текст предписания. Без известных требований начни с пустого items. Пример initial.json

```json
{"revision":"replace","items":[{"id":"M1","source":"GUIDE.md:8","target":"Импорт","command":"verify parcel"}]}
```

Если при старте без файла в индексе `--evidence` или в Exhaustive с `--repo` есть кандидаты среди документов, инструкций или CI, программа откроет пустую ведомость для сверки. Имя файла само по себе не доказывает обязательность проверки. В Exhaustive с `--repo` адрес должен попасть в индекс строк. Для дополнительных источников используй `--support` при старте.

Перед отчётом сверь карту и все ответы с источниками заново. В final.json скопируй ревизию, seal последнего сеанса и все строки mandates.items. Сохрани id, source, target и command, добавь поздние предписания с новыми ID. В review объясни, что сверено, включая основания пустой ведомости. Для промежуточной записи можно опустить review.

```json
{
  "revision":"replace", "seal":"replace",
  "review":"Сверены GUIDE.md и CI для импорта. При чтении обработчика найдена вложенная инструкция об экспорте.",
  "items":[
    {"id":"M1","source":"GUIDE.md:8","target":"Импорт","command":"verify parcel",
     "status":"UNKNOWN","goals":["Сверить размер","Проверить формат записей"],
     "stop":"При несовпадении размера до разбора записей не доходит",
     "static":"verify.py:12 возвращает ошибку размера сразу, строка 15 возвращает код проверки формата",
     "result":"Обе цели есть в коде. Итог прогона на проверяемой ревизии неизвестен",
     "external":"Запросить журнал CI с результатом каждого этапа для этой ревизии"},
    {"id":"M2","source":"jobs/AGENTS.md:4","target":"Экспорт","command":"Сверить итог выгрузки",
     "status":"N/A","result":"Предписание касается только выгрузки, в согласованной выборке один импорт"}
  ]
}
```

Выполни отдельный вызов на последнем сеансе. Если был подключён проект, добавь прежний `--project` в обе команды. Сохрани исходный сеанс и проверь код выхода до следующего шага.

```sh
python3 -I scripts/runner.py program --revision "$revision" --expect-map "$out/map.json" \
  --mandates "$out/final.json" < "$out/state.json" > "$out/reviewed.json"
python3 -I scripts/runner.py program --revision "$revision" --expect-map "$out/map.json" \
  --export < "$out/reviewed.json" > "$out/export.json"
```

| status | Поля сверх исходных четырёх |
|---|---|
| UNSTARTED | Нет. Значение по умолчанию до начала работы |
| SKIPPED | В result поясни пропуск доступной работы и как её продолжить |
| N/A | В result обоснуй исключение для этого объекта |
| UNKNOWN | Как в M1. Укажи все известные цели, остановки и границы статического разбора, даже если недоступна сама реализация. В external назови недостающее свидетельство |
| CHECKED | Как в M1 без external. Свидетельств достаточно для вывода в result. Возможен доказанный дефект |

В `mandates` экспорта origin различает initial и late. После новых ответов, изменения карты сценариев или привязок гарантий повтори сверку. Пока reviewed=false либо open>0 (UNSTARTED и SKIPPED), завершение заблокировано. При uncertain>0 (UNKNOWN) предельный итог — COMPLETE_WITH_GAPS. Пауза сохраняет PAUSED. CLI проверяет форму и сохранность связей. Полноту списка, смысл разбора и фактический исход проверяет инженер. Не запускай код проекта. Ведомость не выдаёт вердиктов каталога, не заменяет сверку критических путей и не создаёт задач. Доказанные нарушения оформи по [протоколу](audit.md). Старые сеансы без ведомости не подтверждают этот охват.

**English.** Outside Quick, use `--mandates` at preview and startup with the initial JSON above. Use a relative file:line, object and instruction per ID. Reconcile all requirements from docs, nested instructions, CI and policy against the map and later evidence. Copy all items into the final file, add new IDs, use the latest seal and describe your review even for an empty list. Run both commands above with the original project if present. After new evidence repeat the review. UNSTARTED and SKIPPED block completion. Give a reason in result for SKIPPED or N/A. For CHECKED supply goals, stop conditions, static analysis and result, including each step and its effect on the caller. For UNKNOWN add the missing external evidence in external. Never infer execution from reading code. Verify completeness and critical profiles independently.

## Exhaustive по объектам

В [программе](program.md) начни с карты. Проверь её вторым способом, например от опубликованных команд, потребителей и запускаемых процессов к обработчикам. Добавь пропущенные операции, раздели компоненты с разными контрактами. Зафиксируй событие и его источник на той операции, где оно произошло. Если доступна только текущая версия, оставь окно открытым. Нулевое число найденных записей не доказывает отсутствия события.

До preview задай при необходимости в корне карты имена объектов. Например,

```json
{"targets":{"system":["orders"],"deployment":["api-prod","worker-prod"],"process":["release","agent"],"change":["PR-7","PR-8"],"component":["shared-client"]}}
```

Для repository, system, deployment, process и change умолчание — один объект с именем масштаба. Укажи все независимые объекты вместо умолчания, включая разные события, если они требуют отдельных решений. Для component список дополняет компоненты карты. Для operation используются ключи путей из карты. Общее свидетельство допустимо лишь при подтверждённой общей границе. Не объединяй установки с разными настройками. Если истории нет, всё равно оставь change и укажи неизвестное.

1. Проверь `program --mode exhaustive --preview` с теми же параметрами, что и для старта. Для локального снимка подключи `--repo`. Для сквозных сценариев подготовь [flows](flows.md). В expected.objects у каждой пары объект × ID есть уровень и состояние. Первый масштаб в scopes задаёт базовую единицу. К пути добавлены также прямые обязательства, применимые MUST и SHOULD других разрешённых масштабов и совпавшие события change. Число пар не равно размеру каталога. Отдельно сверь 150 product, 18 change, 10 agent и 3 maturity в byKind экспорта.
2. В practice заполняй subjects на точные имена из targets по своему направлению. В trace указывай paths и проверяй операции до эффекта, в том числе отказ, повтор и восстановление. Для каждой существенной гарантии проследи решение получателя. Для общего пути проверь условия каждого входа. Расхождение с локальным контрактом можно указать через project/ по [протоколу ответа](audit.md).
3. В экспорте сверяй expected.counts и expected.open. SKIPPED означает отсутствие проверки на этом объекте. N/A требует основания, UNKNOWN — конкретного следующего шага, PARTIAL — описания границы проверки. PASS и FAIL требуют источника. Поле refs связывает результат с checks. При нескольких наблюдениях смотри каждое. Счётчик open относится только к неначатым парам. Очередь, пробелы, независимая сверка, работа по сценариям и неподтверждённые входы проверяются отдельно.
4. Непроверенные пары получают адресную попытку в follow-up. Если закончился ресурс, сохрани сессию с --pause. Работай с копией, сверяй карту, проект и ревизию. Используй --resume и при необходимости --extend в пределах согласованных полномочий. Если изменилась карта, версия движка, политика или снимок, начни заново. Старые сеансы без expected открывай прежним комплектом, они не подтверждают этот охват.
5. Если есть доступная работа, сохрани PAUSED либо INCOMPLETE. Если остались только внешние вопросы, укажи COMPLETE_WITH_GAPS при исчерпанной программе. Критическая неопределённость исключает безусловный вывод. Без независимого перечня входов доля покрытия проекта неизвестна даже при пустой очереди.

## Один исполнитель / Solo

Выполняй собственные задания по очереди. Для ввода нескольких ответов одной волны можно заменить отдельные --reply на --solo. Внутри replies обычные [ответы](audit.md) с реальными token из jobs. Можно сгруппировать несколько ID с одинаковым проверенным основанием в одном предмете. Явно перечисли ID и объясни общность в shared. Подмена отсутствующей проверки массовым статусом недопустима. Нарушения записывай отдельно. Ниже показан только фрагмент ответа для одного направления.

```json
{"replies":[{"token":"replace","notes":{"ARC":"Нет карты двух границ"},"subjects":[{"scope":"system","target":"system","facts":{},"source":"README.md:4","checks":[{"ids":["ARC-001","ARC-002"],"status":"UNKNOWN","source":"README.md:4","shared":"Описана только команда запуска, без внешних связей и состава процессов","nextCheck":"Сверить договор обмена и схему развертывания"}]}]}],"unavailable":"Нет разрешения на независимую сверку"}
```

Если в задании несколько направлений, нужны notes для всех. Поле unavailable применяется только к независимым заданиям и verify текущей волны. Не выдавай собственное чтение за независимую проверку. Сохрани такие пробелы для дальнейшей сверки через --retry-unavailable. Флаг --solo не заполняет автоматически трассы, сценарии и выводы.

```sh
python3 -I scripts/runner.py program --revision "$revision" --expect-map "$out/map.json" \
  --solo "$out/replies.json" < "$out/state.json" > "$out/next.json"
python3 -I scripts/runner.py program --export < "$out/next.json" > "$out/export.json"
```

При подключённом проекте передай тот же --project вместе с --revision. Сверь код выхода перед заменой файла состояния. Сохрани исходный экспорт и приложи его к [отчёту](brief.md).

For solo work, inspect expected.objects before starting. List all deployment, change and process targets on the map. Keep separate observations per named subject and path. Use --solo with current search replies only. Explain shared evidence for explicitly named IDs. Missing independent work stays unavailable. Resume on the same map, project, kit and revision. Report unstarted checks, unresolved evidence and unknown input coverage separately.
