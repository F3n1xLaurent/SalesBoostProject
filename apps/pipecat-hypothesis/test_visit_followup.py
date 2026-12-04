"""A seller's welcome confirms the current proposal without restating it."""
import unittest
from unittest.mock import AsyncMock,patch

import test_semantic_controller as fixtures
from controller_visit import confirms_slot,visit_welcome_only,visit_detail_signal


class VisitFollowupTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown
    phone_complete=fixtures.SemanticTests.phone_complete
    run_turn=fixtures.SemanticTests.run_turn

    async def test_call_1626_we_are_waiting_for_you_confirms_the_active_offer(self):
        self.c.started=True;self.c.visit.update('Завтра в 10:00.',1)
        self.c.visit.offered=self.c.visit.proposal();self.c.visit_offer_response_id='offer'
        self.c.last_clip={'response_id':'offer','text':'Могу подъехать завтра, в 10:00. Подойдёт?'}
        self.c.last_question={'response_id':'offer','topic':None,'kind':'visit','text':self.c.last_clip['text']}
        self.phone_complete('offer')
        await self.run_turn('Хорошо, мы вас ждем в салоне.',visit='none')
        self.assertTrue(self.c.visit_confirmed)
        self.assertEqual(self.s.evidence.memory.facts['visit_time']['value'],'в 10:00')
        self.assertFalse(any('Мне удобно' in r.args[0].text for r in self.c.player.queue_frame.call_args_list))

    async def test_call_1623_acceptance_then_we_will_wait_overrides_false_semantic_hold(self):
        self.c.started=True;self.c.visit.update('Завтра в 10:00.',1)
        self.c.visit.offered=self.c.visit.proposal();self.c.visit_offer_response_id='offer'
        self.c.last_clip={'response_id':'offer','text':'Могу подъехать завтра, в 10:00. Подойдёт?'}
        self.c.last_question={'response_id':'offer','topic':None,'kind':'visit','text':self.c.last_clip['text']}
        self.c.answers={key:{'status':'answered'} for key in self.keys}
        self.phone_complete('offer')
        await self.run_turn('Подойдет. Подождем.',control='wait',visit='accept',acceptance_scope='direct_reply')
        self.assertTrue(self.c.visit_confirmed)
        self.assertTrue(self.c.line.can_speak)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,self.c.texts['visit_farewell'])

    async def test_call_1626_credit_answer_cannot_force_a_restatement_of_the_visit(self):
        self.c.started=True;self.c.visit.update('Завтра в 10:00.',1)
        self.c.visit.offered=self.c.visit.proposal();self.c.visit_offer_response_id='offer'
        self.c.last_clip={'response_id':'offer','text':'Могу подъехать завтра, в 10:00. Подойдёт?'}
        self.c.last_question={'response_id':'offer','topic':None,'kind':'visit','text':self.c.last_clip['text']}
        self.phone_complete('offer')
        topic=self.keys[0]
        with patch('dialogue_controller.voice_clip',new=AsyncMock(return_value=b'\0\1'*1600)):
            await self.run_turn('Что договорились? Насчет кредита всё. Всё хорошо, это всё делаем.',
                reply_focus='visit_only',visit='none',visit_request='none',contextual_reply=True,
                coverage={topic:'answered'},response_seen=[topic])
        self.assertNotEqual(self.c.last_meaning['visit_request'],'details')
        self.assertFalse(any('10:00' in r.args[0].text for r in self.c.player.queue_frame.call_args_list))
        self.assertFalse(self.c.visit_confirmed)

    def test_welcoming_does_not_invent_an_offer_or_accept_a_different_slot(self):
        offer={'day':{'value':'завтра'},'time':{'value':'в 10:00'}}
        self.assertTrue(confirms_slot(offer,'Хорошо, мы вас ждём в салоне.'))
        for text in ('Мы вас ждём, если получится записать.', 'Мы вас ждём?',
                'Менеджер сказал: мы вас ждём.', 'Хорошо, мы вас ждём завтра в 12:00.'):
            self.assertFalse(confirms_slot(offer,text),text)
        self.assertFalse(confirms_slot(None,'Хорошо, мы вас ждём в салоне.'))

    def test_welcome_guard_does_not_remove_actual_holds_or_conditions(self):
        self.assertTrue(visit_welcome_only('Подойдет. Подождем.'))
        self.assertTrue(visit_welcome_only('Хорошо, мы вас ждём в салоне.'))
        for text in ('Подойдёт. Подождите, я запишу.', 'Подождём минутку, сейчас проверю.',
                'Мы вас подождём, если получится.', 'Коллега сказал: мы вас подождём.'):
            self.assertFalse(visit_welcome_only(text),text)

    def test_visit_focus_veto_keeps_actual_slot_and_arrival_requests(self):
        for text in ('Когда?', 'Во сколько вам удобно?', 'Можно завтра в 10:00?',
                'Получится подъехать?', 'Какой день выбрать?', 'Согласуем время?'):
            self.assertTrue(visit_detail_signal(text),text)
        self.assertFalse(visit_detail_signal('Что договорились? Насчет кредита всё, это всё делаем.'))
