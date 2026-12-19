import re, joblib
from functools import lru_cache
from pathlib import Path
ROOT=Path(__file__).parent

def load_model():
    return joblib.load(ROOT/'model.joblib')

@lru_cache(maxsize=1)
def _names(vectorizer):
    """Cache only the fixed training vocabulary, never user input."""
    return vectorizer.get_feature_names_out()

def scan(model, text):
    text = text.strip()
    if not text or len(text) > 10000:
        raise ValueError('Enter 1–10,000 characters.')
    vec = model.named_steps['tfidf']
    clf = model.named_steps['classifier']
    x = vec.transform([text])
    probs = clf.predict_proba(x)[0]
    classes = clf.classes_
    idx = int(probs.argmax())
    names = _names(vec)
    contributions=sorted(((str(names[j]),float(v*clf.coef_[idx,j])) for j,v in zip(x.indices,x.data)),key=lambda t:t[1],reverse=True)
    rules={'Link present':r'https?://|www\.', 'OTP or password language':r'\b(otp|password|pin|passcode)\b','Urgency language':r'\b(urgent|immediately|blocked|suspended|expire|now)\b','Prize or reward language':r'\b(won|prize|reward|lottery)\b','Financial language':r'\b(bank|payment|account|upi|refund)\b'}
    return {'label':str(classes[idx]),'probabilities':{str(k):float(v) for k,v in zip(classes,probs)},'warnings':[k for k,p in rules.items() if re.search(p,text,re.I)],'features':[(k,v) for k,v in contributions if v>0][:8], 'known_terms':int(x.nnz)}
