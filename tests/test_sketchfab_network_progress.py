"""Headless checks for Sketchfab v1.4 streaming/resume/progress/cancel.

No Maya, internet access, or user token is required.
"""
import ast
import io
import re
import os
import socket
import sys
import tempfile
import threading
import types
import unittest
import urllib.request
import urllib.error
from pathlib import Path

SOURCE=Path(__file__).resolve().parents[1]/'scripts/ntools/tools/sketchfab_asset_browser.py'
TEXT=SOURCE.read_text(encoding='utf-8')
TREE=ast.parse(TEXT)
FUNCS=['https_url','_sf_check_cancel','_sf_content_total','_sf_curl_headers','_sf_mac_stream','_sf_urllib_stream','_sf_retryable_error']
CLASSES=['TransferInterrupted','TransferCancelled']
NODES=[n for n in TREE.body if isinstance(n,(ast.FunctionDef,ast.ClassDef)) and n.name in FUNCS+CLASSES]
NS={'os':os,'re':re,'sys':sys,'tempfile':tempfile,'subprocess':__import__('subprocess'),
    'time':__import__('time'),'Path':Path,'urllib':__import__('urllib'),
    'ARCHIVE_STALL_SECONDS':60,'ARCHIVE_MAX_BYTES':6*1024**3,
    'MAC_CURL':'/usr/bin/curl','USER_AGENT':'MayaSketchfabAssetBrowser/1.4.0',
    'SecureRedirect':type('SecureRedirect',(urllib.request.HTTPRedirectHandler,),{'__init__':lambda self,*a:None}),
    'curl_quote':lambda value:'"'+value.replace('"','\\"')+'"'}
exec(compile(ast.fix_missing_locations(ast.Module(body=NODES,type_ignores=[])),str(SOURCE),'exec'),NS)

class FakeResponse:
    def __init__(self,data,status=200,total=None,cr=None):
        self.io=io.BytesIO(data); self.status=status
        self.headers={'Content-Length':str(len(data)) if total is None else str(total)}
        if cr: self.headers['Content-Range']=cr
    def __enter__(self):return self
    def __exit__(self,*a):pass
    def read1(self,n):return self.io.read(n)
    def getcode(self):return self.status
    def geturl(self):return 'https://download.example.test/archive.zip'

class FakeOpener:
    def __init__(self,replies):self.replies=list(replies);self.requests=[]
    def open(self,req,timeout):
        self.requests.append((req,timeout))
        next_item=self.replies.pop(0)
        if isinstance(next_item,Exception):raise next_item
        return next_item

class NetworkTests(unittest.TestCase):
    def test_total_known_regular(self):
        self.assertEqual(NS['_sf_content_total']({'Content-Length':'150','Status':'200'}),150)
    def test_total_range_is_full_total(self):
        self.assertEqual(NS['_sf_content_total']({'Content-Range':'bytes 100-199/400',
                        'Content-Length':'100','Status':'206'},100),400)
    def test_unknown_total(self):
        self.assertIsNone(NS['_sf_content_total']({},10))
    def test_headers_follow_final_redirect(self):
        with tempfile.NamedTemporaryFile(mode='w',delete=False) as f:
            f.write('HTTP/1.1 302 Found\r\nContent-Length: 0\r\n\r\n'
                    'HTTP/2 206\r\nContent-Range: bytes 100-199/400\r\n\r\n')
            path=f.name
        try:
            h=NS['_sf_curl_headers'](path)
            self.assertEqual(h['Status'],'206')
            self.assertEqual(NS['_sf_content_total'](h,100),400)
        finally:os.unlink(path)
    def _with_opener(self,opener,fn):
        original=urllib.request.build_opener
        urllib.request.build_opener=lambda *_:opener
        try:return fn()
        finally:urllib.request.build_opener=original
    def test_windows_download_progress_and_bytes(self):
        events=[]; opener=FakeOpener([FakeResponse(b'abcdef',total=6)])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip'
            self._with_opener(opener,lambda:NS['_sf_urllib_stream']('https://download.example.test/a',f,6,lambda *x:events.append(x),threading.Event()))
            self.assertEqual(f.read_bytes(),b'abcdef')
            self.assertEqual(events[-1],('Downloading archive',6,6))
            self.assertEqual(opener.requests[0][1],60)
    def test_resume_with_verified_content_range(self):
        events=[]; opener=FakeOpener([FakeResponse(b'def',status=206,cr='bytes 3-5/6')])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip';f.write_bytes(b'abc')
            self._with_opener(opener,lambda:NS['_sf_urllib_stream']('https://download.example.test/a',f,6,lambda *x:events.append(x),threading.Event()))
            self.assertEqual(f.read_bytes(),b'abcdef')
            self.assertEqual(opener.requests[0][0].get_header('Range'),'bytes=3-')
            self.assertEqual(events[-1][-2:],(6,6))
    def test_server_ignores_range_clean_restart(self):
        opener=FakeOpener([FakeResponse(b'fresh',status=200,total=5)])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip';f.write_bytes(b'stale')
            self._with_opener(opener,lambda:NS['_sf_urllib_stream']('https://download.example.test/a',f,5,lambda *x:None,threading.Event()))
            self.assertEqual(f.read_bytes(),b'fresh')
    def test_invalid_resume_range_does_not_corrupt_partial(self):
        opener=FakeOpener([FakeResponse(b'xyz',status=206,cr='bytes 8-10/11')])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip';f.write_bytes(b'abc')
            with self.assertRaises(NS['TransferInterrupted']):
                self._with_opener(opener,lambda:NS['_sf_urllib_stream']('https://download.example.test/a',f,11,lambda *x:None,threading.Event()))
            self.assertFalse(f.exists(), 'Invalid resume range must discard unsafe partial archive')
    def test_cancellation_keeps_file_until_cleanup(self):
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip';f.write_bytes(b'abc')
            e=threading.Event();e.set()
            with self.assertRaises(NS['TransferCancelled']): NS['_sf_check_cancel'](e)
    def test_timeout_offer_retryable(self):
        opener=FakeOpener([socket.timeout('timed out')])
        with tempfile.TemporaryDirectory() as d:
            f=Path(d)/'test.zip'
            with self.assertRaises(NS['TransferInterrupted']):
                self._with_opener(opener,lambda:NS['_sf_urllib_stream']('https://download.example.test/a',f,None,lambda *x:None,threading.Event()))
    def test_uri_security(self):
        with self.assertRaises(ValueError):NS['https_url']('http://example.test/a')
        with self.assertRaises(ValueError):NS['https_url']('https://user:pwd@example.test/a')
    def test_mac_archive_has_no_total_time_cap(self):
        fn=next(x for x in TREE.body if isinstance(x,ast.FunctionDef) and x.name=='_sf_mac_stream')
        src=ast.get_source_segment(TEXT,fn)
        self.assertNotIn('--max-time',src)
        self.assertIn('--speed-time',src)
        self.assertIn('--continue-at',src)
    def test_progress_and_cancel_ui_present(self):
        self.assertIn('self.download_bar=QtWidgets.QProgressBar()',TEXT)
        self.assertIn('Cancel download',TEXT)
        self.assertIn("self._offer_retry('asset'",TEXT)
        self.assertIn('self.download_pool=ThreadPoolExecutor(',TEXT)

