"""Shared paths, configuration and helpers for the scale-up. Pilot 1-3 directories are read-only inputs.

Nothing here writes into pilot/, pilot2/ or pilot3/. The AIDev range cache, GitHub response cache, clones,
Maven artifacts and per-tree evidence live under scaleup/.cache (git-ignored)."""
from pathlib import Path
import csv
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
P1=ROOT/'pilot';P2=ROOT/'pilot2';P3=ROOT/'pilot3'
CACHE=HERE/'.cache';OUT=HERE/'data';INPUTS=HERE/'inputs'
for d in (CACHE,OUT):d.mkdir(exist_ok=True)
CONFIG=json.loads((HERE/'config_v1.json').read_text())
PY=sys.executable

# Pilot-1 modules are imported read-only; their AIDev range cache is redirected to scaleup/.cache/aidev.
sys.path.insert(0,str(P1))
import inputs as _inputs                                   # noqa: E402
_inputs.CACHE=CACHE/'aidev';_inputs.CACHE.mkdir(exist_ok=True)
from inputs import parquet, REV                            # noqa: E402
from screen import utc, order                              # noqa: E402
from collect import AI, BOT, integration                   # noqa: E402

CUTOFF=CONFIG['merge_cutoff']
DAYS=CONFIG['days']
JAVA=Path(os.environ.get('SCALEUP_JDK',CONFIG['jdk']))/'bin'   # host override; record the javac version used


def git(r,*args,check=True):
    p=subprocess.run(['git','--git-dir',str(r),*args],capture_output=True,text=True)
    if check and p.returncode:raise subprocess.CalledProcessError(p.returncode,args,p.stdout,p.stderr)
    return p.stdout.strip()


def frozen_check():
    """Pilot 1, 2 and 3 outputs must be byte-identical to their recorded inventories."""
    for base,inv in ((P1,P1/'REPLAY_SHA256.txt'),(P2,P3/'FROZEN_PILOT2_SHA256.txt'),(P3,HERE/'FROZEN_PILOT3_SHA256.txt')):
        for line in inv.read_text().splitlines():
            h,path=line.split(maxsplit=1)
            assert hashlib.sha256((base/path).read_bytes()).hexdigest()==h,('prior output changed',base.name,path)
    return True


def load(name,d=OUT):
    p=d/(name+'.csv')
    if not p.exists():return []
    with p.open() as f:return list(csv.DictReader(f))


def save(name,rows,fields=None,d=OUT):
    rows=list(rows);path=d/(name+'.csv');path.parent.mkdir(parents=True,exist_ok=True)
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    with path.with_suffix('.tmp').open('w',newline='') as f:
        w=csv.DictWriter(f,fields,extrasaction='ignore');w.writeheader();w.writerows(rows)
    path.with_suffix('.tmp').replace(path)


def jdump(path,obj):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    tmp=path.with_name(path.name+'.tmp');tmp.write_text(json.dumps(obj));tmp.replace(path)


def gzdump(path,obj):
    path=Path(path);tmp=path.with_name(path.name+'.tmp')
    with gzip.open(tmp,'wt',compresslevel=3) as f:json.dump(obj,f)
    tmp.replace(path)


def gzload(path):
    with gzip.open(path,'rt') as f:return json.load(f)


def link(repo,sha,path,line=1):
    return f"https://github.com/{repo}/blob/{sha}/{quote(path)}#L{line}"


def digest(*xs):
    return hashlib.sha256(json.dumps(xs,ensure_ascii=False,sort_keys=True,default=str).encode()).hexdigest()


def seeded(x):
    return hashlib.sha256(f"{CONFIG['seed']}:{x}".encode()).hexdigest()


def log(name,text):
    with (CACHE/(name+'.log')).open('a') as f:f.write(datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ ')+text.rstrip('\n')+'\n')


# ----------------------------------------------------------------------------- GitHub (read-only GET, cached)
GH=CACHE/'gh';GH.mkdir(exist_ok=True)


class NotFound(LookupError):pass


def gh(path,cache=True):
    name=GH/(hashlib.sha256(path.encode()).hexdigest()[:2])/('gh-'+hashlib.sha256(path.encode()).hexdigest()+'.json')
    if cache and name.exists():
        obj=json.loads(name.read_text())
        if isinstance(obj,dict) and obj.get('__not_found__'):raise NotFound(obj['msg'])
        return obj
    search=path.startswith('search/')
    for attempt in range(12):
        r=subprocess.run(['gh','api','--method','GET','-i',path],capture_output=True,text=True)
        head,_,body=r.stdout.partition('\r\n\r\n') if '\r\n\r\n' in r.stdout else r.stdout.partition('\n\n')
        remaining=re.search(r'(?im)^x-ratelimit-remaining:\s*(\d+)',head);reset=re.search(r'(?im)^x-ratelimit-reset:\s*(\d+)',head)
        if r.returncode==0:
            if remaining and int(remaining[1])<(2 if search else 150) and reset:
                wait=max(0,int(reset[1])-time.time())+5;log('api',f'pause {int(wait)}s remaining={remaining[1]} search={search}');time.sleep(wait)
            break
        err=(r.stderr+head).lower()
        if 'http 404' in err or 'not found' in err or 'http 422' in err or 'http 451' in err or 'http 410' in err:
            if cache:jdump(name,{'__not_found__':True,'msg':r.stderr.strip()[:200]})
            raise NotFound(r.stderr.strip()[:200])
        if 'rate limit' in err or 'secondary' in err or 'http 403' in err or 'http 429' in err:
            wait=(max(0,int(reset[1])-time.time())+5) if reset and remaining and remaining[1]=='0' else 60*(attempt+1)
            log('api',f'rate limited; sleeping {int(wait)}s ({path[:80]})');time.sleep(min(wait,3700));continue
        time.sleep(10*(attempt+1))
    else:raise RuntimeError(r.stderr[:300])
    obj=json.loads(body)
    if cache:jdump(name,obj)
    return obj


def gh_pages(path,limit=30):
    out=[]
    for page in range(1,limit+1):
        batch=gh(path+('&' if '?' in path else '?')+f'per_page=100&page={page}')
        out+=batch
        if len(batch)<100:break
    return out


def free_gib():
    return shutil.disk_usage(HERE).free/2**30


def du(path):
    try:return int(subprocess.run(['du','-sk',str(path)],capture_output=True,text=True).stdout.split()[0])*1024
    except Exception:return 0
