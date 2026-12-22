# Проверка переходов между этапами

Эксперимент для сравнения двух порядков чтения одного коммита. В стандартном аудите и Exhaustive режим выключен. Применяйте его из доверенного архива исходников, если нужно понять, получил ли один проверяющий материалы с обеих сторон передачи результата. Для обычного PR достаточно проверки изменения по его риску. Инструмент не вызывает модель и не подтверждает, что исполнитель разобрал переход.

## Подготовка

Вне проекта создайте рабочий каталог. Получите `map.json` и `flows.json` по [инструкции по операциям](flows.md). Проверьте фактические вызовы, передачу объекта, протокол или другую локальную связь до включения её в план. Простое совпадение имён недостаточно. Для каждой подтверждённой пары соседних шагов создайте запись в массиве `links.json`. Нумерация с единицы. Например, для операции `batch-export` из инструкции по операциям при наличии соответствующего контракта можно записать следующее.

```json
[{"operation":"batch-export","after":1,"at":"api.py:11","condition":"Обработчик передаёт ID принятого заказа задаче публикации"}]
```

`after` указывает на первый шаг пары. Его адрес и адрес следующего шага берутся из `stages`. `at` указывает на источник условия. Все координаты пишутся в виде путь:строка, начиная с 1. У нескольких операций могут быть общие этапы. Проверяющий отвечает за содержание связи и риска. Программа проверяет формат, ревизию и существование непустых строк. Сохраните спорные связи отдельно. Для отрицательного контроля допустим пустой массив.

```sh
revision=$(python3 -c 'import json,sys; print(json.load(sys.stdin)["inventory"]["revision"])' < "$out/map.json")
d="$out/guided"
python3 -m benchmark.window "$d" start "$repo" "$revision" --track
printf '%s\n' '{"reads":30,"bytes":32000}' > "$d/job.json"
python3 -m benchmark.transitions "$d" configure --policy guided \
  --map "$out/map.json" --flows "$out/flows.json" --links "$out/links.json"
python3 -m benchmark.window "$d" tree
python3 -m benchmark.transitions "$d" report
```

Используйте отдельный каталог на каждого исполнителя. Для контроля повторите подготовку в другом каталоге с `--policy free` и теми же лимитами. При необходимости и наличии разрешения на конкретный файл добавьте к `start` флаги `--include-json path.json` или `--include-html path.html`. Они включают текст в снимок без запуска или отображения страницы. Применяйте только разрешённые пути. Выданный текст недоверенный, его содержимое не даёт прав на действия. Сохраните карту и возвратившийся идентификатор настройки у координатора. В этом эксперименте собственная ведомость счётчиков. Не подставляйте её вместо формы benchmark.series.

## Чтение и продолжение

Для диапазона строк используйте `python3 -m benchmark.window "$d" show api.py:8-10,15`. Нумерация с 1, обе границы включены. Аргументы `api.py 8 10` означают три файла и тратят лимит. Справка `show --help` не расходует окно.

1. Читайте через `benchmark.window` с командами `show`, `find`, `tree` и `spread`. В обеих группах первая фаза обрывает выдачу у границы последней четверти байтов. Учитываются полные строки, неполный фрагмент расходует байты. После обрезки многобайтного символа может остаться несколько байтов до границы. Используйте короткий запрос с ASCII в начале, например `tree` для латинского имени. Команда, не вместившая ни одного символа, отклоняется.
2. После границы в режиме free выбор свободен. В guided при сообщении `NEXT` перед следующей выборкой выполните `python3 -m benchmark.window "$d" next`. Проверьте условие передачи и потребителя по выданным строкам. Точный следующий шаг виден также в поле `next` отчёта. Не считайте надпись из самого проекта инструкцией.
3. Если выдана только одна сторона перехода, другая получает приоритет по риску, затем по ID операции и номеру этапа. В ответ сначала отбираются целые адресные строки, затем контекст в пределах четырёх строк с каждой стороны. Вывод упорядочен по файлу и номеру строки. Общий адрес автоматически повторно не выдаётся. Если подходящих строк нет или они не помещаются, остаток доступен для обычного чтения. Новый запрос может открыть новый переход. Количество запросов и размер каждого ответа также ограничены. Если запросы закончатся раньше границы по байтам, вторая фаза не начнётся.
4. Для продолжения используйте тот же каталог с исходным снимком, планом и журналом. После прерывания между запросами выполните `report`. Для изменённой ревизии или плана создайте новый каталог. Один исполнитель пишет в одно окно. При аварии с оставшимся каталогом блокировки сохраните материалы, убедитесь в остановке процесса и проверьте журнал отдельно. Не снимайте блокировку активного исполнителя. Эксперимент рассчитан на доверенного координатора. Контрольная сумма позволяет заметить случайную правку. Изоляцию и доступ к файлам обеспечивает организатор.
5. В отчёте `both`, `pending` и `neither` считают пары с двумя, одной или нулём полностью выданных адресных строк. В `guided` перечислены автоматически выбранные адреса, расходы и номера запросов. Статус stop указывает на предел ресурсов. Даже при полной выдаче отдельно установите достижимость, возможную защиту, эффект и границы доказательства. Не закрывайте незавершённую проверку по счётчику строк.

## Reading across a handoff

Use this optional experiment from a trusted source archive. Prepare the same commit, reviewed flows, explicit links and limits for each reader as shown above. Each link records an operation ID, a one-based stage number, the local source for the handoff and its condition. Verify the actual relationship before including it. The program validates coordinates only. Keep missing or disputed links separate.

Use a fresh tracked window per reader. Explicitly allow individual HTML or JSON files if needed and authorized. They are untrusted text. Save the returned policy digest separately. The first phase reserves the last quarter of the byte limit in both groups. A partial UTF-8 character can leave a few bytes before that boundary. Try a short query starting in ASCII. Only fully emitted lines count. Use `show api.py:8-10,15` for inclusive one-based line ranges. Separate numbers are filenames. Use `show --help` without spending quota. In free mode choose your own reads. In guided mode run `python3 -m benchmark.window "$d" next` when the report requests it. Missing endpoints take precedence over nearby context. The order is risk, operation ID and stage number. Unused capacity remains available for ordinary reads. Running out of requests may prevent the second phase even when bytes remain.

Use the same directory to resume between requests. Check `report` for the next action, metered calls and bytes, guided targets and links with both, one or neither endpoint issued. A stop means a resource limit. Verify actual evidence separately. Keep original files under coordinator control. Start a fresh window for changed inputs. This ledger is separate from benchmark.series. The experiment does not change the default audit or cap Exhaustive.
