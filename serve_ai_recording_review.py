"""Loopback-only, read-only recording viewer with MP4 byte-range seeking."""
import argparse,http.server,json,mimetypes,re
from pathlib import Path

class Handler(http.server.SimpleHTTPRequestHandler):
    def send_head(self):
        self.remaining=None
        p=Path(self.translate_path(self.path)).resolve()
        if not p.is_relative_to(self.server.root):self.send_error(404);return None
        if p.is_dir():return super().send_head()
        if not p.is_file():self.send_error(404);return None
        size=p.stat().st_size;start=0;end=size-1;requested=self.headers.get('Range')
        if requested:
            match=re.fullmatch(r'bytes=(\d*)-(\d*)',requested.strip())
            if not match or not any(match.groups()):self.send_error(416);return None
            a,b=match.groups()
            if not a:start=max(0,size-int(b))
            else:start=int(a);end=min(size-1,int(b)) if b else size-1
            if start>=size or start>end:
                self.send_response(416);self.send_header('Content-Range','bytes */'+str(size));self.send_header('Content-Length','0');self.end_headers();return None
        stream=p.open('rb');stream.seek(start);self.remaining=end-start+1
        self.send_response(206 if requested else 200)
        self.send_header('Content-Type',mimetypes.guess_type(p.name)[0] or 'application/octet-stream')
        self.send_header('Content-Length',str(self.remaining));self.send_header('Accept-Ranges','bytes')
        if requested:self.send_header('Content-Range',f'bytes {start}-{end}/{size}')
        self.send_header('Cache-Control','no-cache' if p.suffix in ('.html','.json','.md') else 'private, max-age=3600');self.end_headers();return stream

    def copyfile(self,source,output):
        if self.remaining is None:return super().copyfile(source,output)
        try:
            while self.remaining:
                block=source.read(min(65536,self.remaining))
                if not block:break
                output.write(block);self.remaining-=len(block)
        except (BrokenPipeError,ConnectionResetError):pass

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True,type=Path);parser.add_argument('--port',type=int,default=8785);a=parser.parse_args();root=a.root.resolve(strict=True)
    if not (root/'index.html').is_file():raise RuntimeError('Build the recording review first')
    class LocalHandler(Handler):
        def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(root),**kwargs)
    server=http.server.ThreadingHTTPServer(('127.0.0.1',a.port),LocalHandler);server.root=root
    print(json.dumps(dict(kind='hongik-ai-recording-review',url=f'http://127.0.0.1:{a.port}/')),flush=True)
    try:server.serve_forever()
    finally:server.server_close()

if __name__=='__main__':main()
