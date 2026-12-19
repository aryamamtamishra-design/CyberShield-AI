"""Offline number-plan and place-name lookups. Never infer device position."""
import re
from functools import lru_cache
from pathlib import Path
from zipfile import ZipFile, BadZipFile
from clues import WEB, STOP, norm

def number_plan(raw):
    import phonenumbers as pn
    from phonenumbers import geocoder
    from phonenumbers.geocoder import country_name_for_number
    raw = raw.strip()
    unknown = ('Unknown', 'Unavailable')
    if not raw:
        return unknown
    if re.fullmatch(r'\+[1-9]\d{0,2}', raw):
        regions = pn.region_codes_for_country_code(int(raw[1:]))
        if len(regions) == 1 and regions[0] != '001':
            from geonamescache import GeonamesCache
            return GeonamesCache().get_countries().get(regions[0], {}).get("name") or 'Unknown', 'Prefix only'
        return ('Shared code' if regions else 'Unknown', 'Unavailable')
    if not re.fullmatch(r'\+[0-9 ().-]{5,30}', raw):
        return unknown
    try:
        n = pn.parse(raw, None)
    except pn.NumberParseException:
        return unknown
    if not pn.is_valid_number(n):
        return unknown
    country = country_name_for_number(n, 'en') or 'Unknown'
    area = 'Unavailable'
    if pn.number_type(n) == pn.PhoneNumberType.FIXED_LINE:
        hint = geocoder.description_for_number(n, 'en')
        if hint and hint != country:
            area = hint
    return country, area

@lru_cache(maxsize=1)
def india_index():
    states, names = {}, {}
    skip = STOP | set('just open near more back town good land road park main dear area post school police phone hospital station hotel last national india state change amount from offer number shopping shop daily only your here there this that will best real thank games safe send loan data great plan'.split())
    with ZipFile(Path(__file__).with_name('IN.zip')) as z, z.open('IN.txt') as f:
        for line in f:
            r = line.decode('utf8').rstrip('\n').split('\t')
            if len(r)<19 or r[8]!='IN':
                continue
            if r[7]=='ADM1':
                states[r[10]]=re.sub('^(State of |Union Territory of |National Capital Territory of )','',r[2])
            if r[6]!='P' or not (r[7].startswith('PPLA') or int(r[14] or 0)>=5000):
                continue
            for name in {norm(r[1]), norm(r[2])}:
                if len(name)>=4 and name not in skip:
                    names.setdefault(name,set()).add((r[2],r[10],float(r[4]),float(r[5])))
    return states, names

def mentions(text):
    try:
        states, names = india_index()
    except (OSError, BadZipFile, KeyError, ValueError):
        return None
    body = WEB.sub(' ',re.sub(r'\S+@\S+', ' ', text))
    words = re.findall(r"[a-z]+(?:-[a-z]+)*",norm(body))
    result = {}
    i = 0
    while i<len(words) and len(result)<12:
        for size in range(min(5,len(words)-i),0,-1):
            key = ' '.join(words[i:i+size])
            if key not in names:
                continue
            hits = names[key]
            if len(hits)>1:
                result[key]=(key.title(), 'Multiple matches', None, None)
            else:
                city, code, lat, lon = next(iter(hits))
                result[key]=(city,states.get(code,'Unknown'),lat,lon)
            i+=size
            break
        else:
            i+=1
    return list(result.values())
