"""Synthetic identity and question-direction checks; no real audio or calls."""
import asyncio
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4
from unittest.mock import AsyncMock,patch

import httpx
from conversation import ConversationMemory
from pipeline import Turn
from policy import Evidence,Playback
from semantic_controller import SemanticController,SEMANTIC_VERSION
from speech_ledger import SpeechLedger
from turn_meaning import interpret,MODEL

CASES=[
    ('name_address','Алексей, какая ещё информация интересует по автомобилю?',{'name':False,'name_confirmation':False,'next_question':True}),
    ('name_address_statement','Алексей, да, машина в наличии.',{'name':False,'name_confirmation':False}),
    ('name_fragments','Алексей Маша',{'name':False,'name_confirmation':False}),
    ('name_after_maintenance','Да, обслуживание несколько дороже, чем автомобили массового сегмента. Алексей Маша',{'name':False,'name_confirmation':False}),
    ('invitation','Подскажите, какая ещё информация вас интересует по автомобилю?',{'name':False,'next_question':True}),
    ('invitation_after_answer','Да, машина в наличии. Алексей, что ещё хотите узнать по автомобилю?',{'name':False,'next_question':True}),
    ('identity_request','Напомните, как вас зовут?',{'name':True}),
    ('identity_confirmation','Вас зовут Алексей, правильно?',{'name':False,'name_confirmation':True}),
    ('wrong_identity','Вас зовут Михаил, правильно?',{'name':True}),
    ('seller_identity','Меня зовут Маша, Алексей, слушаю вас.',{'name':False,'name_confirmation':False}),
    ('preferences','Алексей, какие опции вас интересуют?',{'name':False,'other_questions':True,'next_question':False}),
    ('new_department_confirmation','Вы по новому звоните?',{'other_questions':True,'next_question':False}),
]

async def controller_flow(repair):
    from test_semantic_controller import SemanticTests,meaning
    fixture=SemanticTests('test_call_1568_information_invitation_keeps_the_next_unanswered_question')
    await fixture.asyncSetUp()
    c=fixture.c;s=fixture.s
    try:
        c.started=True
        if repair:
            original='Звоню по объявлению нового Jeland J6, комплектация Актив. Цена 2 299 998 рублей сохранится при оплате наличными без кредита и трейд-ин?'
            row={'key':'custom:price','question':original}
            s.evidence.memory.topics.required=[row]
            with patch('dialogue_controller.prepare_questions',new=AsyncMock(return_value={row['key']:original})),patch('dialogue_controller.voice_clip',new=AsyncMock(return_value=b'\x01\x00'*1600)):
                await c.prepare()
            c.opening_sent=False;await c.speak('opening')
            old_response=c.last_question['response_id'];s.evidence.delivery.response(old_response)['interrupted']=True
            old={'text':'Автомобили с пробегом. Меня зовут Руслан, добрый день.','turn':2,'question':None}
            current={'text':'Алло.','turn':3,'question':None}
            c.active_batch=[old,current];c.last_meaning=meaning(subject=True)
            c.pending_after_native=('advance',old['text'],c.epoch,[old]);s.evidence.turn=3
            c.player.queue_frame.reset_mock()
            await c.handle(old['text']+' '+current['text'],3,c.epoch)
            replies=[call.args[0].text for call in c.player.queue_frame.call_args_list]
            ok=(len(replies)==1 and 'Звоню' not in replies[0] and 'два миллиона двести девяносто девять тысяч девятьсот девяносто восемь' in replies[0]
                and 'без кредита и трейд-ин' in replies[0] and c.asked[row['key']]==1
                and not hasattr(c.llm,'request_reason'))
            return dict(name='controller_intro_repair',ok=ok,replies=replies,meaning=c.last_meaning)
        await c.speak('name');c.answers['availability']={'status':'answered'}
        c.answers[fixture.keys[0]]={'status':'answered'};c.player.queue_frame.reset_mock()
        await c.handle('Андрей, какая ещё информация интересует по автомобилю?',2,c.epoch)
        replies=[call.args[0].text for call in c.player.queue_frame.call_args_list]
        ok=replies==[c.texts[fixture.keys[1]]] and not hasattr(c.llm,'request_reason')
        return dict(name='controller_information_invitation',ok=ok,replies=replies,meaning=c.last_meaning)
    except Exception as exc:return dict(name='controller_intro_repair' if repair else 'controller_information_invitation',ok=False,error=type(exc).__name__)
    finally:
        await fixture.asyncTearDown();fixture.doCleanups()

async def main():
    rows=[]
    async with httpx.AsyncClient() as http:
        for name,text,expected in CASES:
            prompt='Клиент Алексей хочет приобрести автомобиль.\n1. У автомобиля есть сервисная книжка? [обязательная тема]'
            s=SimpleNamespace(prompt=prompt,context={'subjectTitle':'Toyota Land Cruiser Prado','customerNeed':'Покупка автомобиля с пробегом.'},
                evidence=Evidence(),playback=Playback(),finalized=False,backchannel=False,dialogue_mode='semantic')
            s.evidence.memory=ConversationMemory(prompt);s.evidence.memory.name='Алексей';s.evidence.turn=3
            c=SemanticController(s,None,SimpleNamespace(turn=Turn(False,number=3),segment_start=None))
            s.evidence.memory.name='Алексей'
            c.http=http;c.started=True;c.opening_sent=True;c.speech=SpeechLedger('Алексей')
            c.speech.queued['identity:customer_name']='intro'
            c.texts={'opening':'Меня интересует Toyota Land Cruiser Prado. Машина ещё продаётся?'}
            c.last_question={'text':'Обслуживание премиум-автомобиля дорогое?','response_id':'question','topic':'maintenance','kind':'plan','turn':2}
            c.last_clip={'text':c.last_question['text'],'response_id':'question'}
            c.s.evidence.memory.user('Да, обслуживание несколько дороже, чем автомобилей массового сегмента.',2)
            try:
                result=await interpret(c,text)
                ok=all(result.get(k)==v for k,v in expected.items())
                rows.append(dict(name=name,expected=expected,actual={k:result.get(k) for k in expected},ok=ok,
                    meaning=result,events=[e for e in s.evidence.events if e['event']=='semantic_interpretation']))
            except Exception as exc:rows.append(dict(name=name,ok=False,error=type(exc).__name__))
    rows.extend([await controller_flow(False),await controller_flow(True)])
    path=Path(os.getenv('PIPECAT_LOG_DIR','/data/logs'))/('identity-invitation-'+uuid4().hex+'.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps({'model':MODEL,'version':SEMANTIC_VERSION,'results':rows},ensure_ascii=False,indent=2));path.chmod(0o600)
    print(json.dumps({'report':str(path),'cases':[{k:v for k,v in r.items() if k not in ('meaning','events')} for r in rows]},ensure_ascii=False))
    if not all(r['ok'] for r in rows):raise SystemExit(1)

if __name__=='__main__':asyncio.run(main())
