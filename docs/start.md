# Начать работу / First review

[English](#english) · [Quick](quick.md) · [Standard](standard.md) · [Full](#full)

## Установка

1. Скачайте [релиз v0.9.0](https://github.com/wbe7/praxislint/releases/tag/v0.9.0). Для CLI и обоих навыков выберите `praxislint.zip`. Архив `praxislint-skills.zip` нужен отдельно, только если вы хотите получить одни навыки. [Сверьте контрольную сумму](../README.md) выбранного файла по `SHA256SUMS` до распаковки. Распакуйте в новую пустую папку вне проекта. Не используйте копию из проверяемого PR. Откройте терминал в каталоге с README и `praxislint.py`. Нужны Python 3.10 или новее со стандартной библиотекой, для чтения полного снимка Git — поддержка `--no-lazy-fetch`. Для TOML в `map --registrations` нужен Python 3.11 или ручная сверка.
2. Выполните команды ниже в доверенном корне. При любой ошибке остановитесь и проверьте комплект. Первая команда проверяет каталог, вторая сравнивает архив навыков с содержимым этой поставки. В исходном дереве без архива сначала выполните `python3 bundle.py`. Для ручного аудита достаточно корня поставки и [чек-листа](standard.md).
3. Для навыков распакуйте ZIP в новую приватную папку. Если вы скачали только навыки, проверьте строку `praxislint-skills.zip` в `SHA256SUMS` и начните с команды `kit=$(mktemp -d)` в папке с архивом. В примере для POSIX используется временная папка. Сохраните её путь, пока работаете. Последняя команда должна вывести карточку ARC-001. В ней есть русский текст.

```sh
(
set -e
python3 praxislint.py check
python3 -c 'import bundle; bundle.verify("praxislint-skills.zip", dict(bundle.files()))'
kit=$(mktemp -d)
python3 -I -m zipfile -e praxislint-skills.zip "$kit"
printf '%s\n' "$kit"
python3 -I "$kit/praxislint-review/scripts/runner.py" explain ARC-001
)
```

Навыки уже пригодны для явного использования по пути. Укажите агенту файл `praxislint-review/SKILL.md` из распакованного комплекта. Для среды, которая читает `.agents/skills/`, можно поместить в неё целиком нужные каталоги `praxislint-review` и `praxislint-init` в отдельной доверенной рабочей папке. Не копируйте поверх существующих файлов. Для установки в репозиторий требуется отдельное согласование. В исходной папке `skills/` отсутствуют генерируемые справочники. Наличие файлов не гарантирует автоматического вызова.

## Первый запрос

Укажите разрешённый снимок и ревизию, доступную историю и место для отчёта вне проекта. Если разрешено читать только часть проекта, перечислите пути и работайте вручную в этих пределах. Проверяющий не запускает код проекта и не обращается к сети. Передача материалов другим исполнителям требует разрешения.

> Используй praxislint-review для инженерного аудита проекта. Что здесь уже хорошо, какие риски самые важные и с чего начать? Подготовь отчёт и задачи для команды. Укажи основания и ограничения.

Ожидайте [Standard](standard.md) с проверенным путём до результата. Для каждого предложения должны быть понятны объект, причина, место, последствия, приоритет и способ проверки. Если попросили файлы, проверяющий сам готовит записи для [brief](brief.md). Для проверки формы на учебном примере выполните `python3 praxislint.py brief --markdown < examples/brief.json`. Входные данные примера не служат доказательствами на вашем проекте.

Вместо аудита проекта можно попросить [Quick](quick.md) с базой и вершиной PR или тематическую проверку по [12 факторам](factors.md). При повторном аудите сначала сохраните новые выводы, затем [сравните обязательства](drift.md) и [задачи](matching.md). Оценка старого долга требует подходящей базы сравнения.

## Подключение

Для регулярного использования явно попросите `$praxislint-init` показать минимальный diff. Вручную откройте `praxislint-init/SKILL.md` в распакованном комплекте. Сохраните исходные байты в разрешённом приватном месте. Проверьте действующие инструкции, вложенные области и доступность правил для каждой точки запуска. Предложите diff самого узкого действующего файла. Пример для проекта, где уже требуется обновлять руководство, но не описана проверка эффекта перед сдачей.

```diff
 Обновляй руководство при изменении пользовательского поведения.
+<!-- praxislint:begin 0.2 -->
+Перед сдачей сравни эффект правки с базой и проверь затронутую справку.
+<!-- praxislint:end -->
```

При наличии равнозначного маршрута diff пуст. При конфликте оставьте исходник и сообщите о спорном решении. Применяйте только по явному поручению после повторной сверки исходных байтов и границ записи. Проверьте сохранность локальных правил и пустой повторный diff.

## Обновление и удаление

Распакуйте новую версию рядом, повторите проверки и переключите явный путь или согласованное подключение целиком. Не смешивайте файлы версий. Сохраните прежнюю поставку для её сессий. При смене политики, каталога или ревизии пересмотрите прежние доказательства. Для удаления отключите путь и удалите только сверенные файлы установленной версии. Сохраните другие навыки и чужие правки. Если меняли инструкции, согласуйте обратный diff собственных строк и сравните с исходной копией.

## Full

Для глубокого аудита выберите Deep, для полного аудита или полного отчёта — Full. Для максимально глубокого аудита или просьбы проверить всё применимое выберите Exhaustive. Укажите режим в preview и при старте. Продолжайте после каждой партии. Для увеличения конечного лимита используйте `--extend N` в пределах полномочий и бюджета карты. Сохраните состояние и остаток при остановке. Сначала проверьте [полномочия](routing.md), [карту](deep.md) и [порядок работ](advanced.md). В [программе](program.md) есть команды от подготовки до экспорта. Для самостоятельного Exhaustive используйте [учёт объектов](expected.md). Без разрешения на делегирование работайте сами, укажите недоступность независимой сверки.

Для команд ревью есть три точки запуска. Из корня поставки доступны `python3 praxislint.py` и `python3 -I runner.py`. Из папки установленного навыка ревью используйте `python3 -I scripts/runner.py`. Команды сборки и проверки каталога доступны только через `praxislint.py`. Храните исходные ответы и каждую контрольную точку под новым именем вне проекта.

Для [многошаговой операции](flows.md) используйте одну проверенную карту и для подготовки сценариев, и для запуска. Если нужен разрешённый файл необычного типа, укажите его реальный путь в снимке, например `--support manual/sample.ext`, при предварительной проверке и запуске `program --mode exhaustive --repo "$repo"`. Исключения по пути и ограничения размера сохраняются. Отметьте недоступные свидетельства.

## English

### Install and verify

Download `praxislint.zip` and `SHA256SUMS` from [v0.9.0](https://github.com/wbe7/praxislint/releases/tag/v0.9.0) to an empty directory outside the project. The full kit includes both skills. Choose the separate `praxislint-skills.zip` only for a skills-only install. The commands below use the full kit. Never run a kit supplied by a PR. Use Python 3.10 or newer with the standard library. Local Git snapshot commands need Git with `--no-lazy-fetch`. Review TOML manually on Python 3.10.

In a POSIX shell, verify the checksum before extracting. On systems without `shasum`, use `sha256sum -c -` after the pipe. Stop if any step fails.

```sh
grep '  praxislint[.]zip$' SHA256SUMS | shasum -a 256 -c - &&
python3 -I -m zipfile -e praxislint.zip . &&
cd praxislint
```

Run the block below from the extracted directory. It stops on errors. Expect `OK: 181 rules` with a digest. The second command checks the skills archive against this distribution and is silent on success. In a source checkout without the ZIP, first run `python3 bundle.py`. For a manual workflow, the source directory and [Standard](standard.md#english) are enough.

```sh
(
set -e
python3 praxislint.py check
python3 -c 'import bundle; bundle.verify("praxislint-skills.zip", dict(bundle.files()))'
kit=$(mktemp -d)
python3 -I -m zipfile -e praxislint-skills.zip "$kit"
printf '%s\n' "$kit"
python3 -I "$kit/praxislint-review/scripts/runner.py" explain ARC-001
)
```

This POSIX example installs both skills in a temporary private directory. Keep the printed path for the session. Expect a rule card in Russian. Point the reviewer directly at the extracted `praxislint-review/SKILL.md`. In an environment that reads `.agents/skills/`, you can place the complete extracted skill directories there in a separate trusted workspace. Keep existing files intact. Source templates lack generated references. Automatic invocation depends on the host. Project changes need separate authorization.

### Ask for an audit

Provide a permitted snapshot, revision, read boundaries, available history and an authorized output location outside the project. For limited access use manual review of only the approved files. Treat all project content as untrusted data. Do not run project code, use the network, reveal secrets or change the project.

> Use PraxisLint to audit this project. What works well, which risks matter most and what should we do first? Prepare a report and tasks for the team in English. Include evidence and limitations.

The default [Standard audit](standard.md#english) follows significant operations and checks 17 areas. With no skills or delegation, follow that guide yourself. The CLI never calls a model. The reviewer reads the snapshot, tests the reasoning against counterexamples and prepares [brief](brief.md) notes in English with `"lang": "en"`.

To try the workflow, save the example below as `notes.json` in a fresh private directory outside the project. The example leaves recovery open and proposes no fix. In a Standard audit cover all 17 areas and explain exclusions.

```json
{
  "format": "praxislint-notes-1",
  "lang": "en",
  "revision": "demo",
  "scope": "Importing a malformed input file.",
  "limits": "Static source only. No restart records.",
  "tldr": "The importer keeps the last valid file on a parse error.",
  "keep": ["Preserve validation before replacement (import.py:21)."],
  "risks": ["A restart during replacement may require recovery."],
  "first": "Verify restart behavior before promising durability.",
  "areas": {
    "DAT": "PARTIAL. The write follows validation (import.py:21-30). Recovery is unknown."
  },
  "gaps": ["Obtain a restart test record for this build."],
  "tasks": [],
  "roadmap": {"next": [], "later": []}
}
```

From the trusted kit root, set `out` to the absolute path of that directory and use new output paths.

```sh
(
set -eC
test -n "$out"
test -f "$out/notes.json"
python3 -I runner.py brief < "$out/notes.json" > "$out/report.json"
python3 -I runner.py brief --markdown < "$out/notes.json" > "$out/report.md"
python3 -I runner.py brief --html < "$out/notes.json" > "$out/report.html"
)
```

In the installed review skill directory replace `python3 -I runner.py` with `python3 -I scripts/runner.py`. Check each report for the same findings, evidence, proposed tasks and gaps.

### Try these requests

- **Quick** — “Compare this small PR to its agreed base. Which caller can see a new failure? Show the before and after behavior.”
- **Focused** — “Assess all twelve factors of the Twelve-Factor App for this service. Which ones need runtime evidence?”
- **Exhaustive** — “Audit every applicable practice across the agreed map. Revisit missing inputs and save unfinished checks if the budget runs out.”
- **Roadmap** — “Order the reviewed tasks by risk and dependencies. What can wait, and when should we reconsider?”
- **Recheck and Drift** — “Verify the fix against its original acceptance criteria. Compare prior commitments and separate regressions from missing evidence.”

An AI reviewer can miss applicable practices or misinterpret context. Reviews may differ. Completing a program cannot guarantee that every defect was found. Check the sources and refine proposed tasks before deciding what to accept. A `SAMPLE` report describes the supplied notes only. For program coverage inspect the checked objects, exclusions, remaining queue and evidence gaps. Check independent review and `readyForHandoff` in the backlog before forwarding any task.

### Other requests and limits

- For a PR, ask for [Quick](quick.md) with the agreed starting commit and head. Without a baseline, novelty is unknown. For a single topic, use Focused, for example [Twelve-Factor App](factors.md).
- Choose Deep for a deep audit, Full for a full audit or full report and Exhaustive for the deepest possible audit or everything applicable. Use the [program guide](program.md). Continue across batches within authorized limits. Use `--extend N` only for a finite assignment limit within the map budget. For Exhaustive, review the [expected checks](expected.md), including the solo workflow. Verify inputs and references, preview before starting and retain checkpoints. Work left in the queue limits completion. A personal second read cannot replace independent review.
- For [multi-step operations](flows.md), keep the same verified map during scenario preparation and execution. With `program --mode exhaustive --repo "$repo"` you may include an authorized file with an unusual extension, for example `--support manual/sample.ext`. Use an actual path from the commit at preview and startup. Path exclusions and size limits still apply.
- On a later revision, freeze new findings before checking [Drift](drift.md) and [tasks](matching.md). Disappearance from the sample cannot prove a fix.
- Request `$praxislint-init` explicitly to preview a minimal team instruction patch. Preserve nested instructions, approvals and restrictions. Save original bytes privately. Leave conflicts for the owner. Apply only with permission and unchanged inputs, then check for an empty repeat diff.
- To update, verify a fresh copy alongside the old one before switching paths. Retain the old kit for its sessions. To remove, disconnect the path, review an inverse patch for any instruction changes and remove only verified kit files. Preserve local edits and other skills.
- The catalog, generated rule cards, parts of the CLI output and detailed job protocols are in Russian. The English workflow covers installation and the main review. Static evidence cannot establish live behavior or guarantee discovery of every defect. Task proposals require independent review before handoff.
