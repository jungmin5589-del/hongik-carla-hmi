"""Exercise native HTTP audio delivery without starting the CARLA engine."""
import json
import threading
import unittest
import urllib.request
from http.server import ThreadingHTTPServer
from types import SimpleNamespace
from unittest.mock import patch
from native_carla import handler


class NativeCabinRoutes(unittest.TestCase):
    def test_catalog_range_and_head_reach_the_recording_provider(self):
        calls=[]
        def stream(request,head=False,highway=False):
            calls.append((request.headers.get('Range'),head))
            request.send_response(206)
            request.send_header('Content-Type','audio/mpeg')
            request.send_header('Content-Length','3')
            request.send_header('Content-Range','bytes 0-2/10')
            request.end_headers()
            if not head:request.wfile.write(b'abc')
        server=ThreadingHTTPServer(('127.0.0.1',0),handler(SimpleNamespace()))
        threading.Thread(target=server.serve_forever,daemon=True).start()
        base='http://127.0.0.1:'+str(server.server_port)
        try:
            with patch('cabin_recording.catalog',return_value={'available':True,'url':'/api/cabin-audio/drive.mp3'}),patch('cabin_recording.stream',side_effect=stream):
                with urllib.request.urlopen(base+'/api/cabin-audio') as r:
                    self.assertTrue(json.load(r)['available'])
                for method in ('GET','HEAD'):
                    req=urllib.request.Request(base+'/api/cabin-audio/drive.mp3',headers={'Range':'bytes=0-2'},method=method)
                    with urllib.request.urlopen(req) as r:
                        self.assertEqual(r.status,206)
                        self.assertEqual(r.headers['Content-Range'],'bytes 0-2/10')
                        self.assertEqual(r.read(),b'' if method=='HEAD' else b'abc')
                self.assertEqual(calls,[('bytes=0-2',False),('bytes=0-2',True)])
        finally:server.shutdown();server.server_close()


if __name__=='__main__':unittest.main()
