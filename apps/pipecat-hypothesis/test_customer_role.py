"""The buyer may ask about stock, but cannot speak for the dealership."""
import unittest

import test_semantic_controller as fixtures


class CustomerRoleTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp=fixtures.SemanticTests.asyncSetUp
    asyncTearDown=fixtures.SemanticTests.asyncTearDown

    async def test_call_1626_stock_assertion_answers_the_requested_model_as_buyer(self):
        self.c.started=True
        self.c.latest_input='Есть какая машинка у нас? Наличие.'
        self.c.last_meaning={'subject':True,'reply_focus':'selected_subject'}
        reply=self.c.approve_speech_sentence('Да, машина в наличии.','stock-role-error')
        self.assertEqual(reply,self.c.texts['subject'])
        self.assertNotIn('в наличии',reply.lower())

    async def test_stock_information_is_acknowledged_without_claiming_seller_authority(self):
        self.c.started=True;self.c.last_meaning={'subject':False,'reply_focus':'none'}
        self.c.latest_input='Да, автомобиль есть в наличии.'
        reply=self.c.approve_speech_sentence('Да, машина в наличии.','seller-echo')
        self.assertEqual(reply,self.c.texts['receipt_0'])

    async def test_a_real_buyer_question_and_explicit_source_are_not_rewritten(self):
        self.c.started=True
        for index,text in enumerate(('Подскажите, машина в наличии?','Машина в наличии?',
                'Да, автомобиль есть в наличии?',
                'В объявлении написано, что машина в наличии.',
                'Для себя, как частное лицо.','С пробегом.')):
            self.assertEqual(self.c.approve_speech_sentence(text,str(index)),text)
