"""Stage only pinned OpenJFX compile-time artifacts. No project or dependency code runs."""
from common import *
import zipfile

def main():
    versions=set()
    for path in CACHE.glob('tree-*.json'):
        for d in json.loads(path.read_text())['build']['dependencies']:
            if d['group']=='org.openjfx' and d['artifact']=='javafx-controls':versions.add(d['version'])
    # From the frozen mzmine catalog; reject other inputs.
    if not versions:versions={'24.0.2'}
    assert versions<={'24.0.2','26'},versions
    for v in sorted(versions):
        for module in ('base','graphics','controls','fxml'):
            artifact='javafx-'+module
            filename=f'{artifact}-{v}-mac-aarch64.jar'
            uri=f'https://repo.maven.apache.org/maven2/org/openjfx/{artifact}/{v}/{filename}'
            dest=CACHE/filename
            checksum=CACHE/(filename+'.sha1')
            if not checksum.exists():subprocess.run(['curl','-fsSL','--retry','2',uri+'.sha1','-o',str(checksum)],check=True)
            if not dest.exists():
                tmp=dest.with_suffix('.tmp')
                subprocess.run(['curl','-fsSL','--retry','2',uri,'-o',str(tmp)],check=True)
                assert hashlib.sha1(tmp.read_bytes()).hexdigest()==checksum.read_text().strip()
                tmp.replace(dest)
            assert hashlib.sha1(dest.read_bytes()).hexdigest()==checksum.read_text().strip()
            assert zipfile.is_zipfile(dest)
            print(filename,hashlib.sha256(dest.read_bytes()).hexdigest())
if __name__=='__main__':main()
