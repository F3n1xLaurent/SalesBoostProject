"""Conservative Russian wording before TTS; never reinterpret bare model IDs."""
from functools import lru_cache
import re

from num2words import num2words


YEAR_CASE={'год':'n','года':'g','году':'p','годом':'i'}
YEAR=re.compile(r'(?<![\w./:\-–—])(?P<value>(?:19|20)\d{2})\s*(?P<unit>годом|года|году|год)\b',re.I)
BAD_YEAR=re.compile(r'\b(?P<head>двухтысячн(?:ого|ому|ым|ом|ый))\s+'
    r'(?P<tail>[а-яё]+(?:\s+[а-яё]+)?)\s+(?P<unit>годом|года|году|год)\b',re.I)
MONEY=re.compile(r'(?<!\w)(?P<value>\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d+)'
    r'\s*(?P<unit>рублями|рублям|рублях|рублей|рубля|рубль|руб\.?|₽)(?!\w)',re.I)


def capitalized_like(value,source):
    if source.isupper():return value.upper()
    return value[:1].upper()+value[1:] if source[:1].isupper() else value


@lru_cache(maxsize=4)
def year_tails(case):
    return {num2words(year,lang='ru',to='ordinal',case=case).removeprefix('две тысячи ')
        for year in range(2001,2100)}


def repair_year(match):
    unit=match['unit'].casefold();tail=match['tail'].casefold()
    cases=('p','d') if unit=='году' else (YEAR_CASE[unit],)
    if not any(tail in year_tails(case) for case in cases):return match[0]
    return capitalized_like('две тысячи',match['head'])+' '+match['tail']+' '+match['unit']


def spoken_year(match):
    case=YEAR_CASE[match['unit'].casefold()]
    if case=='p' and re.search(r'\bк\s*$',match.string[:match.start()],re.I):case='d'
    return num2words(int(match['value']),lang='ru',to='ordinal',case=case)+' '+match['unit']


def spoken_money(match):
    digits=re.sub(r'\s','',match['value'])
    # Do not normalize a suffix of a malformed group, negative/decimal amount,
    # zero-padded identifier, or an arbitrarily large number.
    before=match.string[:match.start()].rstrip()
    if before and (before[-1].isdigit() or re.search(r'\d[.,:/]\s*$|[+\-−]\s*$',before)):return match[0]
    if len(digits)>9 or len(digits)>1 and digits.startswith('0'):return match[0]
    value=int(digits);unit=match['unit'].casefold();case='n'
    if unit in ('рублями','рублям','рублях'):
        case={'рублями':'i','рублям':'d','рублях':'p'}[unit]
    elif re.search(r'\b(?:от|до|около|более|менее|порядка|без|с)\s*$',before,re.I):case='g'
    elif re.search(r'\bк\s*$',before,re.I):case='d'
    last=value%10;teen=11<=value%100<=14
    singular=last==1 and not teen
    if case=='n':noun='рубль' if singular else 'рубля' if 2<=last<=4 and not teen else 'рублей'
    else:noun={'g':('рубля','рублей'),'d':('рублю','рублям'),
        'p':('рубле','рублях'),'i':('рублём','рублями')}[case][not singular]
    after=match.string[match.end():]
    period='.' if unit.endswith('.') and (not after.strip() or re.match(r'\s+[А-ЯЁA-Z]',after)) else ''
    return num2words(value,lang='ru',case=case)+' '+noun+period


def normalize_speech(text):
    """Normalize explicit years/rubles and two known grammatical slips only."""
    text=BAD_YEAR.sub(repair_year,text)
    text=YEAR.sub(spoken_year,text)
    text=MONEY.sub(spoken_money,text)
    text=re.sub(r'\bдве(?=\s+миллион(?:а|ов)\b)',lambda m:capitalized_like('два',m[0]),text,flags=re.I)
    # A full inflected noun removes the unstable stress in the reported phrase.
    # Preserve Авто.ру/Авто.ru, АвтоВАЗ and hyphenated names.
    text=re.sub(r'\b(у\s+)авто\b(?![\w-]|\.(?:ru|ру)\b)',lambda m:m[1]+'автомобиля',text,flags=re.I)
    return text
