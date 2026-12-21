"""Process-local limits and session cleanup. No user input in shared caches."""
from contextlib import contextmanager
from threading import BoundedSemaphore
from functools import wraps
from time import monotonic
import sqlite3

IMPORTS=BoundedSemaphore(1)
OCR=BoundedSemaphore(2)
class Busy(ValueError):
    pass

@contextmanager
def capacity(pool):
    if not pool.acquire(blocking=False):
        raise Busy('This server is processing another request. Please retry shortly.')
    try:
        yield
    finally:
        pool.release()

def limited(pool):
    def guard(fn):
        @wraps(fn)
        def run(*args,**kwargs):
            with capacity(pool):
                return fn(*args,**kwargs)
        return run
    return guard

def invalidate_result(ss):
    for key in ('latest','source','report_info','issue'):
        ss.pop(key,None)
    for k in list(ss):
        if k.startswith('disposition_'):ss.pop(k,None)

def clear_history(ss):
    invalidate_result(ss)
    ss['history']=[]
    ss.pop('filter',None)

def purge(ss):
    for name in ('lab_store','lab_example'):
        obj=ss.get(name)
        if obj is not None:
            try:obj.close()
            except sqlite3.Error:pass
    versions={k:ss.get(k,0)+1 for k in ('upload_id','lab_rev','mail_rev')}
    for key in list(ss):
        if key!='page': ss.pop(key,None)
    ss.update(versions)
    ss['history']=[]

def expire_idle(ss,now=None):
    now=monotonic() if now is None else now
    expired=now-ss.get('_last_activity',now)>=1800
    if expired:purge(ss)
    ss['_last_activity']=now
    return expired
