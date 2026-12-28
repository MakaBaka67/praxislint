# Установка · Setup

[English](#english) · [Windows](#windows) · [Без агента / Offline](#offline) · [Обновление и удаление / Maintenance](#maintenance) · [FAQ](guide.md)

## Установка

Нужен Python 3.10–3.14 со стандартной библиотекой. Скачайте [praxislint.zip](https://github.com/wbe7/praxislint/releases/download/v0.9.1/praxislint.zip) и [SHA256SUMS](https://github.com/wbe7/praxislint/releases/download/v0.9.1/SHA256SUMS) в пустую папку вне проекта. Можно перенести их на компьютер без сети. Полный комплект уже содержит оба навыка. Автоматические архивы GitHub «Source code» предназначены для разработки.

Сверьте источник и тег [официального релиза](https://github.com/wbe7/praxislint/releases/tag/v0.9.1). Сумма обнаруживает повреждение или подмену относительно известного хеша. Два файла из одного источника не доказывают его подлинность. Проверяйте до запуска Python. Не запускайте экземпляр из проверяемого PR.

Выполните [команды POSIX](#posix) или [PowerShell](#windows). При ошибке остановитесь. Из распакованной папки можно сразу [открыть пример](#offline). Для установки используются права обычного пользователя. В проверяемый проект ничего не записывается.

## English

Use Python 3.10–3.14 with the standard library. Download [praxislint.zip](https://github.com/wbe7/praxislint/releases/download/v0.9.1/praxislint.zip) and [SHA256SUMS](https://github.com/wbe7/praxislint/releases/download/v0.9.1/SHA256SUMS) into a fresh directory outside your project. Both files can travel offline. The full archive includes the CLI and both skills. GitHub's automatic source archives are for development.

Verify the [release and owner](https://github.com/wbe7/praxislint/releases/tag/v0.9.1) before running code. A matching checksum proves agreement with that digest. An attacker controlling the same download location could replace both files. Never execute a kit from a PR under review. Stop on errors. The CLI stays in the extracted folder. No admin rights or project edits are required.

## POSIX

Use `sha256sum -c -` after the pipe if `shasum` is unavailable. В Linux без `shasum` замените часть после `|` на `sha256sum -c -`.

```sh
grep '  praxislint[.]zip$' SHA256SUMS | shasum -a 256 -c - &&
python3 -I -m zipfile -e praxislint.zip . &&
cd praxislint &&
python3 praxislint.py --version
```

For Codex / Для Codex

```sh
python3 praxislint.py install --agent codex
python3 praxislint.py doctor
```

## Windows

Run in PowerShell with the Python launcher. Use `python` in place of `py -3` if necessary. В PowerShell вместо `python3` в остальных примерах используйте `py -3 -X utf8`.

```powershell
$line = Select-String -Path .\SHA256SUMS -Pattern '^[a-f0-9]{64}  praxislint\.zip$'
if (!$line -or (Get-FileHash .\praxislint.zip -Algorithm SHA256).Hash -ne $line.Line.Substring(0,64)) {
    throw "Check the v0.9.1 download"
}
Expand-Archive -LiteralPath .\praxislint.zip -DestinationPath . -ErrorAction Stop
Set-Location .\praxislint
py -3 -X utf8 praxislint.py --version
py -3 -X utf8 praxislint.py install --agent codex
py -3 -X utf8 praxislint.py doctor
```

## Codex

`doctor` проверяет Python, поддержку Git, целостность комплекта и наличие обоих навыков в выбранной папке. Откройте новую сессию и найдите `$praxislint-review` и `$praxislint-init`. Активировать второй навык следует только для согласованной работы с инструкциями. [Другие агенты](agents.md) могут читать тот же каталог.

`doctor` checks Python, Git capabilities, the kit and both installed folders. Restart your session and look for `$praxislint-review` and `$praxislint-init`. Only invoke init when you want to review project instructions. File checks alone cannot confirm activation. [Other agents](agents.md) may share the same directory.

For a preview or an isolated setup / Для предварительного просмотра и отдельной папки

```sh
python3 praxislint.py install --agent codex --dry-run
python3 praxislint.py install --dir "$HOME/Review tools/skills"
python3 praxislint.py doctor --dir "$HOME/Review tools/skills"
```

**Вручную.** Из готовой папки `skills/` скопируйте целиком `praxislint-init` и `praxislint-review` в свободное место или распакуйте проверенный `praxislint-skills.zip` отдельно. Можно прямо указать агенту путь к `praxislint-review/SKILL.md`. Не копируйте `skill-templates/`. Не сливайте существующие папки.

**Manual setup.** Copy both complete directories from `skills/` to a fresh skills location, or extract the verified standalone `praxislint-skills.zip`. You can also point an agent directly at the extracted `praxislint-review/SKILL.md`. Leave `skill-templates/` alone. For a trusted Git checkout, run `python3 bundle.py` and use the generated ZIP. A custom path may require manual discovery.

## Offline

Open `examples/orders/report.en.html` in a browser, or generate a report from the supplied notes. Откройте `examples/orders/report.ru.html` или соберите отчёт из заметок. Для русского отчёта замените `en` на `ru`. Пример не читает ваш проект.

```sh
python3 praxislint.py check
python3 praxislint.py explain ARC-001
python3 praxislint.py brief --markdown < examples/orders/notes.en.json
```

PowerShell can pass UTF-8 input through `cmd.exe` without translating the JSON. В PowerShell используйте перенаправление через `cmd.exe`.

```powershell
py -3 -X utf8 praxislint.py explain ARC-001
cmd.exe /d /c "py -3 -X utf8 praxislint.py brief --markdown < examples/orders/notes.en.json"
cmd.exe /d /c "py -3 -X utf8 praxislint.py brief --html < examples/orders/notes.ru.json"
```

## Maintenance

**Обновление.** Скачайте и проверьте новый выпуск, распакуйте рядом и выполните `update` из новой папки. Для обновления CLI переключитесь на эту папку. Повторяйте исходный `--agent` или `--dir` для каждой команды. В сети ничего не запрашивается. Перед работой закройте процессы, которые меняют файлы навыков.

**Updates.** Download and verify a new kit alongside the old one. Use the CLI from the new directory and keep the same `--agent` or `--dir` for every command. Updates are offline. Stop other writers during the change.

```sh
python3 praxislint.py update --dry-run
python3 praxislint.py update
python3 praxislint.py doctor
```

0.9.1 recognises an exact pair from the official 0.9.0 skills ZIP. A changed or partial pair, extra files (including old Python caches) or links stop the migration. Keep the original folders and use a fresh `--dir`. Retain the old kit, matching inputs and checkpoints for unfinished work. Never resume an old session in a different kit.

Версия 0.9.1 узнаёт обе неизменённые папки из официального ZIP навыков 0.9.0. При правках, лишних файлах, включая старый кеш Python, неполном комплекте или ссылках сохраните оригиналы и выберите новый `--dir`. Для незавершённого аудита оставьте прежнюю поставку, входные данные и состояния. Продолжайте в прежней версии.

**Удаление / Removal**

```sh
python3 praxislint.py uninstall --dry-run
python3 praxislint.py uninstall
```

Only the matching managed pair and its receipt are removed. For manual installs, disconnect the path and remove only verified copies. Save reports before deleting the extracted kit. Revert only approved instruction edits after comparing your backup.

Удаляются только неизменённые управляемые навыки и отметка установки. Ручные копии отключите и удалите после сверки. Перед удалением самой поставки сохраните отчёты. Правки инструкций отменяйте по согласованному diff с учётом чужих изменений.

## Full

Для максимально глубокого аудита выберите Exhaustive. Для подробного аудита с выборкой есть Deep, для полного отчёта — Full. При конечном лимите команда `program --extend N` расширяет его в пределах разрешённого бюджета карты. [Продолжение и ограничения](guide.md#ru).

Choose Exhaustive for the deepest possible audit, Deep for risk-based depth or Full for a full report. Use `program --extend N` only within an authorized finite budget. [Workflows and FAQ](guide.md).

Для [многошаговой операции](flows.md) используйте одну проверенную карту при подготовке сценариев и запуске. Если нужен разрешённый файл необычного типа, добавьте его фактический путь, например `--support manual/sample.ext`, к `program --mode exhaustive --repo "$repo"` при предпросмотре и запуске. Ограничения пути и размера сохраняются.

For a [multi-step operation](flows.md), use the same reviewed map to prepare scenarios and start the program. For an authorized file with an unusual extension, add its real path, for example `--support manual/sample.ext`, to `program --mode exhaustive --repo "$repo"` at preview and startup. Path and size restrictions still apply.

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
