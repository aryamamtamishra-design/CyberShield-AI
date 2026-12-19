"""Session-only complaint analysis. Only derived summaries are exported."""
import csv, io, re
from collections import defaultdict, Counter
from datetime import datetime,timezone
from decimal import Decimal
from location_clues import india_index,norm

SAMPLE=[
 ('Nagpur','Bank account suspended. Verify your OTP now at https://kyc.example/verify. Contact help@desk.example.',12500),
 ('Mumbai','KYC update at https://kyc.example/bank. Send payment to refund@upi.',3400),
 ('Nagpur','I lost Rs 8,000 to a cashback request from refund@upi. Call +91 90000 00001.',8000),
 ('Pune','Fake bank agent used +91 90000 00001 and asked for my PIN.',0),
 ('Delhi','Courier asked for a delivery fee at https://parcel.example/pay.',1200),
 ('Mumbai','Parcel held at customs. Pay now at https://parcel.example/release.',2400),
 ('Nagpur','An interview fee was requested by jobs@hire.example.',5500),
 ('Bengaluru','Job offer demanded an advance. Reply to jobs@hire.example.',7500),
 ('Chennai','Prize draw requested a registration fee. No payment made.',0),
 ('Pune','I received an unsolicited loan offer and reported it.',None)]
STATES=['Open','In review','Escalated','Closed']
PRIORITIES=['High','Medium','Low']
HEADER=['message','city','loss_inr','phone','upi','email','domain']
def demo_csv():
    buf=io.StringIO()
    writer=csv.writer(buf)
    writer.writerow(HEADER)
    for city,msg,loss in SAMPLE:writer.writerow([msg,city,loss,'','','',''])
    return buf.getvalue()

def amount(value):
    value=str(value).strip()
    if not value:return None
    if not re.fullmatch(r'\d{1,10}(?:\.\d{1,2})?',value):
        raise ValueError('Enter a non-negative INR amount without commas, or leave it blank.')
    return int(Decimal(value)*100)

def money(paise):
    if paise is None:return 'Unknown'
    return '₹'+format(Decimal(paise)/100,',.2f').removesuffix('.00')

def suggestion(msg):
    # Never add extracted values to totals before operator confirmation.
    found=re.findall(r'(?i)(?:₹|\bINR\s*|\bRs\.?\s*)\s*([0-9][0-9,]*(?:\.\d{1,2})?)(?![\d.\w])',msg)
    if len(found)!=1:return None
    try:return amount(found[0].replace(',',''))
    except ValueError:return None

ADDRESS=re.compile(r'(?<![\w.+-])([a-z0-9][a-z0-9._+-]{0,63})@([a-z0-9-]+(?:\.[a-z0-9-]+)*)(?![\w-])',re.I)
NUMBER=re.compile(r'(?<!\d)(?:\+?91[ -]?)?([6-9](?:[ -]?\d){9})(?!\d)')
HOST=re.compile(r'(?<![\w@.-])(?:https?://)?((?:[a-z0-9-]+\.)+[a-z]{2,24})(?![\w-]|\.\w)',re.I)
def identifiers(row):
    msg=row['message'].lower()
    found=set()
    for key,kind in [('message',None),('upi','UPI'),('email','Email')]:
        for a,b in ADDRESS.findall(row.get(key,'').lower()):
            found.add((kind or ('Email' if '.' in b else 'UPI'),a+'@'+b))
    for n in NUMBER.findall(msg+' ; '+row.get('phone','')):
        found.add(('Phone',re.sub(r'\D','',n)))
    for host in HOST.findall(ADDRESS.sub(' ',msg)+' ; '+row.get('domain','').lower()):
        found.add(('Domain',host.removeprefix('www.')))
    return sorted(found)[:32]

def city_match(text,index):
    states,names=index
    hits=names.get(norm(text.strip()),set())
    if len(hits)!=1:return ('Unmapped',None,None)
    name,code,lat,lon=next(iter(hits))
    return (name,lat,lon)

