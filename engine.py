import re, joblib
import numpy as np
from scipy.special import softmax
from fit_v6 import chars
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).parent

def load_model():
    return joblib.load(ROOT/'model.joblib')

@lru_cache(maxsize=1)
def _names(vectorizer):
    """Cache only the fixed training vocabulary, never user input."""
    return vectorizer.get_feature_names_out()

@lru_cache(maxsize=1)
def hybrid():
    with np.load(ROOT/'hybrid.npz',allow_pickle=False) as data:
        return chars(),data['coef'],data['bias']

def scan(model, text):
    text = text.strip()
    if not text or len(text) > 10000:
        raise ValueError('Enter 1–10,000 characters.')
    vec = model.named_steps['tfidf']
    clf = model.named_steps['classifier']
    x = vec.transform([text])
    encoder,coef,bias=hybrid()
    fragments=encoder.transform([text])
    probs=softmax((x @ coef[:,:x.shape[1]].T + .5*(fragments @ coef[:,x.shape[1]:].T))[0]+bias)
    classes = clf.classes_
    idx = int(probs.argmax())
    names = _names(vec)
    contributions=sorted(((str(names[j]),float(v*coef[idx,j])) for j,v in zip(x.indices,x.data)),key=lambda t:t[1],reverse=True)
    return {'label':str(classes[idx]),'probabilities':{str(k):float(v) for k,v in zip(classes,probs)},'warnings':warnings_for(text),'features':[(k,v) for k,v in contributions if v>0][:8], 'known_terms':int(x.nnz)}

def warnings_for(text):
    rules={'Link present':r'https?://|www\.', 'OTP or password language':r'\b(otp|password|pin|passcode)\b','Urgency language':r'\b(urgent|immediately|blocked|suspended|expire|now)\b','Prize or reward language':r'\b(won|prize|reward|lottery)\b','Financial language':r'\b(bank|payment|account|upi|refund)\b'}
    return [k for k,p in rules.items() if re.search(p,text,re.I)]
