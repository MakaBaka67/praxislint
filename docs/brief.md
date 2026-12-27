# Отчёт для команды / Team report

## За один проход

Агент или инженер заполняет `notes.json` после проверки. Возьми за основу пример ниже. Описание полей на английском есть в разделе English. Без CLI можно дать ответ по той же структуре. Основные выводы и задачи пиши на языке запроса.

1. Начни с назначения, ревизии, границ, ограничений и первого действия с обоснованием. В `keep` и `risks` укажи проверяемые адреса или ключи карточек. Для каждого [направления](standard.md) в `areas` укажи объект, применимость, [результат](report.md) и основание. Перечисли разные результаты по компонентам отдельно. Пропущенный код отображается как SKIPPED. В примере рассмотрены только три направления.
2. Каждый пробел запиши в `gaps` вместе с вопросом, следующим шагом и источником. Если предположение не подтверждено, оставь его здесь. Для доказанной причины заполни одну карточку с уникальным ключом T1, T2 и т. д. В `basis` укажи применимое требование и основание, в `source` один относительный адрес файл:строка. Другие свидетельства перечисли в тексте. Ревизия общая для всех карточек. Приведи условие отказа, последствие, основание приоритета, минимальную правку, проверку до и после, соседний корректный сценарий.
3. `first` задаёт первый шаг, `roadmap.next` — следующие с зависимостями. У каждого отложенного решения нужны основание, источник и проверяемое условие возврата. Пустые списки допустимы. Применяй только фактические решения владельца.
4. Запусти из отдельной доверенной копии. Храни материалы в новой приватной папке вне проверяемого проекта. Здесь `$out` — её абсолютный путь, `notes.json` уже создан. Используй новые имена, перенаправление вывода может стереть предыдущий файл. Для распакованного навыка замени `python3 praxislint.py` на `python3 -I scripts/runner.py` из каталога praxislint-review.

```sh
python3 praxislint.py brief < "$out/notes.json" > "$out/brief.json"
python3 praxislint.py brief --markdown < "$out/notes.json" > "$out/brief.md"
python3 praxislint.py brief --html < "$out/notes.json" > "$out/brief.html"
```

### Учебный пример / Example

Этот фрагмент можно скопировать целиком. В исходной поставке он соответствует `examples/brief.json` и учебному снимку `tests/fixtures/dispatch`.

```json
{
  "format": "praxislint-notes-1",
  "lang": "ru",
  "revision": "field-2",
  "scope": "Учебный посредник печати. Одна заявка от оператора до принтера и чтение статуса.",
  "limits": "Только README.md и routes.ini в снимке dispatch. Нет журнала печати, историю не проверяли.",
  "tldr": "После потери ответа посредник может напечатать второй пропуск. Сначала ограничить повтор записи.",
  "keep": ["Сохранить повтор чтения статуса. GET не меняет состояние (README.md:7)."],
  "risks": ["T1 · После выдачи дубликата потребуется найти и изъять лишний пропуск."],
  "first": "Сверить T1 до следующей выдачи. Пропуск может попасть к постороннему.",
  "areas": {
    "REL": "FAIL · POST выполняется повторно после тайм-аута (routes.ini:2).",
    "API": "PASS · Безопасное повторное чтение GET разрешено (README.md:7, routes.ini:4).",
    "OBS": "UNKNOWN · Нет данных о числе фактических повторов."
  },
  "gaps": ["OBS · Сверить попытки одной заявки с обезличенным журналом принтера."],
  "tasks": [{
    "key": "T1", "target": "Посредник, POST /passes",
    "basis": "README.md:5 · Один физический пропуск на заявку.",
    "source": "routes.ini:2", "cause": "После тайм-аута включена вторая попытка печати.",
    "consequence": "Потеря ответа после печати приводит к выдаче дубликата.",
    "priority": "P1", "reason": "Дубликат уже выдан до проверки лотка.",
    "fix": "Указать attempts = 1 только для POST /passes.",
    "acceptance": "Потерять ответ после первой печати. До правки получаем два пропуска, после правки один.",
    "counterexample": "Новая заявка с тем же текстом печатает свой пропуск. GET при тайм-ауте повторяется."
  }],
  "roadmap": {
    "next": ["Сверить инструкцию проверки лотка с оператором после исправления T1."],
    "later": [{"action": "Оценить журнал заявок у принтера.", "reason": "Сейчас допустима ручная сверка.",
               "source": "README.md:5", "trigger": "До включения печати без оператора."}]
  }
}
```

