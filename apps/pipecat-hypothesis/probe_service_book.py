"""Synthetic service-book turn sequence; real Decisions, mocked audio/phone."""
import asyncio
import json
import os
from pathlib import Path
from uuid import uuid4

from pipeline import Turn
from test_semantic_controller import SemanticTests
from semantic_controller import SEMANTIC_VERSION


async def main():
    fixture=SemanticTests('test_call_1571_receipt_is_not_evidence_that_a_service_book_exists')
    await fixture.asyncSetUp()
    c=fixture.c;s=fixture.s
    report={'version':SEMANTIC_VERSION,'scope':'synthetic text; real Decisions; mocked audio/phone','steps':[]}
    try:
        book,accidents=fixture.keys
        c.texts[book]='У автомобиля есть сервисная книжка?'
        c.texts[accidents]='Подскажите, ДТП не было?'
        for row in s.evidence.memory.topics.required:row['question']=c.texts[row['key']]
        c.started=True;c.interruption_resume_wait=.01
        await c.speak(book)
        original=c.last_question['response_id'];s.evidence.delivery.response(original)['interrupted']=True
        c.player.queue_frame.reset_mock();s.evidence.turn=2;fixture.monitor.turn=Turn(False,number=2)
        s.evidence.memory.user('Отлично.',2)
        await c.handle('Отлично.',2,c.epoch);await asyncio.sleep(.08)
        replies=[call.args[0].text for call in c.player.queue_frame.call_args_list]
        receipt_ok=(book not in c.answers and not c.asked.get(accidents) and replies==[c.texts[book]]
            and c.asked[book]==1 and not hasattr(c.llm,'request_reason'))
        report['steps'].append(dict(name='receipt_restores_book_without_dtp',ok=receipt_ok,replies=replies,meaning=c.last_meaning))
        fixture.phone_complete(c.last_question['response_id'])
        await c.new_input();s.evidence.turn=3;fixture.monitor.turn=Turn(False,number=3)
        s.evidence.memory.user('Да, сервисная книжка есть, все ТО проходили вовремя.',3)
        c.player.queue_frame.reset_mock()
        await c.handle('Да, сервисная книжка есть, все ТО проходили вовремя.',3,c.epoch)
        fact_registered=c.answers.get(book,{}).get('status')=='answered'
        if c.pending_after_native and c.pending_after_native[0]=='advance':
            # The renderer/phone are mocked, not an extra external voice call.
            # Its reaction must finish on the phone before the next question.
            c.llm.spoken_text['reaction']='Понятно.'
            s.evidence.delivery.response('reaction').update(generated_done=True,tts_done=True)
            s.evidence.delivery.segment('reaction-tag','reaction')
            await c.fallback_done('reaction');await asyncio.sleep(.03)
            report['steps'].append(dict(name='no_dtp_before_reply_phone_ack',ok=fact_registered and not c.player.queue_frame.call_args_list))
            fixture.phone_complete('reaction');await asyncio.sleep(.04)
        replies=[call.args[0].text for call in c.player.queue_frame.call_args_list]
        fact_ok=(fact_registered and replies==[c.texts[accidents]] and c.asked.get(accidents)==1)
        report['steps'].append(dict(name='actual_book_answer_then_dtp',ok=fact_ok,replies=replies,meaning=c.last_meaning))
        report['passed']=all(row['ok'] for row in report['steps'])
    except Exception as exc:report.update(passed=False,error=type(exc).__name__)
    finally:
        await fixture.asyncTearDown();fixture.doCleanups()
    path=Path(os.environ.get('PIPECAT_LOG_DIR','/data/logs'))/('service-book-flow-'+uuid4().hex+'.json')
    path.parent.mkdir(parents=True,exist_ok=True)
    path.write_text(json.dumps(report,ensure_ascii=False,indent=2));path.chmod(0o600)
    print(json.dumps(dict(report=str(path),passed=report['passed'],steps=[{k:v for k,v in row.items() if k!='meaning'} for row in report['steps']]),ensure_ascii=False))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':asyncio.run(main())
