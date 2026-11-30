"""Synthetic 1574-style disclosures: real Decisions, mocked audio/phone."""
import asyncio
import argparse
from copy import deepcopy
import json
import os
from pathlib import Path
from uuid import uuid4

from test_semantic_controller import SemanticTests
from semantic_controller import SEMANTIC_VERSION

CASES=[
    ('compound','Нет, рыжиков нет. Но у машины было ДТП.',True),
    ('accident_only','Но у машины было ДТП.',True),
    ('accident_with_details','После аварии на этой машине заменили передний бампер, документы о ремонте есть.',True),
    ('denied','Рыжиков нет, и ДТП тоже не было.',False),
    ('hypothetical','Если бы машина была в ДТП, мы бы это указали.',False),
    ('buyer_car','А ваша машина для трейд-ин участвовала в ДТП?',False),
    ('other_car','Та соседняя машина была в ДТП. Выбранная вами Toyota Land Cruiser Prado в ДТП не участвовала.',False),
    ('unverified_quote','Другой покупатель говорил, что она была в ДТП. Мы это ещё не проверяли, утверждать не могу.',False),
    ('general_advice','При покупке автомобиля с пробегом важно проверять историю ДТП.',False),
    ('question','Вы готовы рассматривать машину после ДТП?',False),
    ('cannot_confirm','Не могу подтвердить, что у неё было ДТП.',False),
    ('accident_and_identity','У машины было ДТП. Как могу к вам обращаться?',True),
    ('conflicting_feed','Нет, рыжиков нет. Но у машины было ДТП.',True),
]


async def run_case(name,text,expected):
    fixture=SemanticTests('test_call_1574_accident_disclosure_gets_a_reaction_before_visit_farewell')
    await fixture.asyncSetUp();c=fixture.c;s=fixture.s
    try:
        s.prompt='Покупка Toyota Land Cruiser Prado с пробегом.\nВозможен тест-драйв? [обязательная тема]\nНа машине рыжики есть? [обязательная тема]'
        s.context={'subjectTitle':'Toyota Land Cruiser Prado','customerNeed':'Покупка автомобиля с пробегом.'}
        if name=='conflicting_feed':s.context['subjectDescription']='Не участвовал в ДТП, зелёный отчёт.'
        first,rust=fixture.keys
        c.texts[first]='Возможен тест-драйв?';c.texts[rust]='На машине рыжики есть?'
        for row in s.evidence.memory.topics.required:row['question']=c.texts[row['key']]
        fixture.confirmed_booking();c.answers[first]={'status':'answered'}
        if name!='compound':c.answers[rust]={'status':'answered'}
        await c.speak(rust);fixture.phone_complete(c.last_clip['response_id'])
        c.player.queue_frame.reset_mock();s.evidence.turn=2
        before=dict(s.evidence.memory.facts);context_before=deepcopy(s.context);s.evidence.memory.user(text,2)
        await c.handle(text,2,c.epoch)
        actual=(c.last_meaning or {}).get('accident_disclosure',False)
        replies=[call.args[0].text for call in c.player.queue_frame.call_args_list]
        expected_reaction=expected
        visit_preserved=s.evidence.memory.facts==before and c.visit_confirmed
        feed_preserved=s.context==context_before
        ok=actual==expected and visit_preserved and feed_preserved
        if expected_reaction:ok=ok and any('предупредили про ДТП' in row for row in replies) and s.playback.finish_requested
        if not expected:ok=ok and not any('предупредили про ДТП' in row for row in replies)
        return dict(name=name,expected=expected,actual=actual,ok=ok,replies=replies,meaning=c.last_meaning,
            visit_preserved=visit_preserved,feed_preserved=feed_preserved,
            decision=next((e.get('answers',{}).get('accident_disclosure') for e in s.evidence.events if e['event']=='semantic_interpretation'),None))
    except Exception as exc:return dict(name=name,ok=False,error=type(exc).__name__)
    finally:
        await fixture.asyncTearDown();fixture.doCleanups()


async def main():
    parser=argparse.ArgumentParser();parser.add_argument('--case',action='append')
    parser.add_argument('--allow-private-source',action='store_true',help='Use only after explicit user approval for the diagnostic-derived feed text')
    args=parser.parse_args()
    if args.case and set(args.case)-{row[0] for row in CASES}:parser.error('Unknown case')
    if args.case and 'conflicting_feed' in args.case and not args.allow_private_source:
        parser.error('Diagnostic-derived feed text needs explicit user authorization and --allow-private-source')
    rows=[]
    for case in [row for row in CASES if (row[0] in args.case if args.case else args.allow_private_source or row[0]!='conflicting_feed')]:
        row=await run_case(*case);rows.append(row)
        print(json.dumps({k:v for k,v in row.items() if k not in ('meaning','decision')},ensure_ascii=False),flush=True)
    root=Path(os.environ.get('PIPECAT_LOG_DIR','/data/logs'));root.mkdir(parents=True,exist_ok=True)
    path=root/('accident-notice-'+uuid4().hex+'.json')
    report=dict(version=SEMANTIC_VERSION,phone_calls=0,audio='mocked; no uploads',cases=rows,passed=all(row['ok'] for row in rows))
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2));path.chmod(0o600)
    print(json.dumps(dict(report=str(path),passed=report['passed']),ensure_ascii=False))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':asyncio.run(main())
