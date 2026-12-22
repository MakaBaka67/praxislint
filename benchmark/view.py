"""Static review view for a graded pair. All study text is untrusted."""
from html import escape

from audit_view import HEAD


CRITERIA = dict(specific='Сценарий и доказательство',minimal='Соразмерность',
                testable='Приёмка',priority='Приоритет',rule='Правило')
VERDICTS = dict(supported='Подтверждено',uncertain='Недостаточно данных',rejected='Опровергнуто')


def table(titles,rows):
    headers=''.join('<th>'+escape(t)+'</th>' for t in titles)
    body=''.join('<tr>'+''.join('<td>'+escape(str(v))+'</td>' for v in row)+'</tr>' for row in rows)
    return '<div class="scroll"><table><thead><tr>'+headers+'</tr></thead><tbody>'+body+'</tbody></table></div>'


def render(manifest,runs,forms,comparison,labels=('A','B')):
    css="""table{width:100%;border-collapse:collapse;background:white}
td,th{text-align:left;padding:.65em .8em;border-bottom:1px solid #d9e4eb}
th{background:#deefed}.scroll{overflow:auto;margin:.9em 0;border-radius:10px}
td:first-child{min-width:135px}summary{padding:.25em 0}"""
    head=HEAD.replace('Углублённый аудит','Сравнение проверок').replace('</style>',css+'</style>')
    scores=[comparison['left'],comparison['right']]
    ref=manifest['reference']
    limits=manifest['limits']
    parts=[head,'<header><b>PraxisLint · Парное испытание</b><h1>'+escape(manifest['project'])+'</h1>',
           '<p>'+escape(manifest['revision'])+'</p><div class="metrics">']
    for label,s in zip(labels,scores):
        parts.append(f'<div>{escape(label)}<b>{len(s["matched"])} / {len(ref)}</b>'
                     f'известных случаев · готовых задач {len(s["ready"])} из {s["items"]}</div>')
    parts.append('</div><nav><a href="#known">Контрольные случаи</a>'
                 '<a href="#work">Оценки задач</a></nav></header>')
    parts.append(f'<p class="notice">Лимит на сторону · чтений {limits["reads"]} · байт {limits["bytes"]} · '
                 f'исполнителей {limits["reviewers"]} · задач {limits["items"] if limits["items"] is not None else "без ограничения"}. '
                 'Лимит чтения не измеряет токены и время. Оценки относятся к этой выборке.</p>')
    rows=[]
    for label,score in zip(labels,scores):
        rows.append([label,score['usage']['reads'],score['usage']['bytes'],score['items'],
                     score['uniqueSupported'],len(score['duplicates']),len(score['ready'])])
    parts.append(table(['Сторона','Чтения','Байты','Задачи','Уникальные подтверждённые','Повторы','Готовы'],rows))
    parts.append('<h2 id="known">Контрольные случаи</h2>')
    def status(s,case):
        return 'Готово' if case in s['readyMatches'] else 'Найдено' if case in s['matched'] else 'Пропуск'
    parts.append(table(['Случай',*labels],([key,*[status(s,key) for s in scores]] for key in ref)))
    parts.append('<details class="block"><summary>Контрольные основания</summary>')
    for key,value in ref.items():
        parts.append('<p><b>'+escape(key)+'</b> · '+escape(value)+'</p>')
    parts.append('</details><h2 id="work">Оценки задач</h2>'
                 '<p>Готовность требует подтверждения по источнику и положительной оценки по всем пяти критериям. '
                 'Задачи вне контрольного списка также могут быть готовы. Повтор засчитывается один раз.</p>')
    for label,(answer,_),form,score in zip(labels,runs,forms,scores):
        parts.append('<h3>'+escape(label)+'</h3>')
        for item,g in zip(answer['items'],form['grades']):
            tag=VERDICTS[g['verdict']]
            if g['duplicateOf']:
                tag='Повтор №'+str(g['duplicateOf'])
            elif g['number'] in score['ready']:
                tag='Готово'
            parts.append('<details class="block"><summary>'+escape(
                f"{g['number']} · {tag} · {item['priority']} · {item['title']}")+'</summary>')
            parts.append('<p><b>Причина</b> · '+escape(g['family'])+
                         ' · <b>Контрольный случай</b> · '+escape(g['match'] or 'вне списка')+'</p>')
            parts.append('<p><b>Сверка</b> · '+escape(g['note'])+'</p>')
            weak=', '.join(v for k,v in CRITERIA.items() if not g[k])
            if weak:
                parts.append('<p class="notice">Проверить · '+escape(weak)+'</p>')
            for k,title in [('source',item['id']),('cause','Механизм'),('effect','Следствие'),
                            ('fix','Изменение'),('acceptance','Приёмка')]:
                parts.append('<p><b>'+escape(title)+'</b> · '+escape(item[k])+'</p>')
            parts.append('</details>')
    return ''.join(parts)+'</body></html>'


