"""Short receipts must not cut a synthesized availability opening."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock,patch

import test_semantic_controller as fixtures
from pipeline import GatedRealtime,Turn


class IntroReceiptTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown

    async def test_call_1626_receipt_during_virtual_opening_does_not_restart_the_model(self):
        self.c.opening_sent=False
        await self.c.speak('opening_body');identifier=self.c.last_question['response_id']
        self.s.evidence.memory.topics.required=[r for r in self.s.evidence.memory.topics.required if r['key']!=self.c.opening_topic]
        self.s.evidence.delivery.segment('intro',identifier);self.s.playback.pending.add('intro')
        turn=Turn(True,280.62,number=2,question=dict(self.c.last_question),question_audio_sending=True)
        self.monitor.turn=turn;self.s.evidence.turn=2;self.c.receive_batch=Mock()
        llm=GatedRealtime(self.s,self.monitor,api_key='test');self.c.llm=llm
        llm.send_client_event=AsyncMock();llm._handle_interruption=AsyncMock()
        llm.broadcast_frame=AsyncMock(side_effect=lambda *args:self.c.serializer.queue_cleared_event.set())
        with patch.object(GatedRealtime.__bases__[0],'handle_evt_input_audio_transcription_completed',new=AsyncMock()):
            await llm.accept_transcript(SimpleNamespace(item_id='receipt',transcript='Понял.'),turn,True)
        llm._handle_interruption.assert_not_awaited();llm.broadcast_frame.assert_not_awaited()
        self.c.receive_batch.assert_not_called();self.assertIn('intro',self.s.playback.pending)
        self.assertNotIn(self.c.opening_topic,self.c.answers)

    async def test_opening_receipt_does_not_hide_real_questions_or_answers(self):
        self.c.opening_sent=False;await self.c.speak('opening_body')
        turn=Turn(True,300,question=dict(self.c.last_question),question_audio_sending=True)
        for text in ('Понял.','Поняла вас.','Знаю.'):
            self.assertTrue(self.c.ignores_opening_fragment(text,turn),text)
        for text in ('Понял, какая машина?','Знаю, она уже продана.','Нет.','Стоп.'):
            self.assertFalse(self.c.ignores_opening_fragment(text,turn),text)
        turn.question_audio_sending=False
        self.assertFalse(self.c.ignores_opening_fragment('Понял.',turn))
