"""Review archive: derived tables and notes only (no mirrors, clones, jars, caches, credentials or source trees)."""
from common3 import *
import zipfile

def main():
    target=HERE/'pilot3_review_archive.zip'
    members=[HERE/x for x in ('PILOT_3_REPORT.md','README.md','DATA_DICTIONARY.md','FROZEN_PILOT2_SHA256.txt')]+[ROOT/'PROGRESS.md']
    # rq1_sites.csv (65 MB) is reduced to accepted/possible sites for review; the full table stays in data/.
    sites=[r for r in load('rq1_sites') if r['action']!='exclude'];save('rq1_sites_review',sites)
    members+=[f for f in sorted(OUT.glob('*.csv')) if f.name!='rq1_sites.csv' and not f.name.startswith('cohort83_') or f.name.endswith(('p3_p3trees.csv','p2auto_p2trees.csv','p3_p2trees.csv','direct.csv'))]+sorted(OUT.glob('*.json'))
    members+=[CACHE/x for x in ('timings.log','artifacts.log') if (CACHE/x).exists()]
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as z:
        for m in members:
            if not m.exists():continue
            assert m.suffix in {'.md','.csv','.json','.log','.txt'},m
            z.write(m,m.relative_to(ROOT).as_posix())
    target.with_suffix('.tmp').replace(target)
    print(target,target.stat().st_size,len(members))

if __name__=='__main__':main()
