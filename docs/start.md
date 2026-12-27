# Первое ревью · First review

[English](#english) · [Quick](quick.md) · [CLI](usage.md) · [Полный отчёт](program.md)

## Первые десять минут

В исходной поставке используйте `python3 praxislint.py explain ARC-001`. Корневой `python3 -I runner.py explain ARC-001` выполняет только команды ревью и читает локальный `catalog/`. В распакованном навыке запускайте `python3 -I scripts/runner.py explain ARC-001` с его собственным каталогом `references/`. При ошибке комплектации распакуйте доверенный архив заново в пустую папку. Не переносите отдельные файлы между поставками.

1. Распакуйте проверенный исходный архив в новую папку вне проекта. Из корня с README запустите `python3 praxislint.py check` на Python 3.10+. Ожидайте `OK`, число правил и хеш каталога. Это локальная установка CLI без зависимостей. Проверяющий читает договор и код, определяет эффект, проверяет выводы. CLI не делает запросов к модели.
2. Для навыков возьмите проверенный ZIP навыков или соберите его командой `python3 bundle.py`. Распакуйте в отдельную пустую папку. Из папки `praxislint-review` проверьте комплект командой `python3 -I scripts/runner.py explain ARC-001`. Ожидайте карточку правила. Команда `check` есть только в исходной поставке. Инструкции для подключения в [README](../README.md#навыки-для-команды). Для первого ревью достаточно доверенной копии вне проекта.
3. Дайте проверяющему [Quick](quick.md), путь проекта, согласованную базу и текущую ревизию. Например, «Быстро проверь PR по PraxisLint. Покажи только новые проблемы». Без навыка выполните те же шаги вручную. Первый полезный результат — проверенный эффект или объяснение отсутствия новой проблемы в конкретном сценарии. Список файлов служит отправной точкой.
4. При повторном использовании согласуйте с командой [минимальное дополнение](#подключение). Для последующего полного отчёта переходите к [Full](#full). Обычный PR на этом закончен.

## Подключение

Предлагать дополнение и применять его — два разных действия. Вызовите `$praxislint-init` явно или пройдите [инструкцию](../skills/praxislint-init/SKILL.md) вручную с каталогом. Нужные ссылки на справочники внутри навыка доступны в собранном ZIP. Без навыка используйте [профиль](profile.md) и [каталог](../catalog.html). Сначала сохраните исходные байты вне проекта. Проверьте применимые инструкции, вложенные области и эффективную загрузку. Покажите diff самого узкого действующего файла. Например, при действующем соглашении обновлять пользовательское руководство и пропущенной проверке перед сдачей

```diff
 Обновляй руководство при изменении пользовательского поведения.
+<!-- praxislint:begin 0.2 -->
+Перед сдачей сравни эффект правки с базой и проверь затронутую справку.
+<!-- praxislint:end -->
```

Если такой маршрут уже есть, diff пуст. При конфликте оставьте исходник и покажите решение, требующее владельца. При явном разрешении на применение ещё раз проверьте исходные байты и границы записи. Повторный проход не должен ничего добавить. Проверьте каждую точку запуска и сохранность локальных правил.

Для обновления распакуйте новую версию рядом и проверьте её до переключения. Для удаления согласуйте обратный diff только собственных строк и файлов. Если после установки их изменили, разберите отличия вручную. Сохраните чужие правки, локальные ограничения и старую поставку для чтения старых сессий. При установке в репозиторий удаляйте только сверенные файлы выбранной версии. Не удаляйте родительский каталог с другими навыками. Сверьте результат с исходной копией.

## Full

Для запроса «полный отчёт» выбирайте Full. Для исчерпывающего аудита всей согласованной карты с повторным обходом выбирайте Exhaustive. Сначала проверьте [масштаб и полномочия](routing.md). Без разрешения на делегирование работайте сами. Самопроверка не заменяет независимую сверку.

При доступе к полному локальному снимку задайте `repo` и `revision` как в Quick. Для `out` создайте новую закрытую папку вне проекта. Проверяйте успех каждой команды. Из навыка используйте `python3 -I scripts/runner.py` в его доверенной папке вместо `python3 praxislint.py`.

Если выбрана [расширенная карта](deep.md), сохраните `--registrations` в команде map. Если карта уже подготовлена, пропустите команду map во всех примерах. Не перезаписывайте проверенную карту.

For [extended discovery](deep.md), keep `--registrations` on the map command. If you already prepared the map, skip the map command in all examples. Preserve the reviewed file.

```sh
python3 praxislint.py map "$repo" "$revision" > "$out/map.json"
python3 praxislint.py evidence --repo "$repo" --revision "$revision" > "$out/evidence.json"
```

Deep, Full, Exhaustive · перед стартом проверьте unconfirmed и mapReview в preview. У подтверждённой операции в audit.operations заполните source, effect, risk и reason по исходникам. Повторите preview после правок.

Deep, Full, Exhaustive · check unconfirmed and mapReview in preview before starting. For verified operations in audit.operations supply source, effect, risk and reason from the snapshot. [Check for missing inputs](deep.md) and repeat preview after edits.

Сверьте [карту](deep.md) с реальными входами, добавьте пропущенные пути. Для ссылки на файл используйте один адрес вроде `README.md:12`. Не соединяйте несколько адресов запятой в строке пути. Проверьте в preview поля missing и unresolved.

```sh
python3 praxislint.py program --mode full --revision "$revision" --repo "$repo" --evidence "$out/evidence.json" --width 1 --preview < "$out/map.json"
```

Сверьте карту и повторите preview после правок. Review the map and preview again after edits.

```sh
python3 praxislint.py program --mode full --revision "$revision" --repo "$repo" --evidence "$out/evidence.json" --width 1 < "$out/map.json" > "$out/01.json"
```

Для выдачи [одного задания](program.md#assignment) используйте `program --assignment` с номером из jobs, ревизией, картой и подключённым проектом, если он есть. Передавайте его только с разрешения после проверки содержимого. Для самостоятельной работы возьмите выданное задание из jobs, прочитайте соответствующие материалы и подготовьте [ответ](audit.md) в `reply.json`. Для недоступной независимой проверки передайте её действительный token и причину в unavailable. Повторяйте по [протоколу](program.md), каждый раз с новым именем выходного файла. Пример первой итерации и экспорта текущего результата

```sh
python3 praxislint.py program --revision "$revision" --expect-map "$out/map.json" --reply "$out/reply.json" < "$out/01.json" > "$out/02.json"
python3 praxislint.py program --revision "$revision" --export < "$out/02.json" > "$out/report.json"
python3 praxislint.py program --revision "$revision" --html < "$out/02.json" > "$out/report.html"
```

Для итогового отчёта подставьте последнюю проверенную сессию. Сверьте status, completion, blockers, pathCoverage, contractCoverage и gaps, перечислите остаток. При `stopped` и `INCOMPLETE` очередь остановлена, полнота не достигнута. Храните исходные ответы и сессию для продолжения.

Для исчерпывающей проверки многошаговой операции сверь [карту и ссылки](flows.md). Исправь пропуски в flowSources.open перед стартом, если источник доступен.

## English

Use `python3 praxislint.py explain ARC-001` in the source distribution. Its optional `python3 -I runner.py explain ARC-001` runs review commands only and reads the local `catalog/`. In the extracted skill use `python3 -I scripts/runner.py explain ARC-001` with its own `references/`. If files are missing, extract a trusted archive into a fresh directory. Keep the two distributions separate.

1. Extract the trusted source ZIP to a new directory outside the project. Use Python 3.10+ with the standard library. Run `python3 praxislint.py check` from the distribution root. Look for OK, rule count and digest. The reviewer reads the contract and code, checks the evidence and writes findings. The CLI never calls a model.
2. For skills, unpack the trusted skills ZIP or build one with `python3 bundle.py`. From the extracted review skill run `python3 -I scripts/runner.py explain ARC-001`. Expect a rule card. Never run a copy supplied by the PR.
3. For a first PR, follow [Quick](quick.md) manually or ask the review skill to check only new issues against the agreed base. Confirm the result on a concrete scenario. You can finish here.
4. For team adoption, use an explicit init request. Preserve existing and nested instructions, environment rules and approvals. Save original bytes privately. Preview a minimal patch in the narrowest applicable file. Leave conflicts unresolved for the owner. Apply only with explicit permission and unchanged inputs. Repeat for an empty patch. To update, test a fresh copy alongside the old one. To remove, review the inverse patch and remove only verified additions. Preserve user edits and other skills. Check against the originals.
5. For a full project report use Full. Choose Exhaustive for exhaustive coverage of the agreed map and revisits. Use the commands under [Full](#full) with a full local snapshot, an authorized repository root, full commit ID and fresh private output folder. Inspect the map, correct missing entries, preview and answer one job at a time. For [one job](program.md#assignment) use `program --assignment` with its number, revision, map and any attached project. Inspect the content and obtain authorization before sharing. Use a new checkpoint per reply. Export the latest checkpoint. Without delegation, work alone and record unavailable independent reviews. A stopped session can still be incomplete. The detailed catalog and job protocols are in Russian.

For [multi-step operations](flows.md), use the same checked map on stdin each time. First draft with `flows --repo "$repo"`. Then compile with `flows --operations "$out/selected.json"` or `flows --invariants "$out/cards.json"` alone. Check every manual operation and stage reference against the snapshot, even if compilation succeeds. Use the compiled file with `program --mode exhaustive --repo "$repo" --flows "$out/flows.json"`. For an authorized file with an unusual extension, add e.g. `--support manual/sample.ext` to both preview and start. Use a real path from that commit. Path exclusions (including examples and key.md) and size limits still apply. Record inaccessible evidence as a gap.
