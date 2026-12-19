import unittest, json, time, statistics
import pandas as pd
import numpy as np
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score
from engine import ROOT, load_model, scan
DATA = ROOT/'data' if (ROOT/'data/test.csv').exists() else ROOT
class Integration(unittest.TestCase):
 @classmethod
 def setUpClass(cls): cls.model=load_model()
 @unittest.skipUnless((DATA/'test.csv').exists(), 'Run prepare.py locally to generate dataset splits')
 def test_saved_metrics(self):
  d=pd.read_csv(DATA/'test.csv'); m=json.loads((ROOT/'metrics.json').read_text()); p=self.model.predict(d.text)
  self.assertAlmostEqual(accuracy_score(d.label,p),m['test_report']['accuracy']); self.assertAlmostEqual(f1_score(d.label,p,average='macro'),m['test_report']['macro avg']['f1-score']); self.assertEqual(confusion_matrix(d.label,p,labels=m['labels']).tolist(),m['confusion_matrix'])
 def test_inputs(self):
  for s in ['', '   ', 'x'*10001]:
   with self.assertRaises(ValueError): scan(self.model,s)
  for s in ['hello see you tomorrow','Verify your OTP immediately','https://example.com','नमस्ते','🛡️','<script>alert(1)</script>','x'*10000]:
   o=scan(self.model,s); self.assertIn(o['label'],self.model.classes_); self.assertAlmostEqual(sum(o['probabilities'].values()),1); self.assertTrue(all(0<=v<=1 for v in o['probabilities'].values()))
 def test_rules(self):
  self.assertIn('OTP or password language',scan(self.model,'Verify OTP')['warnings'])
 @unittest.skipUnless((DATA/'test.csv').exists(), 'Run prepare.py locally to generate dataset splits')
 def test_split(self):
  a,b,c=[pd.read_csv(DATA/f'{s}.csv') for s in ['train','validation','test']]; sets=[set(d.text) for d in [a,b,c]]; self.assertEqual(sum(map(len,sets)),len(set.union(*sets)))
 @unittest.skipUnless((DATA/'test.csv').exists(), 'Run prepare.py locally to generate dataset splits')
 def test_latency(self):
  d=pd.read_csv(DATA/'test.csv'); times=[]
  for s in d.text.head(100):
   t=time.perf_counter(); scan(self.model,s); times.append((time.perf_counter()-t)*1000)
  print(f'100 warm scans: median {statistics.median(times):.2f} ms; p95 {np.percentile(times,95):.2f} ms')
if __name__=='__main__': unittest.main(verbosity=2)
