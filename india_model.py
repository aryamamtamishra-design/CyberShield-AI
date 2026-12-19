"""Binary Indian message screening, separate from the English three-class model."""
from functools import lru_cache
from pathlib import Path
import re
import numpy as np
from sklearn.feature_extraction.text import HashingVectorizer
from scipy.special import expit

ROOT=Path(__file__).parent
VEC=HashingVectorizer(analyzer='char_wb',ngram_range=(3,5),n_features=131072,alternate_sign=True)
EXAMPLES={
 'Hindi':'आपका बैंक खाता बंद होने वाला है। तुरंत लिंक खोलें और अपना ओटीपी भेजें।',
 'Marathi':'तुमचे बँक खाते बंद होईल. लगेच या लिंकवर क्लिक करून ओटीपी पाठवा.',
 'Hinglish':'Aapka bank account block ho jayega. Abhi link par click karo aur OTP bhejo.'
}
def hint(t):
    t=t.casefold()
    if re.search(r'[\u0900-\u097f]',t):
        if re.search('तुमच|आपले|तुम्ह|करा|पाठवा|आहे|खाते|होईल|लगेच|नका|मला|झाल|मिळ|वरती|भरावे|आजच|येणार|उद्या|मराठी',t):
            return 'Marathi likely'
        if re.search('आपक|अपन|तुरंत|है|होग|भेज|करें|कीजिए|खाता|कृपया|मुझे',t):
            return 'Hindi likely'
        return 'Devanagari · language uncertain'
    if re.search(r'\b(aap\w*|apka|apna|apni|karo|kijiye|karein|bhej\w*|milega|abhi|jaldi|turant|wala|raha|wali|hai|hain|hoga|karen|karo|jayega|karna|karo|nahi|mat|aaya|batao|paise|kripya|karlo|kare|karne|tujhe|humne)\b',t):
        return 'Hinglish likely'
    return 'English or other'

@lru_cache(maxsize=1)
def weights():
    with np.load(ROOT/'india_weights.npz',allow_pickle=False) as d:
        return d['coef'],float(d['bias'])

def predict(texts):
    coef,bias=weights()
    return expit(VEC.transform(texts)@coef+bias)

def enrich(text,out,force=False):
    language=hint(text)
    out['language']=language
    if language=='English or other' and not force:
        return out
    score=float(predict([text])[0])
    out.update(india=True,label='scam' if score>=.5 else 'other',
               probabilities={'scam':score,'other':1-score},features=[])
    if re.search('ओटीपी|पासवर्ड|पिन',text) and 'OTP or password language' not in out['warnings']:
        out['warnings'].append('OTP or password language')
    if re.search('लगेच|तुरंत|तात्काळ|बंद हो|abhi|jaldi|turant',text,re.I) and 'Urgency language' not in out['warnings']:
        out['warnings'].append('Urgency language')
    if re.search('खात|बँक|बैंक|पैसे|रुपये',text) and 'Financial language' not in out['warnings']:
        out['warnings'].append('Financial language')
    return out