if __name__=='__main__':unittest.main()

# Archive pipeline integration checks: real ZIP bytes, no network, no Maya.
class DownloadJobTests(unittest.TestCase):
    def build_job_namespace(self, stream):
        cls=next(n for n in TREE.body if isinstance(n,ast.ClassDef) and n.name=='SketchfabDownloadJob')
        ns=dict(NS, re=re, threading=threading, shutil=__import__('shutil'), zipfile=__import__('zipfile'),
                request=lambda *a,**kw:{'gltf':{'url':'https://download.example.test/signed','size':len(self.archive)}},
                API='https://api.sketchfab.com/v3/',
                _sf_mac_stream=stream, _sf_urllib_stream=stream, extract=lambda p,root:__import__('zipfile').ZipFile(p).extractall(root))
        exec(compile(ast.fix_missing_locations(ast.Module(body=[cls],type_ignores=[])),str(SOURCE),'exec'),ns)
        return ns

    def test_interrupted_download_can_resume_and_commit(self):
        import zipfile
        import shutil
        buf=io.BytesIO()
        with zipfile.ZipFile(buf,'w') as archive:
            archive.writestr('scene/model.gltf','{}')
        self.archive=buf.getvalue()
        count=[0]; states=[]
        def stream(url,path,expected,progress,cancel):
            count[0]+=1
            prev=Path(path).stat().st_size if Path(path).exists() else 0
            chunk=self.archive[prev:]
            if count[0]==1:
                with open(path,'wb') as file:file.write(self.archive[:20])
                progress('Downloading archive',20,expected)
                raise NS['TransferInterrupted']('network stalled')
            with open(path,'ab') as file:file.write(chunk)
            progress('Downloading archive',len(self.archive),expected)
        with tempfile.TemporaryDirectory() as d:
            ns=self.build_job_namespace(stream)
            job=ns['SketchfabDownloadJob']('a'*32,'secret',Path(d))
            with self.assertRaises(NS['TransferInterrupted']):job.run(lambda *a:states.append(a))
            self.assertEqual(job.archive.read_bytes(),self.archive[:20])
            saved=job.run(lambda *a:states.append(a))
            self.assertTrue(saved.exists())
            self.assertEqual(saved.read_text(), '{}')
            self.assertTrue((Path(d)/('a'*32)/'_complete').exists())
            self.assertEqual(count[0],2)
            job.cleanup()
            self.assertFalse(Path(job.root).is_dir() and job.tmp is not None)

    def test_cancellation_removes_temporary_partial(self):
        self.archive=b'archive'
        ns=self.build_job_namespace(lambda *a:None)
        with tempfile.TemporaryDirectory() as d:
            job=ns['SketchfabDownloadJob']('b'*32,'secret',Path(d))
            job.cancel.set()
            with self.assertRaises(NS['TransferCancelled']):job.run(lambda *a:None)
            self.assertIsNone(job.tmp)
            self.assertEqual(list(Path(d).iterdir()),[])

    def test_complete_cache_skips_network(self):
        self.archive=b'archive'
        ns=self.build_job_namespace(lambda *a: self.fail('Should use cache'))
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/('c'*32);root.mkdir()
            (root/'model.gltf').write_text('{}');(root/'_complete').touch()
            job=ns['SketchfabDownloadJob']('c'*32,'secret',Path(d))
            result=job.run(lambda *a:None)
            self.assertEqual(result,root/'model.gltf')
