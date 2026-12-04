"""A recognised invitation to speak can finish without cancelling the opening."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch

import test_semantic_controller as fixtures
from pipeline import GatedRealtime,Turn,TurnMonitor


class OpeningHandoffTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown

    async def test_call_1641_known_handoff_partial_defers_sustained_cancel(self):
        self.c.opening_sent=False;await self.c.speak('opening_body')
        identifier=self.c.last_question['response_id']
        self.s.evidence.delivery.segment('intro',identifier);self.s.playback.pending.add('intro')
        monitor=TurnMonitor(self.s);self.c.monitor=monitor
        monitor.turn=Turn(True,number=2,question=dict(self.c.last_question),question_audio_sending=True)
        monitor.segment_start=1.;monitor.interrupt=AsyncMock()
        llm=GatedRealtime(self.s,monitor,api_key='test');self.c.llm=llm
        llm.items['partial']=(monitor.turn,True)
        await llm._handle_evt_input_audio_transcription_delta(SimpleNamespace(item_id='partial',delta='Я вас слушаю, говорите'))
        calls=[]
        async def advance(seconds):
            calls.append(seconds)
            if len(calls)==2:monitor.segment_start=None
        with patch('pipeline.asyncio.sleep',new=advance):await monitor.sustained()
        monitor.interrupt.assert_not_awaited()
        self.assertEqual(len(calls),2)
        monitor.turn.duration_ms=2307.77
        self.assertTrue(self.c.ignores_audio_handoff_cue('Слушаю, говорите Дилерский центр.',monitor.turn))

    async def test_a_real_question_after_listening_does_not_get_handoff_protection(self):
        self.c.opening_sent=False;await self.c.speak('opening_body')
        turn=Turn(True,number=2,question=dict(self.c.last_question),question_audio_sending=True)
        self.assertFalse(self.c.opening_handoff_partial('Я вас слушаю, какая машина?',turn))
