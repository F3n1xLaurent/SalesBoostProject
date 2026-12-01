"""Buyer legal status and beneficiary are independent questions."""
import asyncio
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import test_semantic_controller as fixtures
from turn_meaning import payload, interpret


class BuyerStatusTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.SemanticTests.asyncSetUp
    asyncTearDown = fixtures.SemanticTests.asyncTearDown
    phone_complete = fixtures.SemanticTests.phone_complete
    run_turn = fixtures.SemanticTests.run_turn

    async def test_private_buyer_question_is_not_answered_with_for_myself(self):
        self.c.started = True
        await self.run_turn('Покупку планируете как частное или юридическое лицо?',
            buyer_status_request='only', reply_focus='beneficiary', other_questions=True)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text, 'Как частное лицо.')
        self.assertEqual(self.c.last_meaning['reply_focus'], 'buyer_status')
        self.assertFalse(self.c.llm.request_turns)

    async def test_buyer_role_with_a_visit_confirmation_answers_before_continuing(self):
        self.c.started = True
        self.c.visit.update('Завтра в 10:00.', 1)
        self.c.visit.offered = self.c.visit.proposal()
        self.c.visit_offer_response_id = 'offer'
        await self.run_turn('Да, ждём завтра в десять. Как частное или юридическое лицо?',
            buyer_status_request='only', reply_focus='beneficiary', visit='accept', acceptance_scope='explicit_visit')
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text, 'Как частное лицо.')
        self.assertFalse(self.s.playback.finish_requested)
        self.phone_complete(self.c.last_clip['response_id'])
        await asyncio.sleep(.05)
        self.assertEqual(self.c.player.queue_frame.await_count, 2)

    async def test_corporate_need_is_not_overridden_by_the_default_private_buyer(self):
        self.c.started = True
        self.s.context['customerNeed'] = 'Оформление на юридическое лицо для нужд организации.'
        await self.run_turn('Как частное лицо обращаетесь или от организации?',
            buyer_status_request='only', reply_focus='beneficiary', other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)
        self.assertIn('правовой статус', self.c.fallback_goal)

    async def test_mixed_legal_status_and_beneficiary_both_reach_the_renderer(self):
        self.c.started = True
        await self.run_turn('Вы частное лицо? Для кого подбираете машину?',
            buyer_status_request='mixed', reply_focus='beneficiary', other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)
        self.assertNotEqual(self.c.last_meaning['reply_focus'], 'beneficiary')

    async def test_a_real_beneficiary_question_keeps_its_answer_path(self):
        self.c.started = True
        await self.run_turn('Для кого подбираете машину?', reply_focus='beneficiary', other_questions=True)
        self.assertEqual(self.c.last_meaning['reply_focus'], 'beneficiary')
        self.assertIn('ДЛЯ КОГО', self.c.fallback_goal)

    async def test_an_unfinished_role_question_still_waits(self):
        await self.run_turn('Покупку планируете как частное или',
            buyer_status_request='only', control='fragment')
        self.c.player.queue_frame.assert_not_awaited()
        self.assertFalse(self.c.llm.request_turns)

    async def test_specific_role_decision_beats_conflicting_generic_beneficiary(self):
        text = 'Покупку планируете как частное или юридическое лицо?'
        body = payload(self.c, text)
        answers = {key: {'choice': next(iter(q['criteria'])), 'probabilities': {next(iter(q['criteria'])): .99}}
                   for key, q in body['questions'].items()}
        for key, value in {'buyer_status_request': 'only', 'reply_focus': 'beneficiary', 'name': 'no', 'subject': 'no', 'visit': 'none', 'visit_request': 'none'}.items():
            answers[key] = {'choice': value, 'probabilities': {value: .99}}
        self.c.http.post = AsyncMock(return_value=SimpleNamespace(
            raise_for_status=lambda: None, json=lambda: {'answers': answers}))
        with patch.dict(os.environ, {'PROXYAPI_API_KEY': 'test'}):
            result = await interpret(self.c, text)
        self.assertEqual(result['reply_focus'], 'buyer_status')
        self.assertTrue(result['other_questions'])
        self.assertFalse(result['next_question'])
