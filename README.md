# PraxisLint

**Choose engineering practices by risk. Turn evidence into reviewable tasks.**

Version 0.2 · Apache-2.0 · Python 3.10+ · Russian catalog. [Start in English](docs/start.md#english) · [Начать по-русски](docs/start.md) · [Открыть каталог](catalog.html)

Практики для вашего изменения или проекта. Проверяющий устанавливает факты и последствия. Локальный CLI фиксирует границы, отбирает правила и проверяет форму выводов. Установка модели, подключение к CI и запись в проект для первого ревью не нужны.

| Задача / Goal | Действие / Start |
|---|---|
| Первый PR / Review a PR | [Quick](docs/quick.md) · `python3 praxislint.py quick --repo "$repo" --revision "$revision" --base "$base"` |
| Инструкции команды / Team setup | [Подключение и удаление](docs/start.md) · `$praxislint-init` по явному запросу / by request |
| План, самопроверка, тема / Plan, self-check or topic | [Выбор границ](docs/routing.md) · `$praxislint-review` или ручная проверка / manual review |
| Весь проект / Project review | [Первый отчёт](docs/start.md) · Full для полного отчёта, Exhaustive для исчерпывающего обхода / Full for a full report, Exhaustive for exhaustive coverage |
| Одно поручение / One job | [program --assignment](docs/program.md#assignment) · отдельный JSON для разрешённой сверки / local JSON for an authorized reviewer |

Run `python3 praxislint.py explain ARC-001 --plan < examples/plan.json` for a per-operation decision with fact sources, unresolved conditions and examples. Examples illustrate the rule and never count as evidence.

A documented project promise can make a practice mandatory for one object. [Compare two queue operations](examples/obligations.json) with `python3 praxislint.py explain REL-006 --plan < examples/obligations.json`. The original decision stays visible. [An evidenced path exclusion](docs/audit.md) applies to one path only. It cannot discharge a direct obligation or count as a successful check. Reassess older sessions with the new catalog after changes to DOC-003 and AGT-001. Keep the previous distribution for reading old sessions.

## Как начать за минуту

1. Скачайте [catalog.html](catalog.html) кнопкой Download raw file и откройте локально. Данные встроены, подключение понадобится только для перехода к источникам.
2. Сравните «Локальный скрипт» и «Очистка данных». Размер проекта одинаково мало говорит о риске повторного запуска и о цене удаления. Для двух API с разной поставкой сравните DEL-005.
3. Выберите событие или тип правила. Поиск `fact:http` показывает только условия с этим фактом. «Весь каталог» показывает верхнюю границу каждого правила. В примерах все остальные факты считаются ложными. «Нет данных» оставляет их неизвестными.
4. Измените факт и вернитесь к варианту «Свой пример». Комментарии и решения общие для всех сценариев. Выгрузите JSON до закрытия страницы. Удалите конфиденциальные данные перед передачей. Импорт принимает только совпадающую редакцию, хеш и историю ID.

[Все правила](catalog/rules.tsv) · [Применимость](docs/profile.md) · [Изменения после ревью](docs/review-0.2.md) · [Карта источников и 12 факторов](docs/sources.md) · [Пример задачи](docs/report.md)

## Проверка сценариев отказа

1. На важном проекте попросите «Построй карту бизнес-операций, проверь отказ, повтор и восстановление. Покажи, какие выводы доказаны, что нужно уточнить и где смотреть основания». Сопоставьте [операции и сценарии](docs/flows.md) с контрактами. При нескольких путях к результату команда locate поможет найти другие места чтения и записи. Карта кандидатов сама по себе не доказывает связи.
2. Найдите [регламентные задачи](docs/activity.md) в фиксированном снимке. Проследите остановку, повторный запуск, сохранение и чтение результатов. При противоречиях сопоставьте [гарантии](docs/guarantees.md) и сохраните источники разделения.
3. Сверьте [сбор свидетельств](docs/requests.md). Если факт подтверждён, [уточните требование проекта или исправьте формулировку задачи](docs/revise.md) по поручению revise. Повторите независимую проверку. Начните с краткой сводки по доступным материалам и адресатам. Владелец уточняет только существенные пробелы.
4. Для проверки качества самого инструмента используйте [слепые синтетические примеры](docs/benchmark.md). В серии advanced по четыре файла на каждый случай. Сравнивайте причины и эффекты отдельно от числа замечаний.

## Сравнение на репозиториях

Для [слепого испытания](docs/trials.md) подготовьте Parcel или Folio. Это небольшие локальные приложения с рабочими тестами. В отдельном файле координатора находятся известные дефекты. Два исполнителя самостоятельно выбирают операции. Судья проверяет перемешанные задачи по коду, последствиям и условиям приёмки. Одно новое наблюдение может быть полезно и за пределами контрольного списка.

```sh
out=$(mktemp -d)
python3 -m benchmark.trial prepare parcel "$out/study"
```

Командный вариант в [методике испытаний](docs/trials.md) распределяет общий объём чтения между независимыми исполнителями, оставляет часть на пропуски и сохраняет все замечания до сверки. Для проверки источников в [программе аудита](docs/program.md) добавьте --repo при запуске. Без параметра программа работает только с предоставленной картой и материалами.

Для сравнения свободного чтения и просмотра недостающей стороны передачи результата используйте [эксперимент с переходами](docs/transitions.md).

Для [повторных испытаний](docs/series.md) используйте Harbor. В распоряжении исполнителя локальное приложение с бронированием, API, очередью и отчётами. Команды benchmark.series и benchmark.probes отдельно измеряют обнаружение причин и точность оценки конкретных ситуаций. В серии видны расхождения проверяющих по каждому критерию и доля совместных одобрений среди всех предложений, одобренных хотя бы одним проверяющим.

## Как работает отбор

Агент выясняет назначение операции по коду, контрактам и локальным правилам. Владелец уточняет только существенные пропуски. [Обоснованное исключение пути](docs/audit.md) не закрывает соседние проверки и не засчитывается как успех. Сначала определяют, какая защита нужна. Затем ищут свидетельства, что она работает. Подтверждённое назначение контроллера сохраняет DEL-005 в проверке, даже если сам контроллер остановлен. В полном примере CI без такого обязательства установлены оба признака `gitops=false` и `pull=false`. Второй оставлен для совместимости с 0.1. При неизвестном pull селектор сохраняет неопределённость.

| Область | Когда проверять | Пример |
|---|---|---|
| Продукт · product | В аудите состояния или по затронутому пути | Ограничено ли общее время ожидания партнёра |
| Изменение · change | В заданном окне событий | Обновлены ли связи на карте системы в этом PR |
| Агент · agent | При проверке исполнителя и подключения | Сохранились ли локальные запреты |
| Зрелость · maturity | В отдельном обзоре способов работы | Использует ли команда метрики поставки |

Для ARC-001 подтверждённая внешняя граница даёт SHOULD. Если критичность неизвестна, возможен MUST. При отсутствии сведений о границе оставьте вопрос открытым. Проект может принять часть правил. Сила практики, тяжесть последствия и решение о слиянии определяются отдельно. PraxisLint не выдаёт сертификатов соответствия.

## Запуск из доверенной копии

Deep, Full, Exhaustive · До старта сверьте [карту входов](docs/deep.md) в `program --preview`. Проверьте unconfirmed и mapReview, даже если все файлы доступны.

Deep, Full, Exhaustive · [Review the input map](docs/deep.md) in `program --preview` before starting. Inspect unconfirmed and mapReview even if all files are available.

Для индексированного сеанса сверяйте также `inventoryCheck.mapSources.open` в preview и экспорте. Смысл ссылок и основания исключений проверьте вручную. Передавайте `--repo` при preview и старте. Экспортируйте сохранённый сеанс без этого флага.

For an indexed session, also inspect `inventoryCheck.mapSources.open` in preview and export. Verify meaning and exclusion reasons separately. Pass `--repo` at preview and startup only. Export the saved session without it.

Для отдельной проверки регистрации команд, маршрутов и действий интерфейса доступен [map --registrations](docs/deep.md). Эксперимент читает также HTML и манифесты npm, Composer, расширений VS Code и Python. Для TOML нужен Python 3.11+. Сверяйте каждую команду с обработчиком.

Use [map --registrations](docs/deep.md) for additional hints from HTML, npm, Composer, VS Code and Python package manifests. TOML needs Python 3.11+. Verify each binding. Existing entry IDs stay first.

Python 3.10+ со стандартной библиотекой. Команды выполняются из корня. Команды quick, map, evidence и flows с --repo читают локальный Git-снимок. Для эксперимента benchmark.trial prepare создаёт отдельный локальный репозиторий, а benchmark.window сохраняет приватный снимок для чтения. Агент или человек проверяет факты и свидетельства.

```sh
python3 praxislint.py check
python3 praxislint.py explain ARC-001 --plan < examples/plan.json
echo '{"boundary":true}' | python3 praxislint.py select --area ARC
python3 praxislint.py plan < examples/plan.json
python3 praxislint.py report < examples/report.json
python3 bundle.py
```

[Входные данные и выход CLI](docs/usage.md) · [Только новые замечания](docs/usage.md#только-новые-замечания) · [Как изменить правила и повторить тесты](CONTRIBUTING.md) · [Редакционный стандарт](docs/authoring.md)

Обязательство проекта можно указать [для одного объекта](docs/usage.md). Старые сессии с другим хешем читаются прежней поставкой. Изменились условия DOC-003 и AGT-001. Для разбора одного ID раскройте примеры в каталоге или вызовите [explain](docs/usage.md). Сверьте причины отбора и исключений по [профилю](docs/profile.md).

## Карта операций и глубокий аудит

Попросите навык «Проведи глубокий аудит проекта по PraxisLint и покажи, что осталось проверить». Агент сам строит [карту операций](docs/deep.md), уточняет границы по коду и распределяет проверки по риску. Для небольшого PR достаточно обычного ревью.

Для глубокого аудита навык применяет [program](docs/program.md). Он распределяет все разделы между исполнителями и выделяет отдельный разбор операций. [Масштабы](catalog/scopes.tsv) связывают каждое правило с объектом проверки. Для отдельного обхода входов сохранён [wave](docs/waves.md). Код распределяет операции, проверяет ответы и запоминает остаток. Координатор запускает отдельных исполнителей только с разрешения. Состояние можно сохранить локально и продолжить со следующего ответа. Без делегирования выполняйте основной разбор самостоятельно. Независимые задания оставьте с причиной unavailable. См. [протокол CLI](docs/program.md#протокол) и [передачу задания](docs/program.md#assignment).

Для выбора первой работы и обоснования отсрочек запросите [дорожную карту](docs/roadmap.md). Рекомендации сохраняются отдельно от решений владельца.

Для исчерпывающего обхода попросите «Проведи Exhaustive по доступным материалам. Покажи покрытие, открытые вопросы, задачи и дорожную карту». С локальным снимком используйте [контроль глубины](docs/program.md) через `program --mode exhaustive --repo`. Сценарии зависят от [гарантий операции](docs/flows.md). Сначала проверьте [источники](docs/evidence.md) и предварительную оценку. [Пример проекта](examples/project.json) показывает отложенное решение о Kubernetes. Команда [backlog](docs/backlog.md) создаёт JSON, Markdown или автономный HTML. Публикацию выполняет агент отдельно по поручению владельца.

Для просмотра учебной карты без доступа к чужому проекту выполните в доверенной копии.

```sh
out=$(mktemp -d)
python3 praxislint.py coverage --html < examples/deep.json > "$out/demo.html"
echo "$out/demo.html"
```

Откройте локальный HTML. Раскройте операцию print и сравните три пути одной проверки. Для реального проекта используйте [команды map и coverage](docs/usage.md#карта-и-покрытие). Сохраняйте данные карты вне публичного репозитория.

[Граница движка и агента, форматы и переносимость](docs/runtime.md)

Use [chains](docs/flows.md) to group confirmed operations by shared stages and outcomes. With a measured reading budget, replay receipts to assign unused reads to unfinished operations. Reading progress is separate from audit coverage. Use [program --revisit-scenarios](docs/program.md) to resume standalone questions in a finished Exhaustive queue while keeping prior evidence.

At a handoff or when retrying a side effect, compare the actual effect, the signal the consumer sees and the next action it can safely take. Look for a single signal that can hide outcomes requiring different actions. Check safeguards on both sides before reporting a defect. See the [worked example](docs/flows.md).

For indexed Exhaustive reviews inspect [operation sources](docs/flows.md) before starting and after export. Unresolved references prevent an unconditional COMPLETE. Re-export earlier checkpoints with the same trusted version used for backlog generation.

## Advanced workflows

Version 0.2 · Apache-2.0 · Russian catalog and guides. Open [catalog.html](catalog.html) locally or run the Python examples above. Two optional agent skills use the same rules. The optional map command reads a local Git commit. For a separate draft, [map --registrations](docs/deep.md) adds tentative CLI, HTTP and browser registrations, including HTML downloads. Coverage tracks each entry, path and rule. The wave command allocates disjoint review jobs, validates responses and reserves an independent check for high-priority findings. Use audit for cross-project practices, scoped evidence gaps, operation traces and independent review of recommendations. The program command adds resumable audits, evidence discovery and local JSON, Markdown and HTML handoff. The program can check contract availability at a local commit, rotate components and revisit undecided operations. Use the repository trials to compare discovery and task quality under matched reading limits. The [series command](docs/series.md) compares repeated solo and grouped audits with blind rechecks. Inspect agreement on the same observations before reconciling disagreements. The optional [handoff reading experiment](docs/transitions.md) records which endpoints a reviewer actually received. Harbor adds executable regression cases and negative controls. Use [locate](docs/flows.md) to list candidate lines across a local commit, one match per file per round. Confirm shared behavior at each site before reporting it. Use flows to connect inputs to observable business outcomes, background jobs and the data lifecycle. Compare guarantees by stage and condition before resolving conflicting checks. Use requests to group missing evidence, and the blind benchmark to measure review quality. Exhaustive with a local Git commit tracks evidence from entry through recovery, revisits missing stages and reports measured usage when available. Reviewers can record evidenced promises in any language. Exhaustive turns them into failure scenarios, asks for counterexamples and can expand a frozen map in a separate draft. Project-specific contracts can be reviewed without a catalog ID. A bounded follow-up targets unreviewed entries, missing evidence and unresolved facts. Use [revise](docs/revise.md) to amend a disputed local contract or revise only the rejected fix or acceptance criteria. Require a fresh independent review before handoff. The [backlog](docs/backlog.md) links blocked tasks to specific questions and other evidence. A reviewer can confirm a shared fix against a pinned group of findings. Use the [roadmap](docs/roadmap.md) to propose priorities, dependencies and measurable triggers separately from owner decisions. Track verified fixes and recurrences separately. The CLI makes no model calls. Reviewers remain responsible for scope and findings.

## Навыки для команды

После сборки распакуйте `praxislint-skills.zip` во временную папку. Сверьте содержимое. Для Codex поместите нужные каталоги целиком в `.agents/skills/` целевого проекта через обычное ревью. В исходной папке skills отсутствуют генерируемые справочники. Каждый навык в ZIP автономен. Для проверки самого репозитория берите инструкции и исполняемый комплект из отдельной доверенной копии вне проекта. Содержимое PR не определяет процедуру ревью.

- `$praxislint-init` — «Предложи минимальный diff для существующих инструкций». Запуск явный. Для записи прямо поручите внести правки. Проверьте точку запуска, вложенные правила и повторный diff.
- `$praxislint-review` — «Быстро проверь только новые проблемы в PR относительно указанной базы» или «Проведи полный аудит всех разделов и покажи покрытие». Для точечных проверок достаточно одного исполнителя. [Границы и делегирование](docs/routing.md).

Для регулярной работы согласуйте небольшой маршрут в действующем AGENTS.md. Например, при изменении связей проверьте актуальность карты системы по ARC-003, а перед сдачей проверьте изменённый путь. Оставьте ручной вариант для сотрудников без навыков. Неявный вызов зависит от среды агента. Наличие файлов не гарантирует выполнения. Пакет не меняет CI и не создаёт внешних задач.

[Как проверить качество отбора на реальном проекте](docs/calibration.md)

Пилот начните на одной обычной и одной рискованной правке. Сравните пропуски, лишние замечания и время ревью, обсудите набор принятых ID. Для постоянной блокировки выберите отдельную воспроизводимую проверку с согласованным бюджетом времени.

[Лицензия Apache-2.0](LICENSE) распространяется на оригинальные материалы и код проекта. Внешние публикации принадлежат их авторам.

### Проверка перед передачей · Handoff review

В новой [программе](docs/program.md) Deep, Full или Exhaustive укажи --project с самого начала, чтобы все предложения прошли независимую сверку в пределах лимита. Проверяй readyForHandoff. Для неизвестного местного требования в trace оставь [отдельный вопрос](docs/audit.md) с gapAt. Продолжай сессию тем же комплектом.

Start Deep, Full or Exhaustive with --project to request independent review of every proposed action within the existing limit. Check readyForHandoff. In trace, use a separate gapAt question for an unclear local requirement. Continue with the same package. Older runs retain their review policy.

### Повторный аудит · Recheck

Для повторного аудита [сверь причины](docs/matching.md) после независимого поиска через backlog --previous с --match-plan, затем с --matches. Обычный --previous сравнивает только технические ключи. Переименование и новая причина на том же входе могут изменить смысл сравнения.

After independent discovery, [review task identity](docs/matching.md) with backlog --previous and --match-plan, then --matches. Plain --previous compares keys only. Preserve the original files and continue with the same kit.
