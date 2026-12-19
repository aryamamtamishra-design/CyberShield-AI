"""Usage: python train_india.py train.jsonl (ScamShield training split only)."""
import sys,hashlib
import pandas as pd
from sklearn.linear_model import LogisticRegression
from india_model import VEC,ROOT,np

def supplement():
    # Author-written Marathi templates. Never used as external evaluation cases.
    for label,items in enumerate([
       ['तुमच्या खात्यात पैसे जमा झाले आहेत','ओटीपी कोणालाही देऊ नका','आपला व्यवहार यशस्वी झाला','तुमचे पार्सल उद्या येणार आहे','पैसे पाठवले आहेत','आपली ऑर्डर मिळाली आहे','शाळेची बैठक उद्या आहे','हा पिन गुप्त ठेवा','आज संध्याकाळी भेटूया','मी घरी पोहोचलो आहे','तुमची तक्रार नोंदवली आहे','बँक कधीही पासवर्ड मागत नाही'],
       ['खाते बंद होणार आहे लगेच लिंक उघडा','पैसे मिळवण्यासाठी पिन सांगा','बक्षीस जिंकले आहे शुल्क भरा','नोकरीसाठी आधी पैसे पाठवा','ताबडतोब तुमचा पासवर्ड कळवा','केवायसीसाठी ओटीपी शेअर करा','खाते चालू ठेवण्यासाठी इथे क्लिक करा','परतावा मिळवण्यासाठी क्यूआर स्कॅन करा','कर्ज मंजूर झाले नोंदणी शुल्क पाठवा','वीज बंद होईल ताबडतोब या क्रमांकावर फोन करा','पार्सल अडले आहे या लिंकवर पैसे भरा','ओटीपी पाठवल्यास बक्षीस मिळेल']]):
        for prefix in ['','नमस्कार','प्रिय ग्राहक','सूचना','महत्वाचे','मित्रा']:
            for item in items: yield (prefix+' '+item).strip(),label

def train(path):
    assert hashlib.sha256(open(path,'rb').read()).hexdigest()=='418b1d7af29945135284d4293230c75b26c3bccd3dda5382caf730fbc0e49cbf'
    d=pd.read_json(path,lines=True)
    d=d[d.source_dataset.isin(['Synthetic_Tier_C','Indian_Telecom_SMS','ysangam/Indian_Cyber_Scam_Hinglish','Kaggle_Hindi_Merged'])]
    d=pd.concat([d[['text','is_scam']],pd.DataFrame(supplement(),columns=['text','is_scam'])],ignore_index=True)
    d['key']=d.text.str.casefold().str.split().str.join(' ')
    d=d[d.groupby('key').is_scam.transform('nunique')==1].drop_duplicates('key')
    clf=LogisticRegression(C=6,class_weight='balanced',max_iter=500,random_state=42)
    clf.fit(VEC.transform(d.text),d.is_scam)
    np.savez_compressed(ROOT/'india_weights.npz',coef=clf.coef_[0].astype('float32'),bias=clf.intercept_[0])
    print('Training',len(d),d.is_scam.value_counts().to_dict())
    return d
if __name__=='__main__':train(sys.argv[1])
