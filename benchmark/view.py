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
