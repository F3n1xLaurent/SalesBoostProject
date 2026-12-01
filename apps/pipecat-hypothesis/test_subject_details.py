"""Read exact listing details without inventing or narrating other properties."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

import test_semantic_controller as fixtures
from subject_details import known_subject_details


class SubjectFactExtractionTests(unittest.TestCase):
    def facts(self, need='', title='', description=''):
        session=SimpleNamespace(context={'customerNeed':need,'subjectTitle':title,'subjectDescription':description},
            prompt='',evidence=SimpleNamespace(memory=SimpleNamespace(topics=SimpleNamespace(required=[]))))
        return known_subject_details(session)

    def test_owner_history_and_numeric_model_do_not_supply_a_manufacturing_year(self):
        self.assertNotIn('year',self.facts(title='Peugeot 2008',description='Один владелец с 2023 года.'))

    def test_conflicting_explicit_years_are_not_resolved_by_guessing(self):
        self.assertNotIn('year',self.facts(description='- Год выпуска (year): 2023\n- Год выпуска (year): 2024'))

    def test_invalid_year_is_not_rewritten_into_a_different_year(self):
        self.assertNotIn('year',self.facts(title='Лира 2020 года',description='- Год выпуска (year): 1021'))

    def test_multiple_or_spaced_identifiers_are_not_truncated(self):
        self.assertNotIn('identifier',self.facts(need='Номер объявления №00986420; номер лота №00986421'))
        self.assertNotIn('identifier',self.facts(need='Номер объявления №0098 6420'))

    def test_zero_mileage_and_excellent_state_do_not_prove_a_new_vehicle(self):
        self.assertNotIn('condition',self.facts(description='- Пробег, км (run): 0\n- Состояние (state): Отличное'))


class SubjectDetailTests(unittest.IsolatedAsyncioTestCase):
    asyncSetUp = fixtures.SemanticTests.asyncSetUp
    asyncTearDown = fixtures.SemanticTests.asyncTearDown
    phone_complete = fixtures.SemanticTests.phone_complete
    run_turn = fixtures.SemanticTests.run_turn

    async def prepare_details(self, need='', title='', description=''):
        self.s.context.update(customerNeed=need, subjectTitle=title, subjectDescription=description)
        self.s.prompt='Название скрипта (справочный источник): "Лира Седан 2020 года"\n'+fixtures.PROMPT
        texts={r['key']:r['question'] for r in self.s.evidence.memory.topics.required}
        with patch('dialogue_controller.prepare_questions',new=AsyncMock(return_value=texts)),\
             patch('dialogue_controller.voice_clip',new=AsyncMock(return_value=b'\x01\x00'*1600)):
            await self.c.prepare()
        self.c.started=True

    async def test_full_listing_number_preserves_its_leading_zeroes(self):
        await self.prepare_details(need='Номер объявления №00986420; покупка для себя.')
        await self.run_turn('Повторите полностью номер лота.',subject_detail='identifier',other_questions=True)
        reply=self.c.player.queue_frame.call_args.args[0].text
        self.assertEqual(reply,'Номер объявления: ноль ноль девять восемь шесть четыре два ноль.')
        self.assertFalse(self.c.llm.request_turns)

    async def test_explicit_repetition_of_the_number_does_not_go_silent(self):
        await self.prepare_details(need='Номер объявления №00986420; цена 4 350 000 рублей.')
        for _ in range(2):
            await self.run_turn('Ещё раз полностью номер объявления.',subject_detail='identifier',other_questions=True)
            self.phone_complete(self.c.last_clip['response_id'])
            await self.c.new_input()
        self.assertEqual(self.c.player.queue_frame.await_count,2)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text.count('ноль'),3)

    async def test_known_used_condition_is_answered_without_an_extra_quality_claim(self):
        await self.prepare_details(title='Лира Кросс 2024',description='- Год выпуска (year): 2023\n- Пробег, км (run): 28127\n- Состояние (state): Отличное')
        await self.run_turn('Новый или с пробегом?',subject_detail='condition',other_questions=True)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,'С пробегом.')
        self.assertFalse(self.c.llm.request_turns)

    async def test_used_condition_from_the_need_is_not_repeated_in_one_answer(self):
        await self.prepare_details(need='пробег - с пробегом 105 516 км; Номер объявления №00986420')
        await self.run_turn('С пробегом или новый автомобиль?',subject_detail='condition',other_questions=True)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,'С пробегом.')

    async def test_explicit_feed_year_wins_over_the_title_and_owner_history(self):
        await self.prepare_details(title='Лира Кросс 2024',description='- Год выпуска (year): 2023\nОдин владелец с 2022 года.')
        await self.run_turn('Какого года машина?',subject_detail='year',other_questions=True)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,'Две тысячи двадцать третьего года.')

    async def test_explicit_year_from_script_title_is_available_without_an_import(self):
        await self.prepare_details(need='Номер объявления №00986420')
        await self.run_turn('Год выпуска?',subject_detail='year',other_questions=True)
        self.assertEqual(self.c.player.queue_frame.call_args.args[0].text,'Две тысячи двадцатого года.')

    async def test_missing_identifier_is_not_replaced_by_the_price_or_a_phone(self):
        await self.prepare_details(need='Цена 4 350 000 рублей. Телефон 79000004242.')
        await self.run_turn('Назовите номер объявления.',subject_detail='identifier',other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)

    async def test_mixed_identifier_and_year_questions_are_both_sent_to_the_renderer(self):
        await self.prepare_details(need='Номер объявления №00986420')
        await self.run_turn('Номер лота и год машины назовите.',subject_detail='mixed',other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)

    async def test_a_separate_name_request_prevents_the_single_detail_shortcut(self):
        await self.prepare_details()
        await self.run_turn('Год машины назовите. И как к вам обращаться?',
            subject_detail='year',name=True,other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)
        self.assertEqual(self.c.last_meaning['subject_detail'],'mixed')

    async def test_contact_and_subject_shortcuts_cannot_swallow_each_other(self):
        await self.prepare_details()
        self.s.calling_number_suffix='4242'
        await self.run_turn('Год машины назовите. И номер заканчивается на сорок два сорок два?',
            subject_detail='year',contact_check='same',other_questions=True)
        self.c.player.queue_frame.assert_not_awaited()
        self.assertTrue(self.c.llm.request_turns)
        self.assertEqual(self.c.last_meaning['subject_detail'],'mixed')
        self.assertEqual(self.c.last_meaning['contact_check'],'mixed')

    async def test_a_real_wait_keeps_priority_over_a_subject_detail(self):
        await self.prepare_details(need='Номер объявления №00986420')
        await self.run_turn('Номер объявления, секунду, подождите.',subject_detail='identifier',control='wait')
        self.c.player.queue_frame.assert_not_awaited()

    async def test_readback_during_listing_dictation_does_not_restart_the_number(self):
        from pipeline import Turn
        await self.prepare_details(need='Номер объявления №00986420')
        await self.run_turn('Назовите номер лота.',subject_detail='identifier',other_questions=True)
        identifier=self.c.last_clip['response_id']
        self.s.evidence.delivery.segment('dictation',identifier)
        self.s.playback.pending.add('dictation')
        turn=Turn(True,600,number=2,playback_response_id=identifier)
        for text in ('Номер лота','Ноль ноль девять','0098','Дальше.'):
            self.assertTrue(self.c.ignores_subject_readback(text,turn),text)
        for text in ('Номер лота?','Повторите номер лота.','Стоп','Нет, другой номер.','Как вас зовут?','Восемь семь семь'):
            self.assertFalse(self.c.ignores_subject_readback(text,turn),text)
        turn.playback_response_id='older-answer'
        self.assertFalse(self.c.ignores_subject_readback('Номер лота',turn))
        turn.playback_response_id=identifier
        self.s.evidence.delivery.ack('dictation')
        self.phone_complete(identifier)
        self.assertFalse(self.c.ignores_subject_readback('Номер лота',turn))

    async def test_number_readback_keeps_playback_in_the_actual_transcript_path(self):
        from pipeline import Turn,GatedRealtime
        await self.prepare_details(need='Номер объявления №00986420')
        await self.run_turn('Назовите номер лота.',subject_detail='identifier',other_questions=True)
        identifier=self.c.last_clip['response_id']
        self.s.evidence.delivery.segment('dictation',identifier)
        self.s.playback.pending.add('dictation')
        turn=Turn(True,600,number=2,playback_response_id=identifier)
        self.monitor.turn=turn;self.s.evidence.turn=2;self.c.receive_batch=Mock()
        llm=GatedRealtime(self.s,self.monitor,api_key='test');self.c.llm=llm
        llm.send_client_event=AsyncMock();llm._handle_interruption=AsyncMock();llm.broadcast_frame=AsyncMock()
        with patch.object(GatedRealtime.__bases__[0],'handle_evt_input_audio_transcription_completed',new=AsyncMock()):
            await llm.accept_transcript(SimpleNamespace(item_id='readback',transcript='Номер лота'),turn,True)
        llm._handle_interruption.assert_not_awaited();llm.broadcast_frame.assert_not_awaited()
        self.c.receive_batch.assert_not_called();self.assertIn('dictation',self.s.playback.pending)
        self.assertFalse(self.s.evidence.delivery.response(identifier)['interrupted'])

    async def test_year_and_used_readbacks_only_match_the_current_prepared_answer(self):
        from pipeline import Turn
        await self.prepare_details(description='- Год выпуска (year): 2023\n- Пробег, км (run): 28127')
        for detail,echo,other in [('year','Год выпуска','С пробегом'),('condition','С пробегом','Год выпуска')]:
            await self.c.speak('subject_detail_'+detail)
            identifier=self.c.last_clip['response_id']
            self.s.evidence.delivery.segment(detail,identifier)
            self.s.playback.pending.add(detail)
            turn=Turn(True,400,number=2,playback_response_id=identifier)
            self.assertTrue(self.c.ignores_subject_readback(echo,turn))
            self.assertFalse(self.c.ignores_subject_readback(other,turn))