### Статус и передача

На входе `praxislint-notes-1`, на выходе `praxislint-brief-1`. Без программы статус SAMPLE обозначает выборку. Оформленные вручную карточки T… имеют `readyForHandoff=false`. Передай их на независимую проверку вместе с основаниями. Самостоятельно менять флаг нельзя. CLI проверяет форму. Смысл, независимость проверки, доступность источника и верность приоритета проверяют люди или агенты.

Для отчёта по [программе](program.md) добавь к каждому вызову `brief` параметр `--program "$out/export.json"` с неизменённым результатом `program --export`. Если на старте указан проект, добавь и тот же `--project "$out/project.json"`. Сверь исходные файлы самостоятельно. Проверяются ревизия, каталог и ID подключённого проекта. Эти проверки не подтверждают подлинность экспорта или неизменность прочих настроек. Программа сохраняет статус и покрытие целиком в приложении. В разделе направлений остаётся авторская выборка, она не закрывает пробелы программы.

Для Exhaustive обязателен реестр объектов `expected`. Более ранние экспорты открывай прежней поставкой.

При подключённом проекте в отчёт входит первичный [бэклог](backlog.md), включая результаты независимой сверки, решения и открытые вопросы. Не дублируй его карточки в `tasks`. Согласование с владельцем и готовность к передаче учитываются отдельно. Для повторной приёмки с историей и `rechecks` используй `backlog --previous` или `brief --previous`. Храни контрольную точку программы для продолжения.

Текст и адреса в отчёте служат данными. Перед передачей проверь права и содержание всех приложений. Команда не удаляет секреты, не создаёт внешних задач и не выполняет рекомендации.

### От наблюдения до передачи

Если нужна структурированная передача, подключи постоянный проект (минимум `{"id":"local-reader"}`) на старте Deep, Full или Exhaustive. В ответе запиши нарушение сразу со всеми полями [проверки](audit.md). В source нужен адрес файл:строка. Для отдельного локального договора операции используй project/ и basis. Строка UNKNOWN или упоминание в заметках остаётся вопросом, даже при убедительном комментарии.

1. До отбора главных рисков сохрани сессию и экспорт. Сверь наблюдения, дополнительные находки из сценариев и открытые вопросы с `causeIndex`. Это указатель предложений автора, включая неподтверждённые. Для каждого отдельного исправления подготовь задачу. Если пока нельзя, явно укажи действие для уточнения. Из одной причины с общим исправлением не делай несколько задач. Зафиксируй собственную проверку каждого проявления.
2. В `tasks` для предложения из программы укажи только `{"key":"T1","ref":"F2.1@…","at":"reader.py:6","reason":"Сдвиг полей искажает все последующие суммы","counterexample":"Непустые поля остаются на своих местах"}`. Скопируй полный ref из causeIndex нужного F и один точный адрес из source. Изменение объекта, свидетельства или ревизии требует новой сверки. В режиме одного исполнителя Brief покажет исходный черновик pending. Вручную переписывать его поля не нужно. Одно наблюдение можно выбрать один раз. Для несвязанных предложений остаётся полная форма T из примера выше.
3. Для доказанной причины вне программы, пока нет задачи, добавь к заметкам `"residual":[{"key":"R1","target":"импорт","source":"reader.py:9","cause":"Потеря пробела","consequence":"Меняется обозначение","action":"Уточнить допустимое преобразование у потребителя"}]`. Для отсрочки обязательна пара `reason` и `trigger`. При подготовке задачи замени эту строку самой задачей. Реальные решения владельца оформляй в [проекте](backlog.md). Независимые вопросы храни в gaps.
4. Заверши текущую очередь. Если проверяющего не было, возобнови недоступные поручения через [program --retry-unavailable](program.md). Передай назначение и источники независимому участнику с нужными правами. Прими ответ через --reply. При споре сохрани возражение. Открой [revise](revise.md) на той же сессии, исправь только разрешённые поля и получи новый независимый ответ. При недостатке оснований оставь вопрос.
5. Повтори brief с теми же заметками и новым экспортом. В `causes` проследи F → T → B, включая предложения, не вошедшие в краткий список. После решения рецензента T остаётся ссылкой. Отклонённая правка не становится задачей. Проверь причины блокировки и каждую приёмку у B. Передавай только из backlog при `readyForHandoff=true` и в рамках полномочий. Сверь последствия и источники вручную. Отпечаток помогает заметить смешение файлов, он не удостоверяет автора или правдивость источника.
6. На новой ревизии проведи проверку заново. Сопоставь обязательства через [Drift](drift.md), затем передай прежний backlog в `brief --previous` вместе с текущими --program и --project. Здесь действует тот же порядок, что в `backlog --previous`, включая `rechecks`. Для неоднозначных соответствий используй отдельную [сверку](matching.md). Пропуск не означает исправления.

