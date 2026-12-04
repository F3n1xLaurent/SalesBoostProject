"""An uncertain fragment is not evidence that the employee checks the line."""
import unittest

import test_semantic_controller as fixtures


class AttentionMeaningTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown
    run_turn=fixtures.SemanticTests.run_turn
    phone_complete=fixtures.SemanticTests.phone_complete
    confirmed_booking=fixtures.SemanticTests.confirmed_booking

    async def test_call_1623_problem_fragment_requests_repetition_not_connection_confirmation(self):
        self.c.started=True
        await self.c.speak(self.keys[0]);self.phone_complete(self.c.last_clip['response_id'])
        self.c.player.queue_frame.reset_mock()
        await self.run_turn('Проблем?',control='attention')
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,self.c.texts['stt_repair'])
        self.assertEqual(self.c.player.queue_frame.await_count,1)
        self.assertEqual(self.c.asked[self.keys[0]],1)
        self.assertFalse(self.c.llm.request_turns)

    async def test_genuine_line_check_still_gets_an_audible_reply(self):
        self.confirmed_booking()
        await self.run_turn('Иван, вас не слышно.',control='attention')
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,self.c.texts['resume'])

    async def test_mixed_question_is_answered_despite_conflicting_attention_label(self):
        self.c.started=True
        await self.run_turn('Алло, для кого подбираете?',control='attention',other_questions=True,reply_focus='beneficiary')
        self.assertTrue(self.c.llm.request_turns)
        self.c.player.queue_frame.assert_not_awaited()
