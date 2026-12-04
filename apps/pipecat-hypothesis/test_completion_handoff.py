"""A sufficiency reply leaves room for the manager before discussing a visit."""
import asyncio
import unittest

import test_semantic_controller as fixtures


class CompletionHandoffTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown
    run_turn=fixtures.SemanticTests.run_turn
    phone_complete=fixtures.SemanticTests.phone_complete
    confirmed_booking=fixtures.SemanticTests.confirmed_booking

    async def test_call_1647_vehicle_questions_complete_does_not_immediately_ask_about_visit(self):
        self.c.started=True;self.c.answers={key:{'status':'answered'} for key in self.keys}
        await self.run_turn('Я ответила на все ваши вопросы?',question_status='sufficiency')
        self.assertIn('по автомобилю',self.c.last_clip['text'].lower())
        self.phone_complete(self.c.last_clip['response_id'])
        await asyncio.sleep(.04)
        self.assertEqual(self.c.player.queue_frame.await_count,1)

    async def test_confirmed_visit_keeps_the_plain_sufficiency_reply(self):
        self.confirmed_booking();self.c.answers={key:{'status':'answered'} for key in self.keys}
        await self.run_turn('Я ответила на все ваши вопросы?',question_status='sufficiency')
        self.assertEqual(self.c.last_clip['text'],self.c.texts['questions_answered'])
