"""Review aids for redacted SMS. Topics and priority are transparent rules."""
import csv
from io import StringIO
import re

DEMO = [
    'Nagpur bank alert. Your account has been suspended. Verify your OTP now at https://bank.example',
    'Your parcel from Mumbai is held at Delhi customs. Pay the fee now at https://parcel.example',
    'Can we meet at college tomorrow at 10?',
    'Congratulations! You have won a cash prize. Call now to claim your reward.',
    'Your UPI refund is ready. Share your PIN to receive payment.',
    'Job offer in Pune. Pay a registration fee to confirm your interview.',
    'I will pick you up at Nagpur station after lunch.',
    'Free entry to win a prize! Text WIN to 80000 now',
]
TOPICS = [
    ('UPI & payments',r'\b(?:upi|paytm|phonepe|gpay|qr code)\b'),
    ('Delivery & customs',r'\b(?:parcel|courier|customs|shipment|delivery)\b'),
    ('Recruitment',r'\b(?:job|interview|recruitment|hiring|vacancy)\b'),
    ('Prizes & promotions',r'\b(?:prize|lottery|reward|won|jackpot|giveaway)\b'),
    ('Banking & KYC',r'\b(?:kyc|bank|banking|debit|credit card|account)\b'),
    ('Account access',r'\b(?:otp|password|passcode|pin|login)\b')
]
LEVELS = ['Review first','Check','Standard']

def assess(text, out):
    topic=next((title for title,pattern in TOPICS if re.search(pattern,text,re.I)),'General')
    flags=set(out['warnings'])
    if out['label']=='scam':return topic,LEVELS[0],'India model flagged a possible scam. Verify manually.'
    if out['label']=='other':return topic,LEVELS[1],'Experimental multilingual result. Verify manually.'
    if out['label']=='smishing':
        return topic,LEVELS[0],'SMS phishing is the top model class.'
    if re.search(r'\b(share|enter|send|provide|verify|confirm)\b.{0,55}\b(otp|pin|password|passcode)\b',text,re.I|re.S):
        return topic,LEVELS[0],'A request verb appears near a credential term. Check for negation.'
    if {'Link present','Urgency language'} <= flags:
        return topic,LEVELS[0],'A link appears with urgency language.'
    if out['label']=='unclassified':
        return topic,LEVELS[1],'No model vocabulary matched.'
    if max(out['probabilities'].values())<.6:
        return topic,LEVELS[1],'Top model score below 60%.'
    if out['label']=='spam' or flags or topic!='General':
        return topic,LEVELS[1],'Spam prediction, keyword match or topic cue.'
    return topic,LEVELS[2],'No priority rule matched. Safety remains unverified.'

def parse_batch(raw):
    if len(raw)>512000:
        raise ValueError('Use a CSV smaller than 500 KB.')
    try:
        reader=csv.reader(StringIO(raw.decode('utf-8-sig'),newline=''),strict=True)
        if next(reader,None)!=['message']:
            raise ValueError('Use exactly one column named message.')
        texts=[]
        for i,row in enumerate(reader,2):
            if len(row)!=1 or not 1<=len(row[0].strip())<=2000 or '\x00' in row[0]:
                raise ValueError(f'Check record {i}. Enter one message of 1–2,000 characters.')
            texts.append(row[0].strip())
            if len(texts)>100:
                raise ValueError('Upload a maximum of 100 messages.')
    except (csv.Error,UnicodeError):
        raise ValueError('Use a valid UTF-8 CSV with quoted fields.') from None
    if not texts:
        raise ValueError('Add at least one message.')
    return texts
