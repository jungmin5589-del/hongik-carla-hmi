"""Optional CC0 highway interior layer; keep recordings out of source control."""
import hashlib,json,os,urllib.request,uuid
from cabin_recording import CACHE,verified_highway

SHA='d78c5af0284e5626610c01a2091c389fb295b2d192fa91b6d55b26ea1668d6f7'
URL='https://bigsoundbank.com/UPLOAD/mp3/3098.mp3'


def prepare():
    CACHE.mkdir(parents=True,exist_ok=True);path=CACHE/'bigsoundbank-3098.mp3'
    if not path.exists() or hashlib.sha256(path.read_bytes()).hexdigest()!=SHA:
        temp=path.with_suffix('.'+uuid.uuid4().hex+'.download')
        try:
            with urllib.request.urlopen(URL,timeout=25) as response:
                data=response.read(16*1024*1024+1)
            if not 1000<len(data)<16*1024*1024 or hashlib.sha256(data).hexdigest()!=SHA:raise ValueError('Recording changed; verify provenance')
            temp.write_bytes(data);os.replace(temp,path)
        finally:
            if temp.exists():temp.unlink()
    record=dict(filename=path.name,title='Car interior, 80 km/h',author='Joseph SARDIN & Axeline T.',
        license='CC0-1.0',source_url='https://bigsoundbank.com/car-interior-80-km-h-s3098.html',download_url=URL,sha256=SHA,recorded_elsewhere=True)
    manifest=CACHE/'highway-manifest.json'
    if manifest.exists():
        import shutil
        shutil.copy2(manifest,manifest.with_suffix('.'+uuid.uuid4().hex+'.backup'))
    manifest.write_text(json.dumps(record,indent=2),encoding='utf-8')
    verified_highway.cache_clear();verified_highway()
    print('Verified CC0 highway interior recording is ready.')


if __name__=='__main__':prepare()
