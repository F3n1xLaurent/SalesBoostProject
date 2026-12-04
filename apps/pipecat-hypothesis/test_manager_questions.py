"""Regressions for answering the employee before navigating the call plan."""
import asyncio
import json
import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import test_semantic_controller as fixtures
from turn_meaning import payload, interpret
from customer_legend import calling_number_suffix


class ManagerQuestionTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.SemanticTests.asyncSetUp
    asyncTearDown = fixtures.SemanticTests.asyncTearDown
    phone_complete = fixtures.SemanticTests.phone_complete
    confirmed_booking = fixtures.SemanticTests.confirmed_booking
    run_turn = fixtures.SemanticTests.run_turn
    run_identity_turn = fixtures.SemanticTests.run_identity_turn

    async def buffered_answer_then_new_question(self, complete):
        self.c.started = True
        old = 'Для кого выбираете машину?'
        self.c.inputs.add(old, 1)
        self.c.active_batch = self.c.inputs.snapshot()
        await self.run_turn(old, other_questions=True, reply_focus='beneficiary')
        self.c.llm.spoken_text['personal-answer'] = 'Для отца.'
        if complete:
            self.phone_complete('personal-answer')
        await self.c.fallback_done('personal-answer')
        # Speech starts before the continuation coroutine consumes the old
        # question; a completed telephone ACK already exists in the first case.
        await self.c.new_input()
        current = 'Где чаще планируете ездить: в городе или на трассе?'
        self.s.evidence.turn = 2
        self.c.inputs.add(current, 2)
        self.c.active_batch = self.c.inputs.snapshot()
        with patch('semantic_controller.interpret', new=AsyncMock(return_value=fixtures.meaning(
                other_questions=True, reply_focus='preferences'))) as model:
            await self.c.handle(old + ' ' + current, 2, self.c.epoch)
        return old, current, model.call_args.args[1]

    async def test_heard_answer_does_not_reinterpret_the_previous_employee_question(self):
        old, current, interpreted = await self.buffered_answer_then_new_question(True)
        self.assertEqual(interpreted, current)
        self.assertEqual([row['text'] for row in self.c.inputs.snapshot()], [current])

    async def test_unheard_answer_keeps_the_old_question_for_recovery(self):
        old, current, interpreted = await self.buffered_answer_then_new_question(False)
        self.assertEqual(interpreted, old + ' ' + current)

    def test_only_a_complete_numeric_outgoing_caller_id_supplies_a_suffix(self):
        self.assertEqual(calling_number_suffix('+7 (900) 000-42-42'), '4242')
        for value in (None, '', '4242', 'anonymous', 'user4242', '+79000004242@example.test'):
            self.assertIsNone(calling_number_suffix(value))

    async def test_known_calling_number_suffix_is_confirmed_naturally(self):
        self.c.started = True
        self.s.calling_number_suffix = '4242'
        await self.run_turn('Ваш номер заканчивается на сорок два сорок два?', contact_check='same', other_questions=True)
        reply = self.c.player.queue_frame.call_args.args[0].text
        self.assertIn('последние цифры верные', reply)
        self.assertFalse(self.c.llm.request_turns)

    async def test_number_cannot_be_confirmed_without_a_known_outgoing_number(self):
        self.c.started = True
        await self.run_turn('Номер заканчивается на сорок два сорок два?', contact_check='same', other_questions=True)
        reply = self.c.player.queue_frame.call_args.args[0].text
        self.assertIn('не вспомню', reply)
        self.assertNotIn('верные', reply)

    async def test_different_number_is_not_accepted(self):
        self.c.started = True
        self.s.calling_number_suffix = '4242'
        await self.run_turn('Номер заканчивается на двадцать два двадцать два?', contact_check='different', other_questions=True)
        self.assertIn('цифры другие', self.c.player.queue_frame.call_args.args[0].text)

    async def test_repeated_unknown_contact_check_gets_a_short_answer(self):
        self.c.started = True
        for text in ('Ваш контактный номер заканчивается на сорок два сорок два?',
                     'Полный номер: восемь девятьсот пятьдесят пять сто один сорок два сорок два.'):
            await self.run_turn(text, contact_check='unknown', other_questions=True)
            self.phone_complete(self.c.last_clip['response_id'])
            await self.c.new_input()
        self.assertEqual(self.c.player.queue_frame.await_count, 2)
        self.assertFalse(self.c.llm.request_turns)

    async def test_contact_and_another_question_still_require_a_complete_native_answer(self):
        self.c.started = True
        self.s.calling_number_suffix = '4242'
        await self.run_turn('Номер на сорок два сорок два? И машину для себя подбираете?',
                            contact_check='mixed', other_questions=True)
        self.assertTrue(self.c.llm.request_turns)
        self.assertEqual(json.loads(self.c.context_text().split('\n', 1)[1])['buyer_information']['calling_number_suffix'], '4242')

    async def test_vehicle_clarification_waits_for_the_original_availability_answer(self):
        self.c.started = True
        await self.c.speak('opening')
        opening = dict(self.c.last_question)
        self.phone_complete(opening['response_id'])
        self.c.player.queue_frame.reset_mock()
        await self.run_turn('Какой пробег указан в объявлении? У нас несколько машин.',
                            subject=True, reply_focus='selected_subject', other_questions=True)
        self.assertIsNone(self.c.pending_after_native[0])
        self.c.llm.spoken_text['clarification'] = 'В объявлении указан пробег шестьдесят тысяч километров.'
        self.phone_complete('clarification')
        await self.c.fallback_done('clarification')
        await asyncio.sleep(.05)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertNotIn(self.c.opening_topic, self.c.answers)
        await self.c.new_input()
        await self.run_turn('Да, эта машина в наличии.', coverage={self.c.opening_topic: 'answered'})
        self.assertIn(self.c.texts[self.keys[0]], self.c.player.queue_frame.call_args.args[0].text)

    async def test_name_during_an_unanswered_question_does_not_skip_to_the_next_topic(self):
        self.c.started = True
        await self.c.speak(self.keys[0])
        self.phone_complete(self.c.last_question['response_id'])
        self.c.player.queue_frame.reset_mock()
        await self.run_identity_turn('Как вас зовут?')
        self.phone_complete(self.c.last_clip['response_id'])
        await asyncio.sleep(.05)
        self.assertEqual(self.c.player.queue_frame.await_count, 1)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text, self.c.texts['name'])

    async def test_answered_question_and_personal_question_can_continue_after_the_answer(self):
        self.c.started = True
        await self.c.speak(self.keys[0])
        self.phone_complete(self.c.last_question['response_id'])
        await self.run_turn('Да, доставка есть. Для себя покупаете?',
                            coverage={self.keys[0]: 'answered'}, other_questions=True, reply_focus='beneficiary')
        self.assertEqual(self.c.pending_after_native[0], 'advance')

    async def test_interrupted_question_still_resumes_after_answering_the_employee(self):
        self.c.started = True
        await self.c.speak(self.keys[0])
        self.s.evidence.delivery.response(self.c.last_question['response_id'])['interrupted'] = True
        await self.run_turn('Для кого покупаете?', other_questions=True, reply_focus='beneficiary')
        self.assertEqual(self.c.pending_after_native[0], 'advance')

    async def decision(self, text, **choices):
        body = payload(self.c, text)
        answers = {key: {'choice': next(iter(q['criteria'])),
                         'probabilities': {next(iter(q['criteria'])): .99}}
                   for key, q in body['questions'].items()}
        choices = {'name': 'no', 'subject': 'no', 'visit': 'none',
                   'reply_focus': 'none', **choices}
        for key, choice in choices.items():
            answers[key] = {'choice': choice, 'probabilities': {choice: .99}}
        self.c.http.post = AsyncMock(return_value=SimpleNamespace(
            raise_for_status=lambda: None, json=lambda: {'answers': answers}))
        with patch.dict(os.environ, {'PROXYAPI_API_KEY': 'test'}):
            return await interpret(self.c, text)

    def test_long_turn_does_not_drop_the_final_employee_question(self):
        text = 'Да. Машина в наличии. Стоит на площадке. Можно посмотреть. Есть документы. Всё готово. Для себя подбираете?'
        body = payload(self.c, text)
        checked = [q['instructions'] for key, q in body['questions'].items()
                   if key.startswith('buyer_part:')]
        self.assertTrue(any('Для себя подбираете?' in part for part in checked))
        self.assertLessEqual(len(checked), 6)
        self.assertEqual(' '.join(body['state']['utterance_parts']), text)

    def test_comma_separates_the_answer_from_the_employee_question(self):
        body = payload(self.c, 'Да, автомобиль есть в наличии, машину подбираете для себя.')
        self.assertEqual(body['state']['utterance_parts'][-1], 'машину подбираете для себя.')

    async def test_complete_buyer_question_beats_a_conflicting_control_label(self):
        result = await self.decision('Да, в наличии, машина подбирается для себя.',
            control='fragment', reply_focus='beneficiary', **{'buyer_part:2': 'yes'})
        self.assertEqual(result['control'], 'continue')
        self.assertTrue(result['other_questions'])
        await self.run_turn('Да, в наличии, машина подбирается для себя.', **result)
        self.assertTrue(self.c.llm.request_turns)
        self.c.player.queue_frame.assert_not_awaited()

    async def test_real_unfinished_tail_still_waits_after_a_complete_question(self):
        result = await self.decision('Для себя подбираете? А по оплате вы',
            control='fragment', turn_tail='fragment', reply_focus='beneficiary',
            **{'buyer_part:0': 'yes'})
        self.assertEqual(result['control'], 'fragment')
        await self.run_turn('Для себя подбираете? А по оплате вы', **result)
        self.assertFalse(self.c.llm.request_turns)
        self.c.player.queue_frame.assert_not_awaited()

    async def test_sufficiency_request_is_not_erased_by_a_plan_invitation_label(self):
        result = await self.decision('Я ответила на все ваши вопросы?',
            question_status='sufficiency', other_questions='plan_only',
            plan_permission='yes', acknowledgment_request='yes')
        self.assertEqual(result.get('question_status'), 'sufficiency')
        self.assertFalse(result['next_question'])

    async def test_no_remaining_questions_gets_an_explicit_answer(self):
        self.confirmed_booking()
        self.c.answers = {key: {'status': 'answered'} for key in self.keys}
        await self.run_turn('Ко мне остались вопросы по автомобилю?',
                            question_status='remaining', next_question=True)
        reply = self.c.player.queue_frame.call_args.args[0].text
        self.assertIn('вопросов больше нет', reply.lower())
        self.assertFalse(self.c.llm.request_turns)
        self.assertFalse(self.s.playback.finish_requested)
        response = self.c.last_clip['response_id']
        self.phone_complete(response)
        await asyncio.sleep(.05)
        self.assertTrue(self.s.playback.finish_requested)

    async def test_sufficiency_gets_yes_only_when_answers_are_known(self):
        self.c.started = True
        self.c.answers = {key: {'status': 'answered'} for key in self.keys}
        await self.run_turn('Я ответила на все ваши вопросы?', question_status='sufficiency')
        self.assertIn('по автомобилю всё понятно', self.c.player.queue_frame.call_args.args[0].text)

    async def test_unknown_fact_does_not_become_a_positive_sufficiency_claim(self):
        self.c.started = True
        self.c.answers = {key: {'status': 'unknown'} for key in self.keys}
        await self.run_turn('Я ответила на все ваши вопросы?', question_status='sufficiency')
        reply = self.c.player.queue_frame.call_args.args[0].text
        self.assertIn('вопросов больше нет', reply.lower())
        self.assertNotIn('на всё ответили', reply)
        self.assertTrue(all(row['status'] == 'unknown' for row in self.c.answers.values()))

    async def test_remaining_topics_get_an_answer_and_only_one_plan_question(self):
        self.c.started = True
        await self.run_turn('Что ещё хотите узнать?', question_status='remaining', next_question=True)
        reply = self.c.player.queue_frame.call_args.args[0].text
        self.assertIn('ещё', reply.lower())
        self.assertEqual(reply.count('?'), 1)
        self.assertIn(self.c.texts[self.keys[0]], reply)

    async def test_repeated_status_check_does_not_go_silent(self):
        self.c.started = True
        self.c.answers = {key: {'status': 'answered'} for key in self.keys}
        for _ in range(2):
            await self.run_turn('Больше вопросов нет?', question_status='remaining')
            self.phone_complete(self.c.last_clip['response_id'])
            await self.c.new_input()
        self.assertEqual(self.c.player.queue_frame.await_count, 2)

    async def test_status_plus_a_personal_question_goes_to_the_answer_renderer(self):
        self.c.started = True
        await self.run_turn('Ещё вопросы остались? Для себя подбираете?',
                            question_status='mixed', other_questions=True)
        self.assertTrue(self.c.llm.request_turns)
        self.c.player.queue_frame.assert_not_awaited()

    async def test_speech_hold_keeps_priority_over_question_status(self):
        await self.run_turn('Остались вопросы? Секунду, проверю.',
                            question_status='remaining', control='wait')
        self.c.player.queue_frame.assert_not_awaited()

