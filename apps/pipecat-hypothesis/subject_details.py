"""Literal listing facts used only when the employee requests that detail."""
import re

from num2words import num2words
from plan_context import plan_need, selected_subject, subject_sources

DIGITS=('ноль','один','два','три','четыре','пять','шесть','семь','восемь','девять')


def unique(values):
    values=set(values)
    return next(iter(values)) if len(values)==1 else None


def known_subject_details(session):
    need=plan_need(session)
    selected=selected_subject(session)
    description=selected.get('subjectDescription','')
    result={}
    identifiers=[]
    pattern=r'\b(?:номер\s+(?:объявления|лота)|(?:объявление|лот)\s*(?:№|номер))\s*[:№#-]*\s*([0-9]{3,20})(?![0-9])'
    for match in re.finditer(pattern,need,re.I):
        # A spaced continuation is ambiguous; never silently take its prefix.
        if not re.match(r'\s+[0-9]',need[match.end():]):identifiers.append(match[1])
    identifier=unique(identifiers)
    if identifier:result['identifier']=identifier

    years=re.findall(r'^\s*-?\s*Год выпуска\s*\(year\)\s*:\s*((?:19|20)[0-9]{2})\s*$',description,re.I|re.M)
    if not re.search(r'Год выпуска\s*\(year\)',description,re.I):
        # An owner-history date is not a manufacturing year. Only an explicit
        # year in the selected title/script title may supply this fallback.
        titles=[selected.get('subjectTitle',''),subject_sources(session).get('script_title') or '']
        years=[year for title in titles for year in re.findall(r'(?<![0-9])((?:19|20)[0-9]{2})\s+год(?:а|у|ом)?\b',title,re.I)]
    year=unique(years)
    if year:result['year']=year

    runs=re.findall(r'^\s*-?\s*Пробег,?\s*км\s*\(run\)\s*:\s*([0-9][0-9 \u00a0\u202f]*)\s*$',description,re.I|re.M)
    run=unique([re.sub(r'\s','',value) for value in runs])
    if run and int(run)>0:result['condition']='used'
    elif re.search(r'(?:^|[;\n])\s*пробег\s*[-:]\s*с\s+пробегом\b',need,re.I):result['condition']='used'
    return result


def subject_detail_replies(details):
    replies={}
    if 'identifier' in details:
        replies['identifier']='Номер объявления: '+' '.join(DIGITS[int(digit)] for digit in details['identifier'])+'.'
    if 'year' in details:
        value=num2words(int(details['year']),lang='ru',to='ordinal',case='g')
        replies['year']=value[0].upper()+value[1:]+' года.'
    if details.get('condition')=='used':replies['condition']='С пробегом.'
    return replies
