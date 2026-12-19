"""Offline-only SMS indicators. Never resolve, fetch or follow a supplied host."""
from collections import Counter
from functools import lru_cache
import ipaddress
import re
import unicodedata
from urllib.parse import urlsplit

SAMPLE = ('Nagpur delivery notice: your parcel is held in Mumbai. '
          'Call +44 20 7946 0958 immediately or visit https://parcel.example/track.')
WEB = re.compile(r'(?i)https?://[^\s<>"]+|(?<![\w@.-])(?:[a-z0-9-]{1,63}\.)+(?:[a-z]{2,24}|[0-9]{1,3})\b(?:[/?#][^\s<>"]*)?')
ALIASES = {'new delhi': 'IN', 'nagpur':'IN', 'mumbai':'IN', 'pune':'IN',
           'delhi':'IN', 'kanpur':'IN', 'bengaluru':'IN', 'bangalore':'IN',
           'hyderabad':'IN', 'kolkata':'IN', 'chennai':'IN', 'ahmedabad':'IN',
           'london':'GB','dubai':'AE','new york':'US','sydney':'AU','paris':'FR'}
STOP = set('bank banks reading nice mobile city west east north south union orange victoria sale free spring home new call send mail money online cash contact gift reward win block click support link account order card prize code time today now payment verify help center centre central service business first market green red blue white black'.split())

def norm(s):
    return ''.join(c for c in unicodedata.normalize('NFKD',s.casefold()) if not unicodedata.combining(c))

@lru_cache(maxsize=1)
def gazetteer():
    from geonamescache import GeonamesCache
    db=GeonamesCache()
    countries=db.get_countries()
    index={}
    for c in db.get_cities().values():
        k=norm(c['name'])
        if c['population']<200000 or len(k)<4 or k in STOP: continue
        if k in index and index[k][0]!=c['countrycode']:
            index[k]=('',k,'ambiguous')
        else:
            index[k]=(c['countrycode'],c['name'],'City name')
    for k,cc in ALIASES.items():
        index[k]=(cc,k.title(),'City name')
    for cc,c in countries.items():
        index[norm(c['name'])]=(cc,c['name'],'Country name')
    return countries,index

def links(text,countries):
    found=[]
    def collect(match):
        raw=match.group().rstrip('.,;!)')
        try:
            u=urlsplit(raw if '://' in raw else '//'+raw)
            host=(u.hostname or '').rstrip('.').encode('idna').decode('ascii')
            if not host or len(host)>253: return ' '
        except (ValueError,UnicodeError):
            return ' '
        flags=[]
        if u.username is not None: flags.append('User info in address')
        if u.scheme=='http': flags.append('Plain HTTP')
        if 'xn--' in host: flags.append('Encoded domain')
        try:
            ipaddress.ip_address(host)
            flags.append('Numeric IP address')
            cc=''
        except ValueError:
            suffix=host.split('.')[-1].upper()
            cc='GB' if suffix=='UK' else suffix if suffix in countries else ''
            if len(host.split('.'))>4: flags.append('Many subdomains')
            if host in ('bit.ly','t.co','tinyurl.com','is.gd','rebrand.ly'): flags.append('Shortened link')
        item={'Host':host.replace('.','[.]'),'Suffix region':countries.get(cc,{}).get('name','Unassigned or generic'),
              'Observations':' · '.join(flags) or 'No structural flags','cc':cc}
        if item not in found: found.append(item)
        return ' '
    body=WEB.sub(collect,text)
    return found,body

def places(body,index):
    words=re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*",norm(body))
    result=[]
    i=0
    while i<len(words):
        for n in range(min(5,len(words)-i),0,-1):
            k=' '.join(words[i:i+n])
            if k in index and index[k][0]:
                if index[k] not in result: result.append(index[k])
                i+=n
                break
        else: i+=1
    return result

def analyse(text):
    import phonenumbers as pn
    from phonenumbers import geocoder
    countries,index=gazetteer()
    domains,body=links(text,countries)
    phones=[]
    seen=set()
    for match in pn.PhoneNumberMatcher(body,None,max_tries=100):
        number=match.number
        if not match.raw_string.startswith('+') or str(number) in seen: continue
        seen.add(str(number))
        cc=pn.region_code_for_number(number) or ''
        phones.append({'Prefix':'+'+str(number.country_code),'Numbering region':countries.get(cc,{}).get('name','Shared or unknown'),
                       'Area hint':geocoder.description_for_number(number,'en') or 'Unavailable','cc':cc})
    points=[]
    def add(cc,kind,detail):
        if cc in countries:
            c=countries[cc]
            points.append({'Region':c['name'],'Source':kind,'Clue':detail,'ISO':c['iso3']})
    for cc,name,kind in places(body,index): add(cc,'Text',kind+' · '+name)
    for p in phones: add(p['cc'],'Phone',p['Prefix']+' numbering plan')
    for d in domains: add(d['cc'],'Domain','.'+d['Host'].split('[.]')[-1]+' suffix')
    return domains,phones,points

def summary(points):
    return [{'Country':name,'ISO':iso,'Clues':n} for (name,iso),n in Counter((p['Region'],p['ISO']) for p in points).most_common()]