def build(raw,classify):
    if len(raw)>500000:raise ValueError('Choose a CSV under 500 KB.')
    try:
        reader=csv.reader(io.StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
        columns=[v.strip().lower() for v in next(reader,[])]
        if 'message' not in columns or len(set(columns))!=len(columns) or set(columns)-set(HEADER):
            raise ValueError('Use the template headers. Only message is required.')
        data=[]
        for n,cells in enumerate(reader,1):
            if n>100:raise ValueError('Maximum 100 complaints per batch.')
            if len(cells)!=len(columns) or any(len(c)>2000 or '\x00' in c for c in cells):
                raise ValueError(f'Check columns or field length at record {n}.')
            row=dict(zip(columns,(c.strip() for c in cells)))
            if not row['message']:raise ValueError(f'Missing message at record {n}.')
            try:loss=amount(row.get('loss_inr',''))
            except ValueError as exc:raise ValueError(f'Record {n}. {exc}') from None
            data.append((row,loss))
    except (csv.Error,UnicodeError):
        raise ValueError('Use a valid UTF-8 CSV with quoted fields.') from None
    if not data:raise ValueError('No complaints found.')
    from triage import assess
    try:index=india_index()
    except (OSError,ValueError,KeyError):index=({}, {})
    cases=[]; shared=defaultdict(list)
    for n,(row,loss) in enumerate(data,1):
        cid=f'C{n:03}'
        msg=row['message']
        topic,level,_=assess(msg,classify(msg))
        for item in identifiers(row):shared[item].append(cid)
        city,lat,lon=city_match(row.get('city',''),index)
        cases.append(dict(id=cid,city=city,lat=lat,lon=lon,topic=topic,status=STATES[0],
            priority={'Review first':'High','Check':'Medium','Standard':'Low'}[level],
            loss=loss,suggested=suggestion(msg) if loss is None else None,links=[]))
    lookup={c['id']:c for c in cases}
    serial=Counter()
    for (kind,value),members in shared.items():
        if len(members)<2:continue
        serial[kind]+=1
        tag=f'{kind} {serial[kind]:02}'
        for cid in members:lookup[cid]['links'].append(tag)
    return cases

def links_for(cases):
    groups=defaultdict(list)
    for c in cases:
        for tag in c['links']:groups[tag].append(c['id'])
    return dict(sorted(groups.items(),key=lambda x:(-len(x[1]),x[0])))

def summary(cases):
    return [{'Case':c['id'],'Status':c['status'],'Priority':c['priority'],'Topic':c['topic'],
        'City':c['city'],'Reported INR':None if c['loss'] is None else f"{c['loss']/100:.2f}",
        'Shared indicators':', '.join(c['links'])} for c in cases]

def pdf(cases,source):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.colors import HexColor
    buf=io.BytesIO()
    doc=Canvas(buf,pagesize=A4)
    doc.setTitle('Investigation Lab | Batch summary')
    groups=links_for(cases)
    now=datetime.now(timezone.utc).strftime('%d %b %Y   %H:%M UTC')
    def write(x,y,t,size=10,bold=False,color='#162743'):
        doc.setFillColor(HexColor(color));doc.setFont('Helvetica-Bold' if bold else 'Helvetica',size)
        doc.drawString(x,y,str(t))
    def page(title):
        doc.setFillColor(HexColor('#101e39'));doc.rect(0,735,596,107,stroke=0,fill=1)
        write(34,805,'CYBERSHIELD   /   INVESTIGATION LAB      •      '+source.upper(),10,True,'#74ebda')
        write(34,766,title,22,True,'#ffffff')
        write(34,36,'Independent prototype   /   '+now+'    /    Page '+str(doc.getPageNumber()),9)
        write(34,54,'Shared indicators are leads only. City counts describe reports. Amounts are unverified.',9)
    page('Complaint summary')
    total=sum(c['loss'] or 0 for c in cases)
    lines=[f"{len(cases)} complaints     /     {sum(bool(c['links']) for c in cases)} linked cases     /     {len(groups)} shared indicators",
        'Reported loss   INR '+money(total)[1:]+'     /     '+str(sum(c['loss'] is None for c in cases))+' unknown amounts',
        '     /     '.join(f"{k}  {sum(c['status']==k for c in cases)}" for k in STATES)]
    for i,line in enumerate(lines):write(34,698-i*23,line,11,True)
    write(34,594,'Reported cities',14,True)
    for i,(city,count) in enumerate(Counter(c['city'] for c in cases).most_common(8)):
        write(34,565-i*18,f'{city}   /   {count} cases')
    write(34,386,'Shared indicators',14,True)
    y=360
    if not groups:write(34,y,'No repeated indicators detected.')
    for tag,members in groups.items():
        for i in range(0,len(members),13):
            if y<90:doc.showPage();page('Shared indicators');y=700
            write(34,y,tag,10,True);write(120,y,'   '.join(members[i:i+13]),9);y-=18
    for i,c in enumerate(cases):
        if i%27==0:
            doc.showPage();page('Case register')
            for x,label in zip([34,85,171,238,365,466],['ID','Status','Priority','Topic','Reported city','INR']):
                write(x,700,label,10,True)
        for x,value in zip([34,85,171,238,365,466],[c['id'],c['status'],c['priority'],c['topic'],c['city'][:19],money(c['loss']).replace('₹','')]):
            write(x,676-(i%27)*22,value,9)
    doc.save()
    return buf.getvalue()
