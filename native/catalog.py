"""Rebuildable viewer index and per-element lookup; source USD remains authoritative."""
import hashlib,json,os,sqlite3,threading
from pathlib import Path
from core import ROOT,scene_path,bim_metadata,read,write
_lock=threading.Lock()
def prepare(folder):
    files=[scene_path(folder),folder/'model/building.usdc',folder/'project.json',ROOT/'native_ifc.py',Path(__file__)]
    signature=[(str(f),f.stat().st_size,f.stat().st_mtime_ns) for f in files if f.is_file()]
    key=hashlib.sha256(json.dumps(signature).encode()).hexdigest();dest=ROOT/'.cache/catalog'/key
    with _lock:
        if not (dest/'index.json').exists():
            dest.mkdir(parents=True,exist_ok=True);meta=bim_metadata(folder)
            temp=dest/'elements.pending.sqlite';temp.unlink(missing_ok=True)
            with sqlite3.connect(temp) as db:
                db.execute('CREATE TABLE elements(guid TEXT PRIMARY KEY, value TEXT NOT NULL)')
                db.executemany('INSERT INTO elements VALUES(?,?)',((g,json.dumps(r)) for g,r in meta['elements'].items()))
            os.replace(temp,dest/'elements.sqlite')
            index={k:v for k,v in meta.items() if k!='elements'}
            index['elements']={g:{k:r[k] for k in ('name','ifc_class','usd_prim') if k in r}|{'attributes':{'PredefinedType':r.get('attributes',{}).get('PredefinedType')}} for g,r in meta['elements'].items()}
            write(dest/'index.pending.json',index);os.replace(dest/'index.pending.json',dest/'index.json')
    return dest
def element(folder,guid):
    dest=prepare(folder)
    with sqlite3.connect(dest/'elements.sqlite') as db:row=db.execute('SELECT value FROM elements WHERE guid=?',(guid,)).fetchone()
    return json.loads(row[0]) if row else None
