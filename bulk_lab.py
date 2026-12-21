"""Bounded model batches and a private temporary SQLite database per import."""
import codecs, csv, io, os, sqlite3
from hashlib import blake2b
from functools import lru_cache
from time import perf_counter
from scipy.special import softmax
from advanced import WordIndex
from engine import hybrid, warnings_for
from india_model import hint, predict
from triage import assess, LEVELS
from lab import HEADER, PRIORITIES, identifiers, amount, suggestion, city_match, india_index

LIMIT=100_000
MAX_BYTES=50_000_000

def decisions(model, messages):
    # assess() uses the binary label alone for multilingual messages.
    english, regional = [], []
    for msg in dict.fromkeys(messages):
        (english if hint(msg)=='English or other' else regional).append(msg)
    result={}
    if english:
        x=model.named_steps['tfidf'].transform(english)
        enc,coef,bias=hybrid()
        classes=model.named_steps['classifier'].classes_
        p=softmax(x@coef[:,:x.shape[1]].T + .5*(enc.transform(english)@coef[:,x.shape[1]:].T)+bias,axis=1)
        for i,msg in enumerate(english):
            label=classes[p[i].argmax()] if x.indptr[i+1]>x.indptr[i] else 'unclassified'
            result[msg]=assess(msg,dict(label=label,warnings=warnings_for(msg),probabilities=dict(zip(classes,p[i]))))[:2]
    if regional:
        for msg,v in zip(regional,predict(regional)):
            result[msg]=assess(msg,dict(label='scam' if v>=.5 else 'other',warnings=[]))[:2]
    return result

def records(f):
    f.seek(0,2)
    if f.tell()>MAX_BYTES:raise ValueError('Maximum file size is 50 MB.')
    f.seek(0)
    try:
        reader=csv.reader(codecs.iterdecode(f,'utf-8-sig'),strict=True)
        cols=[v.strip().lower() for v in next(reader,[])]
        if 'message' not in cols or len(set(cols))!=len(cols) or set(cols)-set(HEADER):
            raise ValueError('Use the template headers. Only message is required.')
        for n,cells in enumerate(reader,1):
            if n>LIMIT:raise ValueError('Maximum 100,000 complaints per batch.')
            if len(cells)!=len(cols) or any(len(v)>2000 or '\0' in v for v in cells):
                raise ValueError(f'Check columns or field length at record {n}.')
            row=dict(zip(cols,(v.strip() for v in cells)))
            if not row['message']:raise ValueError(f'Missing message at record {n}.')
            try:loss=amount(row.get('loss_inr',''))
            except ValueError as exc:raise ValueError(f'Record {n}. {exc}') from None
            yield n,row,loss
    except (csv.Error,UnicodeError):
        raise ValueError('Use a valid UTF-8 CSV with quoted fields.') from None

class Batch:
    def __init__(self):
        self.words=WordIndex()
        self.db=sqlite3.connect('',check_same_thread=False)
        self.db.executescript("""
        PRAGMA cache_size=-8192;
        PRAGMA temp_store=FILE;
        CREATE TABLE cases(id INTEGER PRIMARY KEY,topic,priority,city,lat,lon,loss,suggested,status DEFAULT 'Open',links DEFAULT 0);
        CREATE TABLE refs(kind,token,id INTEGER);
        CREATE TABLE tags(gid INTEGER PRIMARY KEY,kind,token,hits);
        """)
    def close(self):
        self.db.close()

    def finish(self):
        self.db.executescript("""
        CREATE INDEX lookup ON refs(kind,token,id);
        INSERT INTO tags(kind,token,hits) SELECT kind,token,count(*) FROM refs
          GROUP BY kind,token HAVING count(*)>1 ORDER BY count(*) DESC,kind,token;
        CREATE TABLE edges(id INTEGER,gid INTEGER,PRIMARY KEY(gid,id)) WITHOUT ROWID;
        INSERT INTO edges SELECT r.id,t.gid FROM tags t CROSS JOIN refs r
          WHERE t.kind=r.kind AND t.token=r.token;
        CREATE INDEX bycase ON edges(id,gid);
        UPDATE cases SET links=(SELECT count(*) FROM edges WHERE edges.id=cases.id);
        DROP TABLE refs;
        UPDATE tags SET token=NULL;
        """)
        self.refresh()
    def refresh(self):
        self.total,self.linked,self.loss,self.open,self.known=self.db.execute(
            "SELECT count(*),sum(links>0),sum(loss),sum(status='Open'),count(loss) FROM cases").fetchone()
    def register(self):
        out=io.StringIO()
        w=csv.writer(out)
        w.writerow(['Case','Topic','Priority','Status','City','Loss INR','Shared indicators'])
        for i,t,p,s,c,v,tags in self.db.execute("""
            SELECT id,topic,priority,status,city,loss,(SELECT group_concat(kind||' '||gid,' | ')
            FROM edges JOIN tags USING(gid) WHERE edges.id=cases.id) FROM cases ORDER BY id"""):
            w.writerow([f'C{i:03}',t,p,s,c,'' if v is None else f'{v/100:.2f}',tags or ''])
        return out.getvalue().encode('utf-8-sig')

from runtime_guard import IMPORTS,limited

@limited(IMPORTS)
def ingest(f,model,progress=lambda n:None):
    start=perf_counter()
    batch=Batch()
    key=os.urandom(32)
    @lru_cache(maxsize=1024)
    def city(v):
        if not v:return ('Unmapped',None,None)
        try:return city_match(v,india_index())
        except (OSError,ValueError,KeyError):return ('Unmapped',None,None)
    def flush(rows):
        results=decisions(model,[row['message'] for _,row,_ in rows])
        cases,refs=[],[]
        for n,row,loss in rows:
            msg=row['message']
            batch.words.add(msg,key)
            topic,level=results[msg]
            cases.append((n,topic,PRIORITIES[LEVELS.index(level)],*city(row.get('city','')),loss,
                          suggestion(msg) if loss is None else None))
            refs.extend((k,blake2b(v.encode(),key=key,digest_size=16).digest(),n) for k,v in identifiers(row))
        batch.db.executemany('INSERT INTO cases(id,topic,priority,city,lat,lon,loss,suggested) VALUES(?,?,?,?,?,?,?,?)',cases)
        batch.db.executemany('INSERT INTO refs VALUES(?,?,?)',refs)
    try:
        rows=[]
        n=0
        for n,row,loss in records(f):
            rows.append((n,row,loss))
            if len(rows)==512:
                flush(rows)
                rows.clear()
                if n%2048==0:progress(n)
        if not n:raise ValueError('No complaints found.')
        if rows:flush(rows)
        progress(0)
        batch.words.finish()
        batch.finish()
        batch.seconds=perf_counter()-start
        return batch
    except BaseException:
        batch.close()
        raise
    finally:
        city.cache_clear()
