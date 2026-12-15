from pathlib import Path
import csv
import hashlib
import json
import subprocess
import sys
from collections import Counter
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
OLD=HERE.parent/'pilot'
sys.path.insert(0,str(OLD))
import extract as ex
from collect import git
CACHE=HERE/'.cache'
OUT=HERE/'data'
CACHE.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)

def read(name):
    return ex.rows(name)

def save(name,rows,fields=None):
    rows=list(rows)
    path=OUT/(name+'.csv')
    with path.with_suffix('.tmp').open('w',newline='') as f:
        w=csv.DictWriter(f,fields or list(dict.fromkeys(k for r in rows for k in r)))
        w.writeheader();w.writerows(rows)
    path.with_suffix('.tmp').replace(path)

def repo(p):
    return OLD/'.cache'/(p['repo'].replace('/','__')+'.git')

def link(p,sha,path,line=1):
    return f"https://github.com/{p['repo']}/blob/{sha}/{quote(path)}#L{line}"

def verify():
    for line in (OLD/'REPLAY_SHA256.txt').read_text().splitlines():
        h,path=line.split(maxsplit=1)
        assert hashlib.sha256((OLD/path).read_bytes()).hexdigest()==h,path
    m=read('methods');s=read('snapshots');g={v['method_id']:v for v in read('growth')}
    cells=Counter((int(v['observed_external'])>0,g[v['method_id']]['comparable']=='True') for v in s if v['day']=='0')
    days=Counter((v['external_complete']=='False',int(v['plausible_unresolved'])>0) for v in s)
    save('baseline',[dict(baseline_positive=k[0],exact=k[1],methods=n) for k,n in sorted(cells.items())])
    save('missing_cross_tab',[dict(incomplete=a,same_name_unresolved=b,method_days=days[a,b]) for a in [False,True] for b in [False,True]])
    print(len(m),len(s),len({v['sha'] for v in s}),cells,days)

if __name__=='__main__':verify()
