import io, zipfile, pathlib, unicodedata, re, json
import pandas as pd
from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from scipy.sparse import save_npz
import joblib
root=pathlib.Path(__file__).parent
base=root.parent
with zipfile.ZipFile(base/'SMS PHISHING DATASET FOR MACHINE LEARNING AND PATTERN RECOGNITION.zip') as z:
 with zipfile.ZipFile(io.BytesIO(z.read(next(n for n in z.namelist() if n.endswith('.zip'))))) as inner:
  df=pd.read_csv(inner.open('Dataset_5971.csv'))
with zipfile.ZipFile(base/'sms+spam+collection.zip') as z:
 u=pd.read_csv(z.open('SMSSpamCollection'),sep='\t',names=['label','text'],quoting=3)
def normalize(s): return re.sub(r'\s+',' ',unicodedata.normalize('NFKC',str(s))).strip()
df.columns=df.columns.str.lower(); df['label']=df.label.str.strip().str.lower(); df=df.dropna(subset=['text','label']); df['text']=df.text.map(normalize); df=df[df.text.ne('')]; df['key']=df.text.str.casefold(); u['key']=u.text.map(normalize).str.casefold(); raw=len(df); counts=df.label.value_counts().to_dict(); conflict=df.groupby('key').label.nunique(); bad=conflict[conflict>1].index; overlap=len(set(df.key)&set(u.key)); dup=int(df.key.duplicated().sum()); df=df[~df.key.isin(bad)]; removed_conflict=raw-len(df); df=df.drop_duplicates('key').drop(columns='key'); df=df[['label','text']].reset_index(drop=True); df.to_csv(root/'cleaned.csv',index=False)
train,rest=train_test_split(df,test_size=.30,random_state=42,stratify=df.label); val,test=train_test_split(rest,test_size=.5,random_state=42,stratify=rest.label)
v=TfidfVectorizer(ngram_range=(1,2),max_features=15000,min_df=2,sublinear_tf=True); X=v.fit_transform(train.text); joblib.dump(v,root/'tfidf.joblib')
for name,d in [('train',train),('validation',val),('test',test)]:
 d.to_csv(root/f'{name}.csv',index=False); save_npz(root/f'{name}_features.npz',v.transform(d.text))
report={'raw':raw,'raw_counts':counts,'uci_rows':len(u),'overlap':overlap,'duplicate_rows':dup,'conflict_groups':len(bad),'conflict_rows_removed':removed_conflict,'cleaned':len(df),'cleaned_counts':df.label.value_counts().to_dict(),'mean_words':df.assign(words=df.text.str.split().str.len()).groupby('label').words.mean().round(2).to_dict(),'splits':{n:{'rows':len(d),'classes':d.label.value_counts().to_dict()} for n,d in [('train',train),('validation',val),('test',test)]},'features':X.shape[1],'train_nonzero':X.nnz}
(root/'report.json').write_text(json.dumps(report,indent=2)); print(json.dumps(report,indent=2))