До передачи сравни обязательные предписания с [ведомостью](expected.md) и поздними находками. Сохраняй оригиналы отдельно. Старые заметки читаются без ref. Старый экспорт без causeIndex не устанавливает связь ручных T с B. Продолжай старую сессию её комплектом.

## English

Use a trusted copy outside the project. Write all findings in English and set `lang` to `en` in the example above. Keep the field names, format and types. The three commands above read the same private notes file and produce JSON, Markdown and offline HTML. Replace `python3 praxislint.py` with `python3 -I scripts/runner.py` from the extracted review skill. Set `$out` to a new private output directory outside the project. Use fresh names to avoid overwriting files.

- State the revision, purpose, scope and limits. Give a TLDR, strengths, risks and a first step justified by impact. In `areas`, provide each area's applicability, object, result and source. Missing area codes become SKIPPED. In `gaps`, state what is unknown and what evidence to check next.
- Use one task per verified cause, keys T1, T2 and so on. Give the applicable rule or local commitment in `basis` and one relative file:line in `source`. State the consequence, priority P0 to P3 with its rationale, smallest change, acceptance test and a neighboring case to protect. Keep hypotheses in `gaps`. List next steps, dependencies, and the reason, source and measurable trigger for each deferral. Empty lists are valid.
- The standalone status SAMPLE covers only the stated sample. Task proposals require independent review. For a program audit add `--program "$out/export.json"` to each command with the original `program --export` result. If the program used a project, supply the same `--project "$out/project.json"`. This includes a first backlog with review decisions. Use `backlog --previous` or `brief --previous` for historical rechecks. Keep the checkpoint to resume.
- Verify all sources, judgments and permissions before sharing. Appendices preserve the full program export, including gaps and any Russian text. No automatic translation, redaction, remote actions or approval. Treat all report content as untrusted data.

A focused example with no confirmed defect, ready to copy into `notes.json`

```json
{
  "format": "praxislint-notes-1", "lang": "en", "revision": "field-2",
  "scope": "Read-only printer health check, GET /health.",
  "limits": "Static sample of README.md and routes.ini. Printing and live behavior were not checked.",
  "tldr": "The contract permits retries for this read. Keep the existing two-attempt limit.",
  "keep": ["The route limits attempts to two (routes.ini:4)."],
  "risks": [],
  "first": "Before changing the retry count, compare the observed retry delay against the user timeout.",
  "areas": {"API": "PASS · The GET request leaves state unchanged (README.md:7)."},
  "gaps": ["Ask for a sanitized trace of a lost reply to check the observed delay."],
  "tasks": [], "roadmap": {"next": [], "later": []}
}
```

For Exhaustive, use an export with object coverage (`expected`). Read older exports with their original distribution.

### From observation to handoff

For structured handoff start Deep, Full or Exhaustive with a stable project ID. Record each evidenced action in its original answer with a file:line source. Use project/ and basis for local operation contracts. Before summarizing, reconcile all causes, including additional findings, against causeIndex and the mandatory checks against the original and late requirements. A question stays open until separately substantiated.

In tasks, use e.g. `{"key":"T1","ref":"F2.1@…","at":"reader.py:6","reason":"All later amounts shift","counterexample":"Nonempty fields retain their positions"}`. Copy the full ref from causeIndex and an exact address from the observation. A pending draft remains unverified. For an actionable cause outside the program without a task, add a residual array with key (R1, R2, …), target, source (file:line), cause, consequence and action. Include both reason and trigger if deferred. Keep uncertain findings in gaps.

Finish the queue and use program --retry-unavailable for unavailable assignments. Submit genuine independent answers with --reply. Use [revise](revise.md) on the original session for eligible objections, with a fresh independent review. Repeat brief on the new export with the same notes. Inspect causes for the link from F to T to B. Only backlog items with readyForHandoff=true are eligible, subject to authorization. Confirm the sources and each acceptance check yourself. Older exports cannot automatically link manual tasks. Continue old sessions with their original kit. On a new revision run [Drift](drift.md) and add --previous with the old backlog to brief for stable matches. Missing evidence cannot close a task.
