"""Compact review archive: protocol, code, derived tables and logs only. No clones, blobs, jars, GitHub response
caches, credentials or source trees. Raw per-site tables (sites.csv.gz) are summarised by
analysis/*/caller_identities.csv.gz and kept out of the archive; file_scope.csv.gz records are included."""
from su import *
import zipfile

ALLOWED={'.md','.csv','.json','.log','.txt','.py','.java','.gz'}


def main():
    frozen_check()
    target=HERE/'scaleup_review_archive.zip'
    members=[p for p in HERE.glob('*') if p.is_file() and p.suffix in {'.md','.json','.py','.java','.txt'}]
    members+=[INPUTS/'caller_audit_results.csv']
    for p in sorted(OUT.rglob('*')):
        if not p.is_file() or p.suffix not in ALLOWED:continue
        if p.name=='sites.csv.gz':continue
        members.append(p)
    for name in ('batch.log','api.log','errors.log','artifacts.log','storage.log','frame.log','validation_run.log','timings.log'):
        if (CACHE/name).exists():members.append(CACHE/name)
    members.append(ROOT/'PROGRESS.md')
    with zipfile.ZipFile(target.with_suffix('.tmp'),'w',zipfile.ZIP_DEFLATED) as z:
        for m in members:
            assert m.suffix in ALLOWED|{'.csv'},m
            assert '.cache/repos' not in str(m) and '.cache/gh' not in str(m) and '.cache/m2' not in str(m)
            z.write(m,m.relative_to(ROOT).as_posix())
    target.with_suffix('.tmp').replace(target)
    print(target,target.stat().st_size,len(members))


if __name__=='__main__':main()