def repetitions(study,runs,result):
    """Explain denominators and show both reviews next to each original claim."""
    css="""table{width:100%;border-collapse:collapse;background:white}
td,th{text-align:left;padding:.6em;border-bottom:1px solid #d9e4eb}
th{background:#deefed}td:first-child,th:first-child{background:#e8f4f4;min-width:105px}
.scroll{overflow:auto;margin:.9em 0;border-radius:10px}summary{padding:.25em 0}"""
    head=HEAD.replace('Углублённый аудит','Повторные проверки').replace('</style>',css+'</style>')
    names={'solo':'Один исполнитель','team':'Два исполнителя'}
    parts=[head,'<header><b>PraxisLint · Повторные проверки</b><h1>'+escape(result['project'])+
           '</h1><p>'+escape(result['revision'])+'</p><div class="metrics">']
    modes=result['modes']
    for name,mode in modes.items():
        parts.append(f'<div>{names[name]}<b>{mode["hits"]} / {mode["possible"]}</b>'
                     f'совпадений за {mode["repeats"]} повтора</div>')
    parts.append(f'<div>Вторая оценка<b>{result["rechecked"]} / {len(result["items"])}</b>'
                 f'оценки разошлись по {result["disputed"]} записям</div></div>'
                 '<nav><a href="#cases">Случаи</a><a href="#details">Замечания</a></nav></header>')
    parts.append('<p>Совпадение засчитывается один раз на запуск при согласии по механизму и эффекту. '
                 'Объём чтения учитывается в байтах. Стоимость запуска модели не измерялась.</p>')
    rows=[]
    for key,r in result['runs'].items():
        rows.append([key,r['usage']['bytes'],len(r['visited']),len(r['matched']),r['items'],
                     len(r['families']),r['duplicates'],len(r['usable'])])
    parts.append(table(['Запуск','Байты','Входы','Найдено','Всего','Разных обоснованных причин',
                        'Повторы','Прошли три критерия'],rows))
    if all('outcomes' in m for m in modes.values()):
        parts.append('<h2>От обнаружения до задачи</h2>'
                     '<p>Доля от всех известных случаев. Для второго столбца результатов нужна хотя бы '
                     'одна формулировка с тремя положительными оценками в каждом повторе. '
                     'Приоритет и применимость правила здесь не проверяются.</p>')
        stages=[]
        missing=[]
        for mode,label in names.items():
            outcome=modes[mode]['outcomes']
            stages.append([label,*[f"{len(outcome[k]['every'])} / {outcome['referenceCount']}"
                                   for k in ('detected','accepted')]])
            for run,detail in outcome['runs'].items():
                for case,failed in detail['lost'].items():
                    issues=' · '.join(tag+' — '+', '.join(CRITERIA[k] for k in names_failed)
                                     for tag,names_failed in failed.items())
                    missing.append([run,case,issues])
        parts.append(table(['Режим','Нашли в каждом повторе','Прошли оценку в каждом повторе'],stages))
        if missing:
            parts.append('<h3>Нашли, но задача требует доработки</h3>')
            parts.append(table(['Запуск','Случай','Что уточнить'],missing))
    if 'agreement' in result:
        a=result['agreement']
        parts.append('<h2>Согласие проверяющих</h2>'
                     f'<p>Во втором пакете {a["selected"]} записей. После исключения точных копий '
                     f'совпали все оценки у {a["exact"]} из {a["paired"]} разных формулировок. '
                     'Факт и три критерия сравниваются до разрешения разногласий. Привязка к '
                     'эталону оценивается отдельно. Выборка зависит от первой оценки.</p>')
        rows=[]
        for key,col in [*a['criteria'].items(), ('complete',a['complete'])]:
            label={'verdict':'Факт','complete':'Все условия сразу',**CRITERIA}[key]
            ratio=f"{col['both']} / {col['either']}" if col['either'] else 'нет положительных'
            rows.append([label,col['both'],col['primaryOnly'],col['secondaryOnly'],col['neither'],ratio])
        parts.append(table(['Условие','Оба за','Только первый','Только второй','Ни один за',
                            'Оба среди всех с одобрением'],rows))
    parts.append('<h2 id="cases">Частота обнаружения</h2>')
    for field,keys in [('frequency','reference'),('controlAlerts','controls')]:
        cases=study['manifest'].get(keys,{})
        if not cases:
            continue
        if field=='controlAlerts':
            parts.append('<h3>Ложные тревоги</h3><p>Отсутствие тревоги не подтверждает, '
                         'что исполнитель разобрал исправный сценарий.</p>')
        parts.append(table(['Случай',*names.values(),'Основание'],
                     ([k,*[str(modes[mode][field][k])+'/'+str(modes[mode]['repeats'])
                           for mode in names],v] for k,v in cases.items())))
    parts.append('<h2 id="details">Разметка по исходникам</h2>'
                 '<p>Для зачёта качества нужны конкретные свидетельства, соразмерное изменение '
                 'и проверяемая приёмка. Приоритет и применимость правила здесь не оценивались.</p>')
    for row in result['items']:
        entry=runs[row['run']][row['reviewer']-1]['answer']['items'][row['number']-1]
        tag=VERDICTS[row['verdict']]
        style='good' if row['usable'] else 'bad'
        parts.append(f'<details class="block"><summary><span class="tag {style}">{tag}</span> '+
                     escape(row['run']+' · '+row['tag']+' · '+entry['title'])+'</summary>')
        if 'recheckTag' in row:
            label='Повторно проверено' if row['sampled'] else 'По дословной копии'
            parts.append('<p>'+label+' · '+escape(row['recheckTag'])+'</p>')
        if row['disagreements']:
            parts.append('<p class="notice">Расхождения · '+escape(', '.join(row['disagreements']))+'</p>')
        weak=[CRITERIA[k] for k in ('specific','minimal','testable') if not row[k]]
        if weak:
            parts.append('<p>Проверить · '+', '.join(weak)+'</p>')
        for label,value in [('Группа',row['family']),('Совпадение',row['match']),
                            ('Ложная тревога',row['control']),('Источник',entry['source']),
                            ('Причина',entry['cause']),('Эффект',entry['effect']),
                            ('Изменение',entry['fix']),('Приёмка',entry['acceptance']),
                            ('Сверка',row['note']),('Повторная сверка',row.get('anotherNote'))]:
            if value:
                parts.append('<p><b>'+label+'</b> · '+escape(value)+'</p>')
        parts.append('</details>')
    return ''.join(parts)+'</body></html>'
