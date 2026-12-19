"""Refit the validation-selected model. Run with the original data directory."""
from pathlib import Path
import json, joblib, sys
import pandas as pd
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.feature_extraction.text import HashingVectorizer
from sklearn.metrics import classification_report, confusion_matrix
from scipy.sparse import hstack
ROOT=Path(__file__).parent

def chars():
    return HashingVectorizer(n_features=32768,analyzer='char_wb',ngram_range=(3,5))

if __name__=='__main__':
    data=Path(sys.argv[1])
    m=joblib.load(ROOT/'model.joblib')
    train,val,test=[pd.read_csv(data/(s+'.csv')) for s in ['train','validation','test']]
    vec=m['tfidf']
    def transform(d):
        return hstack([vec.transform(d.text),chars().transform(d.text)*.5])
    clf=LogisticRegression(C=1,class_weight='balanced',max_iter=500,random_state=42).fit(transform(train),train.label)
    assert list(clf.classes_)==list(m.classes_)
    v=classification_report(val.label,clf.predict(transform(val)),output_dict=True)
    pred=clf.predict(transform(test))
    stats=json.loads((ROOT/'metrics.json').read_text())
    stats['validation_best']=[row for row in stats['validation_best'] if row['model']!='Word + character LR']
    stats['validation_best'].append(dict(model='Word + character LR',accuracy=v['accuracy'],macro_f1=v['macro avg']['f1-score'],smishing_recall=v['smishing']['recall']))
    cm=confusion_matrix(test.label,pred,labels=stats['labels'])
    stats.update(winner='Word + character LR',selection='Highest validation macro F1 among 18 logistic regression configurations. Previously used test split for regression comparison.',test_report=classification_report(test.label,pred,output_dict=True),confusion_matrix=cm.tolist(),ham_false_positive_rate=float(1-cm[0,0]/cm[0].sum()))
    np.savez_compressed(ROOT/'hybrid.npz',coef=clf.coef_.astype('float32'),bias=clf.intercept_)
    (ROOT/'metrics_v6.json').write_text(json.dumps(stats,indent=2))
    print(cm,stats['test_report']['accuracy'],stats['test_report']['macro avg'])
