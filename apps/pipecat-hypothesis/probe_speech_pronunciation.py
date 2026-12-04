"""Synthetic before/after TTS in the two call voices; independent ASR, no calls."""
import asyncio
import json
import os
from pathlib import Path
import re
import sys
from types import SimpleNamespace
import wave

from controller_audio import voice_clip
from input_quality import AudioWindow,InputQuality
from semantic_controller import SEMANTIC_VERSION
from speech_pronunciation import normalize_speech

SOURCE=('Сейчас езжу на Toyota Camry, двухтысячного восемнадцатого года. '
    'У авто есть сервисная книжка? Указана цена 2 299 998 рублей. '
    'А другая цена две миллиона рублей.')
VOICES={'male':'AkDFEBceDTNk1RLYPzi1','female':'sk83Bye6Z8drwXh0KBFz'}


def content_checks(transcript):
    words=' '.join(re.findall(r'\w+',transcript.casefold()))
    compact=re.sub(r'\s','',transcript)
    return {
        'year_2018':'2018' in compact or 'две тысячи восемнадцатого' in words,
        'price_2299998':'2299998' in compact or 'два миллиона двести девяносто девять тысяч девятьсот девяносто восемь' in words,
        'price_2000000':'2000000' in compact or 'два миллиона рублей' in words or bool(re.search(r'\b2 (?:млн|миллиона) рублей\b',words)),
        'car_word':'автомобиля' in words,
        'service_book':'сервисная книжка' in words,
    }


async def main():
    root=Path(os.getenv('PIPECAT_LOG_DIR','/data/logs'));root.mkdir(parents=True,exist_ok=True)
    if '--recheck' in sys.argv:
        path=root/'pronunciation-audio.json';report=json.loads(path.read_text())
        for row in report['cases']:
            row['checks']=content_checks(row.get('transcript',''))
            row['ok']='error' not in row and (row['variant']=='before' or all(row['checks'].values()))
        report['passed']=all(row['ok'] for row in report['cases'])
        path.write_text(json.dumps(report,ensure_ascii=False,indent=2))
        print(json.dumps({'report':str(path),'passed':report['passed'],'cases':[{k:r[k] for k in ('voice','variant','checks','ok')} for r in report['cases']]},ensure_ascii=False))
        if not report['passed']:raise SystemExit(1)
        return
    rows=[]
    for name,voice in VOICES.items():
        for variant,text in [('before',SOURCE),('after',normalize_speech(SOURCE))]:
            path=root/(name+'-'+variant+'.wav')
            s=SimpleNamespace(voice_id=voice,tts_model='eleven_v4_turbo')
            try:
                pcm=await voice_clip(s,text)
                with wave.open(str(path),'wb') as wav:
                    wav.setnchannels(1);wav.setsampwidth(2);wav.setframerate(16000);wav.writeframes(pcm)
                path.chmod(0o600)
                result=await InputQuality(timeout=30).transcribe(AudioWindow(pcm,16000,-65))
                transcript=result.get('text','');checks=content_checks(transcript)
                row={'voice':name,'variant':variant,'text':text,'audio':path.name,'duration_s':len(pcm)/32000,
                    'transcript':transcript,'checks':checks,'ok':variant=='before' or all(checks.values())}
            except Exception as exc:row={'voice':name,'variant':variant,'ok':False,'error':type(exc).__name__}
            rows.append(row)
            print(json.dumps({k:v for k,v in row.items() if k!='text'},ensure_ascii=False),flush=True)
    report={'version':SEMANTIC_VERSION,'phone_calls':0,'audio':'synthetic only','asr_model':'gpt-4o-mini-transcribe via existing InputQuality',
        'limitation':'ASR checks content/number preservation, not proof of word stress or grammatical endings. WAV files allow listening.',
        'cases':rows,'passed':all(row['ok'] for row in rows)}
    path=root/'pronunciation-audio.json';path.write_text(json.dumps(report,ensure_ascii=False,indent=2));path.chmod(0o600)
    print(json.dumps({'report':str(path),'passed':report['passed']},ensure_ascii=False))
    if not report['passed']:raise SystemExit(1)


if __name__=='__main__':asyncio.run(main())
