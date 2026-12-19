import json,time,pathlib,joblib,pandas as pd,numpy as np, sklearn
from scipy.sparse import load_npz
from sklearn.naive_bayes import MultinomialNB
from sklearn.linear_model import LogisticRegression
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import accuracy_score,f1_score,classification_report,confusion_matrix
from sklearn.pipeline import Pipeline
from sklearn.dummy import DummyClassifier
p=pathlib.Path(__file__).parent
X=load_npz(p/'train_features.npz'); V=load_npz(p/'validation_features.npz'); y=pd.read_csv(p/'train.csv').label; v=pd.read_csv(p/'validation.csv').label
labels=['ham','spam','smishing']; rows=[]; winners={}
for name,models in [('Naive Bayes',[MultinomialNB(alpha=a) for a in [.1,.5,1]]),('Logistic Regression',[LogisticRegression(C=c,class_weight=w,max_iter=1000,random_state=42) for c in [1,10] for w in [None,'balanced']]),('Random Forest',[RandomForestClassifier(n_estimators=n,max_depth=d,class_weight='balanced',random_state=42,n_jobs=2) for n,d in [(100,20),(100,None),(200,None)]])]:
 for m in models:
  start=time.perf_counter(); m.fit(X,y); elapsed=time.perf_counter()-start; pred=m.predict(V); row={'model':name,'params':m.get_params(),'accuracy':accuracy_score(v,pred),'macro_f1':f1_score(v,pred,average='macro'),'smishing_recall':classification_report(v,pred,output_dict=True,zero_division=0)['smishing']['recall'],'seconds':elapsed}; rows.append(row)
  if name not in winners or row['macro_f1']>winners[name][0]['macro_f1']: winners[name]=(row,m)
name,(best,m)=max(winners.items(),key=lambda z:z[1][0]['macro_f1']); pipe=Pipeline([('tfidf',joblib.load(p/'tfidf.joblib')),('classifier',m)]); joblib.dump(pipe,p/'model.joblib',compress=3)
test=pd.read_csv(p/'test.csv'); pred=pipe.predict(test.text); cm=confusion_matrix(test.label,pred,labels=labels); report=classification_report(test.label,pred,labels=labels,output_dict=True,zero_division=0); result={'sklearn_version':sklearn.__version__,'selection':'validation macro F1; no refit; test only selected model','validation_best':[r for r,m in winners.values()],'all_trials':rows,'winner':name,'test_report':report,'confusion_matrix':cm.tolist(),'labels':labels,'ham_false_positive_rate':float((cm[0,1]+cm[0,2])/cm[0].sum()),'baseline_accuracy':float((test.label=='ham').mean())}; (p/'metrics.json').write_text(json.dumps(result,indent=2)); print(json.dumps({k:v for k,v in result.items() if k!='all_trials'},indent=2)); pd.DataFrame({'actual':test.label,'predicted':pred}).to_csv(p/'test_predictions.csv',index=False)
