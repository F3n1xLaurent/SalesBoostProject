"""Call 1589: handing the floor back must not clear the buyer's answer."""
import asyncio
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import test_semantic_controller as fixtures
from pipeline import GatedRealtime, Turn, TurnMonitor


class AudioHandoffTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.SemanticTests.asyncSetUp
    asyncTearDown = fixtures.SemanticTests.asyncTearDown
    phone_complete = fixtures.SemanticTests.phone_complete

    async def setup_overlap(self, duration=1194.56, finished=True):
        self.c.cancel_continuation()
        self.s.evidence.delivery.responses.pop('native',None)
        self.c.started = True
        self.c.inputs.add('Почему выбрали эту модель?', 1)
        source = self.c.inputs.snapshot()
        self.c.fallback_turn = 1
        self.c.pending_after_native = ('advance', source[0]['text'], self.c.epoch, source)
        self.c.native_input_epoch = self.c.epoch
        self.s.evidence.turn = 2
        self.monitor.turn = Turn(True, duration, number=2)
        llm = GatedRealtime(self.s, self.monitor, api_key='test')
        self.c.llm = llm
        llm.response_id = 'native'
        llm.audit_responses['native'] = {'reason': 'controller_fallback', 'turn': 1}
        llm.spoken_text['native'] = 'Мне важны полный привод и удобные сиденья.'
        if finished:
            llm.finalized_responses.add('native')
        self.s.evidence.delivery.response('native').update(generated_done=finished, tts_done=True)
        self.s.evidence.delivery.segment('native-tag', 'native')
        self.s.playback.pending.add('native-tag')
        llm.send_client_event = AsyncMock()
        llm._handle_interruption = AsyncMock()
        async def clear(*args):
            self.c.serializer.queue_cleared_event.set()
        llm.broadcast_frame = AsyncMock(side_effect=clear)
        self.c.receive_batch = Mock()
        await self.c.new_input()
        return llm

    async def accept(self, llm, text):
        with patch.object(GatedRealtime.__bases__[0], 'handle_evt_input_audio_transcription_completed', new=AsyncMock()):
            await llm.accept_transcript(SimpleNamespace(item_id='cue', transcript=text), self.monitor.turn, True)

    async def test_apology_for_interrupting_does_not_cancel_the_answer(self):
        llm = await self.setup_overlap()
        await self.accept(llm, 'Извините, что перебила.')
        llm._handle_interruption.assert_not_awaited()
        llm.broadcast_frame.assert_not_awaited()
        self.c.receive_batch.assert_not_called()
        self.assertEqual(self.c.native_input_epoch, self.c.epoch)

    async def test_continue_and_latin_hello_do_not_regenerate_the_same_answer(self):
        for text, duration in (('Продолжайте, пожалуйста.', 735.97), ('Hallo', 403.96),
                               ('Так, давайте отличный вопрос.', 1398.14)):
            with self.subTest(text=text):
                llm = await self.setup_overlap(duration)
                await self.accept(llm, text)
                llm._handle_interruption.assert_not_awaited()
                self.c.receive_batch.assert_not_called()
                self.assertEqual(self.c.inputs.snapshot()[0]['text'], 'Почему выбрали эту модель?')

    async def test_done_before_the_cue_transcript_restores_the_completion_callback(self):
        llm = await self.setup_overlap()
        await self.accept(llm, 'Извините, что перебила.')
        self.assertIsNotNone(self.c.pending_continuation)
        self.assertEqual(self.c.pending_continuation['response_id'], 'native')
        self.assertEqual(self.c.pending_continuation['epoch'], self.c.epoch)
        self.c.player.queue_frame.assert_not_awaited()
        self.phone_complete('native')
        self.s.playback.pending.discard('native-tag')
        await asyncio.sleep(.05)
        self.assertFalse(self.c.inputs.snapshot())
        self.assertEqual(self.c.player.queue_frame.await_count, 1)

    async def test_done_after_the_cue_transcript_keeps_the_original_callback(self):
        llm = await self.setup_overlap(finished=False)
        await self.accept(llm, 'Продолжайте, пожалуйста.')
        self.assertIsNone(self.c.pending_continuation)
        self.assertTrue(self.c.accepts_native_completion('native', llm.audit_responses['native']))
        await self.c.fallback_done('native')
        self.assertIsNotNone(self.c.pending_continuation)

    async def test_repeated_completion_notification_does_not_replace_the_continuation(self):
        llm = await self.setup_overlap()
        await self.accept(llm, 'Продолжайте, пожалуйста.')
        continuation = self.c.pending_continuation
        await self.c.fallback_done('native')
        self.assertIs(self.c.pending_continuation, continuation)

    async def test_interrupted_response_is_not_restored_after_a_listening_cue(self):
        llm = await self.setup_overlap()
        self.s.evidence.delivery.response('native')['interrupted'] = True
        await self.accept(llm, 'Продолжайте, пожалуйста.')
        self.assertIsNone(self.c.pending_continuation)

    async def test_new_question_stop_and_explicit_audio_repair_still_interrupt(self):
        for text in ('Стоп.', 'Алло, вас не слышно.', 'Извините, какой год машины?',
                     'Продолжайте, но сначала уточните комплектацию.'):
            with self.subTest(text=text):
                llm = await self.setup_overlap(600)
                await self.accept(llm, text)
                llm._handle_interruption.assert_awaited_once()
                self.c.receive_batch.assert_called_once()

    async def test_a_real_answer_is_not_treated_as_a_listening_cue(self):
        llm = await self.setup_overlap(500)
        await self.accept(llm, 'Да.')
        self.c.receive_batch.assert_called_once()

    async def test_hello_without_an_active_answer_remains_a_connection_check(self):
        llm = await self.setup_overlap(400)
        self.s.playback.pending.clear()
        self.c.pending_after_native = None
        await self.accept(llm, 'Алло.')
        self.c.receive_batch.assert_called_once()

    async def test_timer_allows_the_recorded_apology_to_finish_before_cancelling(self):
        self.s.interruption_ms = 850
        monitor = TurnMonitor(self.s)
        monitor.turn = Turn(True, number=2)
        monitor.segment_start = 1.
        monitor.interrupt = AsyncMock()
        self.s.playback.generated = True
        async def advance(seconds):
            # 1194.56 ms of speech plus Silero's 200 ms stop window.
            if seconds >= 1.395:
                monitor.segment_start = None
        with patch('pipeline.asyncio.sleep', new=advance):
            await monitor.sustained()
        monitor.interrupt.assert_not_awaited()

    async def test_continuous_speech_still_interrupts_without_waiting_for_stt(self):
        self.s.interruption_ms = 850
        monitor = TurnMonitor(self.s)
        monitor.turn = Turn(True, number=2)
        monitor.segment_start = 1.
        monitor.interrupt = AsyncMock()
        self.s.playback.generated = True
        with patch('pipeline.asyncio.sleep', new=AsyncMock()):
            await monitor.sustained()
        monitor.interrupt.assert_awaited_once()

    def test_explicit_longer_threshold_and_other_dialogue_modes_are_preserved(self):
        from policy import sustained_interruption_ms
        self.s.interruption_ms = 3000
        self.assertEqual(sustained_interruption_ms(self.s), 3000)
        self.s.interruption_ms = 850
        self.s.dialogue_mode = 'legacy'
        self.assertEqual(sustained_interruption_ms(self.s), 850)

