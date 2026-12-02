"""A named invitation to continue does not cancel the caller's speech."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,Mock,patch

import test_semantic_controller as fixtures
from pipeline import GatedRealtime,Turn
from policy import is_audio_handoff_cue


class HandoffAddressTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown

    async def test_call_1629_named_listening_cue_does_not_cut_toyota(self):
        self.s.evidence.memory.name='Михаил';self.s.playback.generated=True
        turn=Turn(True,917.4,number=2);self.monitor.turn=turn;self.s.evidence.turn=2
        self.c.receive_batch=Mock()
        llm=GatedRealtime(self.s,self.monitor,api_key='test');self.c.llm=llm
        llm.send_client_event=AsyncMock();llm._handle_interruption=AsyncMock()
        llm.broadcast_frame=AsyncMock(side_effect=lambda *args:self.c.serializer.queue_cleared_event.set())
        with patch.object(GatedRealtime.__bases__[0],'handle_evt_input_audio_transcription_completed',new=AsyncMock()):
            await llm.accept_transcript(SimpleNamespace(item_id='handoff',transcript='Да, Михаил, я вас слушаю.'),turn,True)
        llm._handle_interruption.assert_not_awaited();llm.broadcast_frame.assert_not_awaited()
        self.c.receive_batch.assert_not_called();self.assertFalse(turn.interrupted)

    def test_addressed_cue_does_not_hide_added_questions_or_sustained_speech(self):
        self.assertTrue(is_audio_handoff_cue('Да, Михаил, я вас слушаю.',917.4,'Михаил'))
        self.assertTrue(is_audio_handoff_cue('Михаил, говорите, пожалуйста.',900,'Михаил'))
        for text in ('Да, Михаил, я вас слушаю. Какая машина?', 'Стоп, Михаил.', 'Михаил, для кого?'):
            self.assertFalse(is_audio_handoff_cue(text,900,'Михаил'),text)
        self.assertFalse(is_audio_handoff_cue('Да, Михаил, я вас слушаю.',2000,'Михаил'))
