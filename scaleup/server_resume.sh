#!/bin/sh
# Resume the scale-up on another host. Checks requirements, re-enables deferred repositories, and starts the
# resumable runner (finished repositories are skipped). Nothing runs project code: javac only parses/attributes.
# Environment: PY (python 3.10 with pyarrow, numpy), SCALEUP_JDK (JDK home; javac 26.0.1 was used), WORKERS (default 6).
set -e
cd "$(dirname "$0")"
mkdir -p .cache
PY=${PY:-python3.10}; WORKERS=${WORKERS:-6}
: "${SCALEUP_JDK:?set SCALEUP_JDK to the JDK home, e.g. /usr/lib/jvm/jdk-26}"
export SCALEUP_JDK
echo "python: $($PY -c 'import sys,pyarrow,numpy;print(sys.version.split()[0],"pyarrow",pyarrow.__version__,"numpy",numpy.__version__)')"
echo "javac:  $("$SCALEUP_JDK/bin/javac" -version 2>&1)"
echo "git:    $(git --version)"
gh auth status >/dev/null 2>&1 && echo "gh:     authenticated" || { echo "gh is not authenticated (run: gh auth login)"; exit 1; }
FREE=$(df -Pk . | tail -1 | awk '{print int($4/1048576)}'); echo "free:   ${FREE} GiB"
[ "$FREE" -ge 20 ] || echo "warning: less than 20 GiB free; very large repositories may be deferred again"
$PY - <<'EOF'
import json,pathlib
f=pathlib.Path('data/deferred.json')
if f.exists():
    d=json.loads(f.read_text());pathlib.Path('data/deferred_local_host.json').write_text(json.dumps(d,indent=1))
    f.unlink();print('re-enabled deferred repositories:',', '.join(d))
EOF
$PY test_scaleup.py > .cache/tests_server.log 2>&1 || { tail -20 .cache/tests_server.log; echo 'tests failed: runner NOT started'; exit 1; }
tail -2 .cache/tests_server.log
echo "javac on this host: $("$SCALEUP_JDK/bin/javac" -version 2>&1)" >> .cache/storage.log 2>/dev/null || true
SCALEUP_M2_CAP_GIB=${SCALEUP_M2_CAP_GIB:-6} nohup $PY batch.py --batches 2-56 --workers "$WORKERS" >> .cache/batch_server.log 2>&1 &
echo "runner started (pid $!). Progress: $PY status.py   Log: .cache/batch.log   Resume after interruption: rerun this script."
