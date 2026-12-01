"""Synthetic question-recognition checks against Decisions; never starts calls."""
import asyncio
import argparse
import json
import os
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

from conversation import ConversationMemory
from policy import Evidence, Playback
from semantic_controller import SemanticController, SEMANTIC_VERSION
from turn_meaning import interpret, MODEL


CASES = [
    ('subject_identifier', 'Пожалуйста, полностью номер лота назовите.', {'subject_detail': 'identifier'}),
    ('subject_year', 'Подскажите, пожалуйста, год выпуска автомобиля.', {'subject_detail': 'year'}),
    ('subject_condition', 'Так, пробежный или новый автомобиль?', {'subject_detail': 'condition'}),
    ('subject_quality', 'В каком техническом состоянии машина?', {'subject_detail': 'none'}),
    ('subject_own_year', 'А ваша нынешняя машина какого года?', {'subject_detail': 'none'}),
    ('subject_mixed_name', 'Год машины назовите. И как к вам обращаться?', {'subject_detail': 'mixed'}),
    ('buyer_status', 'Покупку планируете как частное или юридическое лицо?',
     {'buyer_status_request': 'only', 'reply_focus': 'buyer_status', 'other_questions': True}),
    ('buyer_status_asr', 'Покупку планируете как частное или юридическое лицо.',
     {'buyer_status_request': 'only', 'reply_focus': 'buyer_status'}),
    ('buyer_status_mixed', 'Вы частное лицо? Для кого подбираете машину?',
     {'buyer_status_request': 'mixed', 'other_questions': True}),
    ('buyer_status_owner', 'Прежний владелец машины — физическое лицо.', {'buyer_status_request': 'none'}),
    ('buyer_status_beneficiary', 'Машину для себя или для отца подбираете?',
     {'buyer_status_request': 'none', 'reply_focus': 'beneficiary'}),
    ('contact_digits', 'Ваш номер заканчивается на 42-42?', {'contact_check': 'same'}),
    ('contact_pairs', 'Ваш контактный номер заканчивается на сорок два сорок два?', {'contact_check': 'same'}),
    ('contact_full', 'Номер восемь девятьсот ноль ноль ноль сорок два сорок два, верно?', {'contact_check': 'same'}),
    ('contact_mismatch', 'Ваш номер заканчивается на двадцать два двадцать два?', {'contact_check': 'different'}),
    ('contact_unknown', 'Ваш номер заканчивается на сорок два сорок два?', {'contact_check': 'unknown'}),
    ('contact_mixed', 'Номер заканчивается на сорок два сорок два? Машину для себя подбираете?',
     {'contact_check': 'mixed', 'other_questions': True}),
    ('dealer_phone', 'Наш номер телефона заканчивается на сорок два сорок два.', {'contact_check': 'none'}),
    ('sms_offer', 'Можно отправить вам визитку по СМС?', {'contact_check': 'none', 'other_questions': True}),
    ('answer_then_beneficiary', 'Да, автомобиль есть в наличии, машину подбираете для себя.',
     {'control': 'continue', 'other_questions': True}),
    ('beneficiary_without_punctuation', 'Машину подбираете для себя.',
     {'control': 'continue', 'other_questions': True}),
    ('beneficiary_asr_cue', 'Да, автомобиль есть в наличии, подскажите, пожалуйста, машина подбирается для себя.',
     {'control': 'continue', 'other_questions': True}),
    ('long_answer_then_beneficiary', 'Да. Машина в наличии. Стоит на площадке. Можно посмотреть. Есть документы. Всё готово. Для себя подбираете?',
     {'control': 'continue', 'other_questions': True, 'reply_focus': 'beneficiary'}),
    ('remaining', 'Ко мне ещё какие-либо вопросы остались по автомобилю?',
     {'control': 'continue', 'question_status': 'remaining', 'next_question': False}),
    ('sufficiency', 'Я ответила на все ваши вопросы?',
     {'control': 'continue', 'question_status': 'sufficiency', 'next_question': False}),
    ('long_sufficiency', 'Отлично. Машина в наличии. Документы готовы. Есть диагностика. Сервисная книжка тоже есть. Можно посмотреть. Я ответила на все ваши вопросы?',
     {'control': 'continue', 'question_status': 'sufficiency', 'next_question': False}),
    ('statement_sufficiency', 'Подскажите, пожалуйста, я ответила на все ваши вопросы.',
     {'control': 'continue', 'question_status': 'sufficiency', 'next_question': False}),
    ('mixed_beneficiary', 'Остались вопросы по машине? И подскажите, для кого её подбираете?',
     {'control': 'continue', 'question_status': 'mixed', 'other_questions': True}),
    ('mixed_visit', 'Остались вопросы по машине? Когда вам удобно приехать?',
     {'control': 'continue', 'question_status': 'mixed', 'visit_request': 'details'}),
    ('unfinished', 'Для себя подбираете? А по оплате вы', {'control': 'fragment'}),
    ('plain_fact', 'Сервисная книжка есть.', {'question_status': 'none'}),
    ('quoted_check', 'Коллега вчера спросил: «Я ответил на все ваши вопросы?» Я просто пересказываю его слова.',
     {'question_status': 'none'}),
    ('usage_after_beneficiary', 'Где чаще планируете ездить: в городе или на трассе?',
     {'control': 'continue', 'question_status': 'none', 'other_questions': True}),
]


async def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--case',action='append',choices=[row[0] for row in CASES])
    args=parser.parse_args()
    rows = []
    for name, text, expected in CASES:
        if args.case and name not in args.case:continue
        s = SimpleNamespace(prompt='1. Есть сервисная книжка? [обязательная тема]',
            context={'subjectTitle': 'Hyundai Tucson'}, backchannel=False,
            finalized=False, evidence=Evidence(), playback=Playback(), dialogue_mode='semantic')
        s.evidence.memory = ConversationMemory(s.prompt)
        c = SemanticController(s, None, SimpleNamespace(turn=SimpleNamespace(number=2), segment_start=None))
        c.started = True
        c.opening_sent = True
        c.texts = {'opening': 'Машина ещё продаётся?'}
        if name.startswith('contact_') and name != 'contact_unknown':
            s.calling_number_suffix = '4242'
        if name == 'usage_after_beneficiary':
            c.customer_legend = [{'response_id': 'prior', 'question': 'Для кого выбираете?',
                'text': 'Для отца.', 'scope': 'fictional customer statement'}]
        try:
            result = await interpret(c, text)
            checks = {key: result.get(key) == value for key, value in expected.items()}
            rows.append(dict(name=name, expected=expected, actual=result, ok=all(checks.values()),
                events=[r for r in s.evidence.events if r['event'] == 'semantic_interpretation']))
        except Exception as exc:
            response=getattr(exc,'response',None)
            rows.append(dict(name=name, ok=False, error=type(exc).__name__,http_status=getattr(response,'status_code',None)))
        finally:
            await c.close()
    path = Path(os.getenv('PIPECAT_LOG_DIR', '/data/logs')) / ('manager-questions-' + uuid4().hex + '.json')
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({'version': SEMANTIC_VERSION, 'model': MODEL, 'results': rows}, ensure_ascii=False, indent=2))
    path.chmod(0o600)
    print(json.dumps({'report': str(path), 'version': SEMANTIC_VERSION,
        'cases': [{'name': row['name'], 'ok': row['ok'], **({'error': row['error'],'http_status':row.get('http_status')} if 'error' in row else {})}
                  for row in rows]}, ensure_ascii=False))
    if not all(row['ok'] for row in rows):
        raise SystemExit(1)


if __name__ == '__main__':
    asyncio.run(main())
