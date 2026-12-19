"""Usage: python validate_india.py train.jsonl ultra_premium_scam_dataset.csv synthetic_audited.csv"""
import json,sys,hashlib
import pandas as pd
from sklearn.metrics import confusion_matrix,accuracy_score,precision_score,recall_score,f1_score
from train_india import train
from india_model import VEC,ROOT,predict,weights

def metrics(group,title):
    y=group.label.eq('scam')
    pred=group.pred
    tn,fp,fn,tp=confusion_matrix(y,pred,labels=[False,True]).ravel()
    return dict(Slice=title,N=len(y),Accuracy=accuracy_score(y,pred),Precision=precision_score(y,pred,zero_division=0),
                Recall=recall_score(y,pred,zero_division=0),F1=f1_score(y,pred,zero_division=0),FP=int(fp),FN=int(fn),TP=int(tp),TN=int(tn))

if __name__=='__main__':
    d=train(sys.argv[1])
    weights.cache_clear()
    known=VEC.transform(d.text)
    stats=[]
    for path,title,digest in zip(sys.argv[2:],['Karan Verma','Ridham115'],['3f55ed6f161d0b5f5dafde8b41b5134c8b64b7f854dc34cc265b946927e21bb6','45bde5f156a1a42698bab209e32bcd41b3639013d772f644cc3208ed39fb61e2']):
        assert hashlib.sha256(open(path,'rb').read()).hexdigest()==digest
        f=pd.read_csv(path).rename(columns={'message':'text'})
        assert set(f.label)<= {'scam','safe','legit'}
        f=f[f.language.isin(['Hindi','English','Hinglish','en','hi','hinglish','mr_en'])].copy()
        before=len(f)
        f['key']=f.text.str.casefold().str.split().str.join(' ')
        f=f.drop_duplicates('key')
        sim=VEC.transform(f.text)@known.T
        f=f[sim.max(axis=1).toarray().ravel()<.90].copy()
        f['pred']=predict(f.text)>=.5
        print(title,before,len(f))
        stats.append(metrics(f,title+' / All'))
        for lang,g in f.groupby('language'):
            stats.append(metrics(g,title+' / '+lang))
    (ROOT/'external.json').write_text(json.dumps(stats,indent=2))
    print(pd.DataFrame(stats).round(3).to_string(index=False))
