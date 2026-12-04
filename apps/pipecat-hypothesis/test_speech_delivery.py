"""V4 question direction is sent to TTS, not into the dialogue transcript."""
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from speech_delivery import tts_delivery_text
from controller_wording import conversational_clause


class SpeechDeliveryTests(unittest.IsolatedAsyncioTestCase):
    def test_v4_question_gets_an_explicit_delivery_direction(self):
        text='Цену не потеряю, если подумаю недолго?'
        self.assertEqual(tts_delivery_text(text,'eleven_v4_turbo'),'[questioning] '+text)
        self.assertEqual(tts_delivery_text(text,'eleven_v4'),'[questioning] '+text)

    def test_statements_other_models_and_existing_direction_are_preserved(self):
        for text,model in [('Спасибо, до свидания.','eleven_v4_turbo'),('Машина ещё продаётся?','eleven_v3'),
                ('[questioning] Машина ещё продаётся?','eleven_v4_turbo')]:
            self.assertEqual(tts_delivery_text(text,model),text)

    def test_price_question_after_polite_prefix_keeps_its_sentence_case(self):
        self.assertEqual(conversational_clause('Цену не потеряю, если подумаю недолго?'),'цену не потеряю, если подумаю недолго?')
        self.assertEqual(conversational_clause('Toyota в наличии?'),'Toyota в наличии?')

    async def test_only_the_provider_receives_the_question_direction(self):
        from pipeline import DialogueTTS,ElevenLabsDialogueTTSService
        service=DialogueTTS(api_key='test',sample_rate=16000)
        service.delivery_model='eleven_v4_turbo';service._websocket=object()
        service._contexts['ctx']=SimpleNamespace(registered=True)
        text='Цену не потеряю, если подумаю недолго?'
        with patch.object(ElevenLabsDialogueTTSService,'_send_text',new=AsyncMock()) as send:
            await service._send_text(text,'ctx')
        send.assert_awaited_once_with('[questioning] '+text,'ctx')
