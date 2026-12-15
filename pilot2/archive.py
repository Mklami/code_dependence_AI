"""One small review archive: derived tables and notes only (no mirrors, caches, credentials or source trees)."""
from common import *
import zipfile

def main():
    target=HERE/'pilot2_review_archive.zip'
    members=[HERE/'PILOT_2_REPORT.md',HERE/'README.md',HERE/'DATA_DICTIONARY.md',HERE.parent/'PROGRESS.md',HERE.parent/'AIDev_followup_pilot.md']
    members+=sorted(OUT.glob('*.csv'))+sorted((OUT/'stage_a').glob('*'))
    members+=[CACHE/x for x in ('artifacts.log','trees-v2.log','timings.log') if (CACHE/x).exists()]
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as z:
        for m in members:
            assert m.suffix in {'.md','.csv','.log'},m
            z.write(m,m.relative_to(HERE.parent).as_posix())
    target.with_suffix('.tmp').replace(target)
    print(target,target.stat().st_size,len(members))

if __name__=='__main__':main()
