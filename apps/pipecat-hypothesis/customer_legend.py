"""Per-call fictional customer identity, separate from verified seller facts."""
import re
import secrets
from customer_grammar import customer_gender


def calling_number_suffix(value):
    """Use only the actual dialer's numeric caller ID, never the called number."""
    if not isinstance(value,str) or not re.fullmatch(r'\+?[\d ()-]+',value):return None
    digits=re.sub(r'\D','',value)
    return digits[-4:] if 10<=len(digits)<=15 else None


def choose_name(prompt):
    explicit=re.findall(r'[Тт]ы\s+([А-ЯЁ][а-яё-]+)\s*,\s*(?:женщина|мужчина)',prompt)
    if explicit:return explicit[-1]
    female=customer_gender(prompt)=='female'
    names=('Анна','Мария','Елена','Ольга','Наталья','Ирина','Татьяна','Екатерина') if female else (
        'Алексей','Дмитрий','Сергей','Михаил','Иван','Андрей','Николай','Павел')
    return secrets.choice(names)
