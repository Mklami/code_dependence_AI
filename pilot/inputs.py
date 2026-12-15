"""Seekable HTTP range cache for the frozen AIDev Parquet files."""
import hashlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile

import pyarrow.parquet as pq

ROOT = Path(__file__).resolve().parent
CACHE = ROOT / '.cache'
DATA = ROOT / 'data'
CACHE.mkdir(exist_ok=True)
DATA.mkdir(exist_ok=True)
REV = 'b8dc67df93e7c11f6f20c84129db7232eb1ec253'
HF = 'https://huggingface.co'
API = HF + '/api/datasets/hao-li/AIDev'


def fetch(url, path, byte_range=None):
    if not path.exists():
        with tempfile.NamedTemporaryFile(dir=CACHE, delete=False) as tmp:
            args = ['curl', '-fsSL', '--max-time', '150', '--retry', '3']
            if byte_range:
                args += ['-r', '%d-%d' % byte_range]
            try:
                subprocess.run(args + [url, '-o', tmp.name], check=True)
                if byte_range and os.stat(tmp.name).st_size != byte_range[1]-byte_range[0]+1:
                    raise IOError('Server did not return requested byte range')
                os.replace(tmp.name, path)
            finally:
                Path(tmp.name).unlink(missing_ok=True)
    return path


def metadata():
    revision = json.loads(fetch(API+'/revision/v5', CACHE/'revision.json').read_text())
    assert revision['sha'] == REV
    return {x['path']: x for x in json.loads(fetch(API+'/tree/'+REV+'?limit=100', CACHE/'tree.json').read_text())}


class Remote(io.RawIOBase):
    def __init__(self, name):
        self.name = name
        self.size = metadata()[name]['size']
        self.pos = 0

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = [0, self.pos, self.size][whence] + offset
        return self.pos

    def read(self, n=-1):
        end = self.size if n < 0 else min(self.pos+n, self.size)
        if end <= self.pos:
            return b''
        key = f'{self.pos}-{end-1}'
        url = f'{HF}/datasets/hao-li/AIDev/resolve/{REV}/{self.name}?range={key}'
        data = fetch(url, CACHE/f'{REV}_{self.name}_{key}', (self.pos,end-1)).read_bytes()
        self.pos = end
        return data


def parquet(name):
    return pq.ParquetFile(Remote(name+'.parquet'), pre_buffer=False)


if __name__ == '__main__':
    for name in ['repository','pull_request','all_pull_request']:
        p = parquet(name)
        print(name, p.metadata.num_rows, p.num_row_groups, p.schema_arrow.names, flush=True)
