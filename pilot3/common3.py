"""Shared paths and helpers for pilot 3. Pilot 1 and pilot 2 are read-only inputs."""
from pathlib import Path
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
from collections import Counter, defaultdict
from urllib.parse import quote

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
P1=ROOT/'pilot'
P2=ROOT/'pilot2'
CACHE=HERE/'.cache'
OUT=HERE/'data'
CACHE.mkdir(exist_ok=True)
OUT.mkdir(exist_ok=True)
sys.path.insert(0,str(P1))
import extract as ex                                   # noqa: E402  (pilot-1 production filter, tokens, refactor screen)
from collect import git, integration, AI, BOT, index_hits  # noqa: E402
from screen import utc, CUTOFF, order                  # noqa: E402

JAVA=ex.JAVA
HISTORY_END='2026-09-30T23:59:59+00:00'
DAYS=[0,30,60,90,180]


def frozen_check():
    """Pilot 1 and pilot 2 outputs must be byte-identical to their recorded inventories."""
    for line in (P1/'REPLAY_SHA256.txt').read_text().splitlines():
        h,path=line.split(maxsplit=1)
        assert hashlib.sha256((P1/path).read_bytes()).hexdigest()==h,('pilot1 changed',path)
    for line in (HERE/'FROZEN_PILOT2_SHA256.txt').read_text().splitlines():
        h,path=line.split(maxsplit=1)
        assert hashlib.sha256((P2/path).read_bytes()).hexdigest()==h,('pilot2 changed',path)
    return True


def p1(name):
    with (P1/'data'/(name+'.csv')).open() as f:return list(csv.DictReader(f))


def p2(name):
    with (P2/'data'/(name+'.csv')).open() as f:return list(csv.DictReader(f))


def load(name):
    with (OUT/(name+'.csv')).open() as f:return list(csv.DictReader(f))


def save(name,rows,fields=None):
    rows=list(rows)
    path=OUT/(name+'.csv')
    fields=fields or list(dict.fromkeys(k for r in rows for k in r))
    with path.with_suffix('.tmp').open('w',newline='') as f:
        w=csv.DictWriter(f,fields,extrasaction='ignore')
        w.writeheader();w.writerows(rows)
    path.with_suffix('.tmp').replace(path)


def jdump(path,obj):
    path=Path(path)
    path.with_suffix('.tmp').write_text(json.dumps(obj))
    path.with_suffix('.tmp').replace(path)


def link(repo,sha,path,line=1):
    return f"https://github.com/{repo}/blob/{sha}/{quote(path)}#L{line}"


def digest(*xs):
    return hashlib.sha256(json.dumps(xs,ensure_ascii=False,sort_keys=True).encode()).hexdigest()


def log(name,text):
    with (CACHE/(name+'.log')).open('a') as f:f.write(text.rstrip('\n')+'\n')
