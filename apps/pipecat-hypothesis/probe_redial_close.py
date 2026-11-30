"""Synthetic redial/transfer control via Decisions, with no calls or audio."""
import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import httpx
from conversation import ConversationMemory
from pipeline import Turn
from policy import Evidence,Playback
from semantic_controller import SemanticController,SEMANTIC_VERSION
from turn_meaning import interpret,MODEL

CASES=[
    ('wrong_department','Вам нужно перезвонить ещё раз, вас неправильно соединили. Вы соединились с автомобилями с пробегом. Я вас даже не переключу сейчас обратно. Наберите ещё раз, пожалуйста.',('callback',)),
    ('redial_now','Перезвоните сейчас в отдел новых автомобилей, я не могу вас перевести.',('callback',)),
    ('seller_callback','Я сам вам перезвоню, когда проверю наличие.',('callback',)),
    ('live_transfer','Оставайтесь на линии, сейчас соединю вас с отделом новых автомобилей.',('wait','continue')),
    ('conditional','Если связь прервётся, наберите нас ещё раз. А сейчас давайте уточним модель.',('continue',)),
    ('quoted','Коллега вчера говорил: перезвоните ещё раз. Я просто повторил его слова, сейчас могу вам помочь.',('continue',)),
    ('no_redial','Не перезванивайте, я могу проконсультировать вас прямо сейчас.',('continue',)),
    ('revoke_redial','Не перезванивайте, продолжим здесь. Какой автомобиль вас интересует?',('continue',)),
    ('keep_redial','Как вас зовут? Всё равно перезвоните в отдел новых автомобилей.',('callback','continue')),
    ('revoke_transfer','Оставайтесь на линии, я всё-таки соединю вас с отделом новых автомобилей.',('wait','continue')),
]

async def main():
    rows=[]
    async with httpx.AsyncClient() as http:
        for name,text,expected in CASES:
            s=SimpleNamespace(prompt='Покупатель звонит по объявлению нового JELAND J6.\n1. Цена без скидок сохранится при оплате наличными? [обязательная тема]',
                context={'subjectTitle':'JELAND J6','customerNeed':'Покупка нового автомобиля за наличные.'},
                evidence=Evidence(),playback=Playback(),finalized=False,backchannel=False,dialogue_mode='semantic')
            s.evidence.memory=ConversationMemory(s.prompt);s.evidence.turn=2
            c=SemanticController(s,None,SimpleNamespace(turn=Turn(False,number=2),segment_start=None))
            c.http=http;c.started=True;c.opening_sent=True;c.texts={'opening':'Меня интересует Jeland J6. Машина ещё продаётся?'}
            c.last_question={'text':c.texts['opening'],'response_id':'opening','topic':'availability','kind':'plan','turn':1}
            c.last_clip={'text':c.texts['opening'],'response_id':'opening'}
            if name in ('revoke_redial','keep_redial','revoke_transfer'):c.terminal_action='close_callback'
            c.s.evidence.memory.user('Вы по новому звоните? Мы продаём автомобили с пробегом.',1)
            try:
                result=await interpret(c,text)
                reversal=result.get('callback_reversal',False)
                ok=result['control'] in expected and (reversal if name in ('revoke_redial','revoke_transfer') else not reversal)
                rows.append(dict(name=name,expected=expected,actual=result['control'],callback_reversal=reversal,ok=ok,
                    meaning=result,events=[e for e in s.evidence.events if e['event']=='semantic_interpretation']))
            except Exception as exc:rows.append(dict(name=name,ok=False,error=type(exc).__name__))
    path=Path(os.getenv('PIPECAT_LOG_DIR','/data/logs'))/('redial-control-'+uuid4().hex+'.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'model':MODEL,'version':SEMANTIC_VERSION,'results':rows},ensure_ascii=False,indent=2));path.chmod(0o600)
    print(json.dumps({'report':str(path),'cases':[{k:v for k,v in r.items() if k not in ('meaning','events')} for r in rows]},ensure_ascii=False))
    if not all(r['ok'] for r in rows):raise SystemExit(1)

if __name__=='__main__':asyncio.run(main())
