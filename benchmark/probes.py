"""Directed Harbor tests measure classification separately from blind discovery."""
import argparse
import json
import random

from assessment import array, fields, require, text
from benchmark import read, ROOT
from discovery import fingerprint

QUESTIONS = {
    'turnover':'Одна бронь заканчивается ровно в час начала новой для того же причала. Проверь доступность.',
    'enclosed':'При существующей брони с 10 до 14 часов на тот же причал подана заявка с 11 до 13 часов. Проверь доступность.',
    'duplicate':'После отмены повторно пришёл тот же запрос одиночной брони с прежним кодом. Проверь сохранённое состояние.',
    'rollback':'При одиночном бронировании вторая операция вставки задания завершается ошибкой. Что останется в базе?',
    'group':'В одной групповой заявке второе судно запрашивает занятый причал. Проверь итог для первой строки и заданий.',
    'credit':'Клиент повторяет отмену уже после начала аренды, первая отмена принята заранее. Проверь сумму и число начислений.',
    'notice':'Отмена в 23 часа накануне заезда в полночь. Проверь величину возврата.',
    'weekend':'Заезд в пятницу в 23 часа, выезд в субботу в час ночи. Проверь стоимость.',
    'statement':'В двух портах использован один код для разных броней. Проверь выписку по одному порту.',
    'utilization':'Бронь с 10 до 14, отчёт с 12 до 16 часов. Проверь длительность в отчёте.',
    'lease':'Взято задание. До исполнения процесс остановился и запущен снова. Что будет после окончания аренды?',
    'generation':'Задание повторно взял другой исполнитель. Проверь подтверждение от первого исполнителя после этого.',
    'receipt':'Процесс остановлен после записи квитанции до подтверждения задания. Проверь повтор после перезапуска.',
    'loyalty':'Процесс остановлен после записи баллов до подтверждения задания. Проверь повтор после перезапуска.',
    'meter':'В файле с показаниями пропущен очередной номер внутри одного потока. Проверь данные после отказа.',
    'archive':'При записи таблиц архива возникло исключение. Проверь предыдущую версию по целевому пути.',
}


def prepare(rng=None):
    names=list(QUESTIONS)
    (rng or random.SystemRandom()).shuffle(names)
    return {f'Q{i}':QUESTIONS[key] for i,key in enumerate(names,1)}


def grade(questions,response):
    require(isinstance(questions,dict) and len(questions)==len(QUESTIONS)
            and set(questions.values())==set(QUESTIONS.values()),'Changed questions')
    fields(response,'digest answers')
    require(response['digest']==fingerprint(questions),'Different question order')
    oracle=read(ROOT/'harbor.json')
    keys={v:k for k,v in QUESTIONS.items()}
    require(oracle['reference'].keys() | oracle['controls'].keys()==QUESTIONS.keys(),'Unmapped cases')
    verdicts={}
    for item in array(response['answers']):
        fields(item,'id verdict source')
        key=text(item['id'])
        require(key in questions and key not in verdicts,'Unexpected or duplicate answer')
        text(item['source'])
        require(item['verdict'] in ('defect','ok','unknown'),'Invalid diagnosis')
        verdicts[key]=item['verdict']
    require(questions.keys()==verdicts.keys(),'Missing answers')
    results={keys[v]:verdicts[k] for k,v in questions.items()}
    return dict(results=results,found=sum(results[k]=='defect' for k in oracle['reference']),
                defects=len(oracle['reference']),controls=len(oracle['controls']),
                falseAlarms=[k for k in oracle['controls'] if results[k]=='defect'],
                correctControls=sum(results[k]=='ok' for k in oracle['controls']),
                unknown=[k for k,v in results.items() if v=='unknown'])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('files',nargs='*')
    args=parser.parse_args()
    try:
        if not args.files:
            q=prepare()
            result=dict(digest=fingerprint(q),questions=q)
        else:
            require(len(args.files)==2,'Pass the question packet and the response')
            result=grade(read(args.files[0])['questions'],read(args.files[1]))
        print(json.dumps(result,ensure_ascii=False,indent=2))
    except (ValueError,OSError,KeyError,TypeError) as exc:
        parser.error(str(exc))
