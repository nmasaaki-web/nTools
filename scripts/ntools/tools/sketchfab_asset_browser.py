# -*- coding: utf-8 -*-
"""Sketchfab Asset Browser v1.4.0 (Windows/macOS, static glTF, Maya 2025+ OpenPBR).
Run entire file in Maya Python Script Editor, or import and call show().
No third-party Python packages. Sketchfab API token belongs to each user.
"""
import os, re, json, struct, base64, zipfile, shutil, tempfile, urllib.request, urllib.parse, urllib.error, hashlib
import sys, subprocess, math
from pathlib import Path
import maya.cmds as c
import maya.api.OpenMaya as om

API = 'https://api.sketchfab.com/v3/'
WIN = 'SketchfabAssetBrowserV1'

def safe(s):
    return re.sub(r'[^a-zA-Z0-9_]', '_', str(s))[:80] or 'asset'

# On macOS, use the OS-provided curl rather than Maya's embedded SSL library.
# Keep certificate and hostname checks enabled on both platforms.
USER_AGENT = 'MayaSketchfabAssetBrowser/1.4.0'
MAC_CURL = '/usr/bin/curl'

def https_url(url):
    parts = urllib.parse.urlsplit(url)
    if parts.scheme.lower() != 'https' or not parts.hostname or parts.username or parts.password:
        raise ValueError('Only HTTPS URLs without embedded credentials are supported.')
    if any(ord(x) < 32 or ord(x) == 127 for x in url):
        raise ValueError('Invalid URL characters.')
    return parts

class SecureRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, authenticated=False):
        self.authenticated = authenticated
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        https_url(newurl)
        if self.authenticated:
            raise ValueError('Unexpected redirect from authenticated Sketchfab API.')
        return super().redirect_request(req, fp, code, msg, headers, newurl)

def curl_quote(value):
    # curl --config syntax; credentials and signed URLs go through stdin,
    # not command-line arguments (which may be visible to other processes).
    if any(ord(x) < 32 or ord(x) == 127 for x in value):
        raise ValueError('Invalid control character in HTTP request.')
    return '"' + value.replace('\\', '\\\\').replace('"', '\\"') + '"'

def mac_download(url, headers, destination, timeout, limit=None):
    https_url(url)
    authenticated = 'Authorization' in headers
    # -q must be the first option: ignore user curlrc, including unsafe defaults.
    args = [MAC_CURL, '-q', '--silent', '--show-error', '--fail',
            '--proto', '=https', '--proto-redir', '=https',
            '--connect-timeout', str(min(10, timeout)), '--max-time', str(timeout),
            '--max-redirs', '5', '--write-out', '%{http_code}', '--config', '-']
    if not authenticated: args.append('--location')
    if limit is not None: args += ['--max-filesize', str(limit)]
    cfg = ['url = ' + curl_quote(url), 'output = ' + curl_quote(str(destination))]
    cfg += ['header = ' + curl_quote(k + ': ' + v) for k, v in headers.items()]
    env = os.environ.copy()
    # Do not inherit Maya's private dynamic libraries or Python CA paths.
    for key in ('DYLD_LIBRARY_PATH','DYLD_FALLBACK_LIBRARY_PATH','DYLD_INSERT_LIBRARIES',
                'SSL_CERT_FILE','SSL_CERT_DIR'):
        env.pop(key, None)
    try:
        result = subprocess.run(args, input=('\n'.join(cfg)+'\n').encode('utf-8'),
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                timeout=timeout+5, env=env, check=False)
    except subprocess.TimeoutExpired:
        raise RuntimeError('macOS HTTPS request timed out.') from None
    except OSError as e:
        raise RuntimeError('Cannot launch macOS system curl: '+str(e)) from None
    code = result.stdout.decode('ascii', errors='replace').strip()
    if result.returncode or not (len(code)==3 and code.isdigit() and 200<=int(code)<300):
        # Do not display curl stderr: it can contain a signed download URL.
        if result.returncode in (35, 51, 58, 60, 77, 83, 90, 91):
            raise RuntimeError('macOS HTTPS certificate/TLS error (curl %s). Check system certificates, date and network proxy.' % result.returncode)
        if result.returncode == 28: raise RuntimeError('macOS HTTPS request timed out.')
        if result.returncode == 63: raise ValueError('Response exceeds size limit.')
        raise RuntimeError('macOS HTTPS request failed (HTTP %s, curl %s).' % (code or 'unknown', result.returncode))
    if limit is not None and Path(destination).stat().st_size > limit:
        raise ValueError('Response exceeds size limit.')

def download_bytes(url, headers, target=None, timeout=90, limit=None):
    https_url(url)
    timeout = max(1, int(math.ceil(timeout)))
    # Always write to a temporary file; failed transfers cannot leave a valid cache.
    directory = str(Path(target).parent) if target is not None else None
    fd, tmp = tempfile.mkstemp(prefix='sf_http_', dir=directory)
    os.close(fd)
    try:
        if sys.platform == 'darwin' and os.path.isfile(MAC_CURL):
            mac_download(url, headers, tmp, timeout, limit)
        else:
            opener = urllib.request.build_opener(SecureRedirect('Authorization' in headers))
            with opener.open(urllib.request.Request(url, headers=headers), timeout=timeout) as r, open(tmp,'wb') as f:
                https_url(r.geturl())
                total = 0
                while True:
                    data = r.read(64*1024)
                    if not data: break
                    total += len(data)
                    if limit is not None and total > limit: raise ValueError('Response exceeds size limit.')
                    f.write(data)
        if target is not None:
            os.replace(tmp, str(target)); return None
        return Path(tmp).read_bytes()
    finally:
        try: os.unlink(tmp)
        except OSError: pass

def request(url, token='', target=None, timeout=90):
    headers = {'User-Agent': USER_AGENT}
    if token:
        if not url.startswith(API): raise ValueError('Unexpected API URL')
        headers['Authorization'] = ('Bearer ' + token[7:] if token.startswith('Bearer ') else 'Token ' + token)
    data = download_bytes(url, headers, target=target, timeout=timeout,
                          limit=None if target is not None else 32*1024*1024)
    if target is None: return json.loads(data.decode('utf-8'))

def local(root, uri):
    p = (root / urllib.parse.unquote(uri)).resolve()
    if not p.is_relative_to(root.resolve()): raise ValueError('Unsafe archive path')
    return p

def extract(z, root):
    with zipfile.ZipFile(z) as archive:
        for f in archive.infolist():
            p = local(root, f.filename)
            if f.is_dir(): p.mkdir(parents=True, exist_ok=True); continue
            p.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(f) as src, open(p, 'wb') as dst: shutil.copyfileobj(src,dst)

def cache_dir():
    root = Path(c.workspace(q=True, rootDirectory=True)) / 'sourceimages' / 'Sketchfab'
    root.mkdir(parents=True, exist_ok=True)
    return root

def acquire(uid, token):
    """Compatibility entry point. UI uses a non-blocking SketchfabDownloadJob.

    Script callers are synchronous and receive TransferInterrupted when the
    connection stalls. The browser offers Retry / Cancel for this condition.
    """
    job=SketchfabDownloadJob(uid,token,cache_dir())
    try:
        return job.run(lambda stage,done,total:None)
    finally:
        job.cleanup()


# Large Sketchfab archives have no absolute 90-second deadline. A transfer
# continues while data arrives. When the connection stalls, the main Qt thread
# offers Retry / Cancel instead of displaying a fatal timeout popup.
ARCHIVE_STALL_SECONDS = 60
ARCHIVE_MAX_BYTES = 6 * 1024 * 1024 * 1024

class TransferInterrupted(Exception):
    """A retryable network interruption; the temporary archive is retained."""

class TransferCancelled(Exception):
    """A user-initiated cancellation; incomplete archive is discarded."""


def _sf_check_cancel(cancel):
    if cancel is not None and cancel.is_set():
        raise TransferCancelled('Download cancelled.')


def _sf_content_total(headers, offset=0):
    """Read transfer total from HTTP headers without mistaking a range for total."""
    if not headers:
        return None
    import re as _re
    value = headers.get('Content-Range', '')
    match = _re.search(r'/([0-9]+)\s*$', value)
    if match:
        return int(match.group(1))
    value = headers.get('Content-Length', '')
    if value.strip().isdigit():
        return int(value) + (offset if headers.get('Status') == '206' else 0)
    return None


def _sf_curl_headers(path):
    """Curl -D may contain redirects; use only the last HTTP header section."""
    try:
        text = Path(path).read_text(encoding='iso-8859-1', errors='replace')
    except OSError:
        return {}
    for block in reversed(re.split(r'\r?\n\r?\n', text)):
        lines = block.splitlines()
        if lines and lines[0].startswith('HTTP/'):
            result = {'Status': lines[0].split()[1] if len(lines[0].split())>1 else ''}
            for line in lines[1:]:
                if ':' in line:
                    k, v = line.split(':', 1)
                    result[k.strip().title()] = v.strip()
            return result
    return {}


def _sf_mac_stream(url, destination, expected, progress, cancel):
    """Watch curl's output file from a worker; URLs and auth never hit argv/logs."""
    import time
    https_url(url)
    path = Path(destination)
    offset = path.stat().st_size if path.exists() else 0
    resume = offset > 0
    fd, header = tempfile.mkstemp(prefix='sf_head_', dir=str(path.parent))
    os.close(fd)
    args = [MAC_CURL, '-q', '--silent', '--show-error', '--fail',
            '--proto', '=https', '--proto-redir', '=https', '--location',
            '--connect-timeout', '20', '--speed-limit', '1',
            '--speed-time', str(ARCHIVE_STALL_SECONDS),
            '--max-filesize', str(ARCHIVE_MAX_BYTES), '--max-redirs', '5',
            '--dump-header', header, '--write-out', '%{http_code}', '--config', '-']
    if resume:
        args += ['--continue-at', '-']
    cfg = ('url = ' + curl_quote(url) + '\noutput = ' +
           curl_quote(str(path)) + '\nheader = ' +
           curl_quote('User-Agent: ' + USER_AGENT) + '\n')
    env = os.environ.copy()
    for key in ('DYLD_LIBRARY_PATH','DYLD_FALLBACK_LIBRARY_PATH',
                'DYLD_INSERT_LIBRARIES','SSL_CERT_FILE','SSL_CERT_DIR'):
        env.pop(key, None)
    proc = None
    try:
        proc = subprocess.Popen(args, stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env)
        proc.stdin.write(cfg.encode('utf-8'))
        proc.stdin.close()
        last_emit = 0.
        total = expected
        while proc.poll() is None:
            if cancel.is_set():
                proc.terminate()
                try: proc.wait(timeout=3)
                except subprocess.TimeoutExpired: proc.kill(); proc.wait()
                raise TransferCancelled('Download cancelled.')
            hdr = _sf_curl_headers(header)
            total = _sf_content_total(hdr,offset) or expected
            done = path.stat().st_size if path.exists() else 0
            if done > ARCHIVE_MAX_BYTES:
                proc.kill(); proc.wait()
                raise ValueError('Archive exceeds 6 GB safety limit.')
            now = time.monotonic()
            if now-last_emit >= .25:
                progress('Downloading archive', done, total)
                last_emit = now
            time.sleep(.12)
        stdout = proc.stdout.read().decode('ascii', errors='replace').strip()
        proc.stderr.read()  # Never expose stderr: it may contain signed URLs.
        _sf_check_cancel(cancel)
        done = path.stat().st_size if path.exists() else 0
        hdr = _sf_curl_headers(header)
        total = _sf_content_total(hdr,offset) or expected
        progress('Downloading archive', done, total)
        if proc.returncode == 33 and resume:
            # Range not supported. A subsequent user-approved retry starts fresh.
            path.unlink(missing_ok=True)
            raise TransferInterrupted('The server did not support resuming; retry will download from the beginning.')
        if proc.returncode == 28:
            raise TransferInterrupted('No data was received for %s seconds.' % ARCHIVE_STALL_SECONDS)
        if proc.returncode:
            if proc.returncode in (35,51,58,60,77,83,90,91):
                raise RuntimeError('HTTPS certificate/TLS validation failed (curl %d).' % proc.returncode)
            if proc.returncode in (18,52,55,56):
                raise TransferInterrupted('The network connection was interrupted (curl %d).' % proc.returncode)
            if proc.returncode == 63:
                raise ValueError('Archive exceeds size safety limit.')
            if stdout in ('401','403'):
                raise TransferInterrupted('The download link expired or was rejected. Retry to obtain a fresh link.')
            raise RuntimeError('Download failed (HTTP %s, curl %d).' % (stdout or 'unknown',proc.returncode))
        if not (stdout.isdigit() and 200<=int(stdout)<300):
            raise RuntimeError('Download failed (HTTP %s).' % (stdout or 'unknown'))
        if resume and stdout != '206':
            # Defensive: never accept a full response appended to a partial ZIP.
            path.unlink(missing_ok=True)
            raise TransferInterrupted('Resume was not accepted. Retry will start a fresh download.')
        if not done:
            raise TransferInterrupted('The downloaded archive is empty.')
        return done
    except OSError as exc:
        raise TransferInterrupted('Could not complete network transfer: '+str(exc)) from None
    finally:
        if proc and proc.poll() is None:
            proc.kill(); proc.wait()
        try: os.unlink(header)
        except OSError: pass


def _sf_urllib_stream(url, destination, expected, progress, cancel):
    """Chunked HTTPS stream for Windows and non-curl environments."""
    import socket
    path = Path(destination)
    offset = path.stat().st_size if path.exists() else 0
    headers = {'User-Agent': USER_AGENT}
    if offset:
        headers['Range'] = 'bytes=%d-' % offset
    opener = urllib.request.build_opener(SecureRedirect(False))
    try:
        with opener.open(urllib.request.Request(url, headers=headers),
                         timeout=ARCHIVE_STALL_SECONDS) as response:
            https_url(response.geturl())
            status = getattr(response, 'status', response.getcode())
            if offset and status != 206:
                # A server ignoring Range sends full data; discard old partial.
                offset = 0
            if offset and status == 206:
                content_range = response.headers.get('Content-Range', '')
                if not content_range.startswith('bytes %d-' % offset):
                    path.unlink(missing_ok=True)
                    raise TransferInterrupted('The server returned an unexpected range. Retry will start fresh.')
            mode = 'ab' if offset else 'wb'
            h = dict(response.headers.items()); h['Status'] = str(status)
            total = _sf_content_total(h,offset) or expected
            done = offset
            progress('Downloading archive', done, total)
            with open(path,mode) as f:
                while True:
                    _sf_check_cancel(cancel)
                    data = response.read1(64*1024) if hasattr(response,'read1') else response.read(64*1024)
                    if not data: break
                    done += len(data)
                    if done > ARCHIVE_MAX_BYTES:
                        raise ValueError('Archive exceeds 6 GB safety limit.')
                    f.write(data)
                    progress('Downloading archive', done, total)
            _sf_check_cancel(cancel)
            if total is not None and done < total:
                raise TransferInterrupted('The connection ended before the archive finished.')
            return done
    except (TimeoutError, socket.timeout) as exc:
        raise TransferInterrupted('No data was received for %s seconds.' % ARCHIVE_STALL_SECONDS) from None
    except urllib.error.HTTPError as exc:
        if exc.code in (408,429,500,502,503,504,416,403):
            if exc.code == 416:
                path.unlink(missing_ok=True)
            raise TransferInterrupted('Download server returned HTTP %d. Retry to obtain a fresh link.' % exc.code) from None
        raise RuntimeError('Download server returned HTTP %d.' % exc.code) from None
    except urllib.error.URLError as exc:
        raise TransferInterrupted('The network connection was interrupted. Please retry.') from None


class SketchfabDownloadJob:
    """Retains partial archive only while a user may choose to retry."""
    def __init__(self, uid, token, project_cache):
        if not re.fullmatch(r'[a-fA-F0-9]{32}',uid):
            raise ValueError('Invalid Sketchfab UID')
        self.uid=uid; self.token=token; self.cache=Path(project_cache)
        self.root=self.cache/uid; self.cancel=threading.Event()
        self.tmp=None; self.archive=None; self.expected=None

    def cleanup(self):
        if self.tmp is not None:
            self.tmp.cleanup(); self.tmp=None; self.archive=None

    def run(self, progress):
        try:
            _sf_check_cancel(self.cancel)
            if (self.root/'_complete').exists():
                paths=list(self.root.rglob('*.gltf'))
                if paths:
                    progress('Using cached model',1,1)
                    return paths[0]
            self.cache.mkdir(parents=True, exist_ok=True)
            if self.tmp is None:
                self.tmp=tempfile.TemporaryDirectory(prefix='sf_model_',dir=str(self.cache))
                self.archive=Path(self.tmp.name)/'asset.zip'
            progress('Getting secure download link',0,None)
            try:
                result=request(API+'models/'+self.uid+'/download',self.token,timeout=40)
            except Exception as exc:
                if _sf_retryable_error(exc):
                    raise TransferInterrupted('The Sketchfab API did not respond. Retry to continue.') from None
                raise
            _sf_check_cancel(self.cancel)
            item=result.get('gltf') or {}
            url=item.get('url')
            if not url:
                raise ValueError('No glTF download available for this model.')
            size=item.get('size')
            self.expected=int(size) if isinstance(size,(int,float)) and size>0 else None
            https_url(url)
            progress('Downloading archive',self.archive.stat().st_size if self.archive.exists() else 0,self.expected)
            if sys.platform=='darwin' and os.path.isfile(MAC_CURL):
                _sf_mac_stream(url,self.archive,self.expected,progress,self.cancel)
            else:
                _sf_urllib_stream(url,self.archive,self.expected,progress,self.cancel)
            _sf_check_cancel(self.cancel)
            if not zipfile.is_zipfile(self.archive):
                self.archive.unlink(missing_ok=True)
                raise TransferInterrupted('Downloaded file was incomplete or invalid. Retry from the beginning.')
            progress('Extracting archive',0,None)
            unpack=Path(self.tmp.name)/'unpack'
            if unpack.exists(): shutil.rmtree(unpack)
            unpack.mkdir()
            extract(self.archive,unpack)
            _sf_check_cancel(self.cancel)
            paths=list(unpack.rglob('*.gltf'))
            if not paths:
                raise ValueError('No .gltf file in archive.')
            rel=paths[0].relative_to(unpack)
            if self.root.exists():
                shutil.rmtree(self.root)
            shutil.move(str(unpack),str(self.root))
            (self.root/'_complete').touch()
            return self.root/rel
        finally:
            if self.cancel.is_set():
                self.cleanup()


def _sf_retryable_error(exc):
    value=str(exc).lower()
    return any(t in value for t in ('timed out','timeout','temporarily unavailable',
                                    'network','connection reset','connection aborted',
                                    'curl 28','http 429','http 500','http 502','http 503','http 504'))


# Khronos KHR_materials_pbrSpecularGlossiness -> metallic/roughness approximation.
# Based on the archived Khronos extension conversion example. The source values
# and glTF factors are LINEAR; only texture RGB channels are encoded as sRGB.
# Glossiness and alpha channels are linear and must not be gamma-decoded.
_SPEC_DIELECTRIC = 0.04


def _sf_brightness(rgb):
    return .2126 * rgb[0] + .7152 * rgb[1] + .0722 * rgb[2]


def _sf_convert_factor(diffuse, specular, glossiness):
    """Convert linear RGB factors; return (linear baseColor, metalness, roughness)."""
    diffuse = [min(1., max(0., float(x))) for x in diffuse[:3]]
    specular = [min(1., max(0., float(x))) for x in specular[:3]]
    strength = 1. - max(specular)
    spec_b = _sf_brightness(specular)
    diff_b = _sf_brightness(diffuse)
    if spec_b < _SPEC_DIELECTRIC:
        metal = 0.
    else:
        a = _SPEC_DIELECTRIC
        b = diff_b * strength / (1. - a) + spec_b - 2. * a
        c_ = a - spec_b
        metal = min(1., max(0., (-b + math.sqrt(max(0., b*b - 4.*a*c_))) / (2.*a)))
    from_diff = [x * strength / ((1.-_SPEC_DIELECTRIC)*max(1.-metal,1e-6)) for x in diffuse]
    from_spec = [(x-_SPEC_DIELECTRIC*(1.-metal)) / max(metal,1e-6) for x in specular]
    blend = metal*metal
    color = [min(1.,max(0.,(1.-blend)*a+blend*b)) for a,b in zip(from_diff,from_spec)]
    return color, metal, min(1., max(0., 1.-float(glossiness)))


def _sf_srgb_to_linear(rgb, np):
    return np.where(rgb<=.04045, rgb/12.92, ((rgb+.055)/1.055)**2.4)


def _sf_linear_to_srgb(rgb, np):
    rgb=np.clip(rgb,0.,1.)
    return np.where(rgb<=.0031308, 12.92*rgb, 1.055*rgb**(1./2.4)-.055)


def _sf_convert_array(diffuse, specular, glossiness, np):
    """Vectorized Khronos-style conversion for Nx3 linear colors and N gloss."""
    strength=1.-np.max(specular,axis=-1)
    spec_b=specular @ np.array([.2126,.7152,.0722], dtype=np.float32)
    diff_b=diffuse @ np.array([.2126,.7152,.0722], dtype=np.float32)
    a=_SPEC_DIELECTRIC
    b=diff_b*strength/(1.-a)+spec_b-2.*a
    cc=a-spec_b
    metal=np.clip((-b+np.sqrt(np.maximum(0.,b*b-4.*a*cc)))/(2.*a),0.,1.)
    metal=np.where(spec_b<a, 0., metal)
    from_diff=diffuse*strength[:,None]/((1.-a)*np.maximum(1.-metal[:,None],1e-6))
    from_spec=(specular-a*(1.-metal[:,None]))/np.maximum(metal[:,None],1e-6)
    blend=metal[:,None]**2
    base=np.clip(from_diff*(1.-blend)+from_spec*blend,0.,1.)
    return base,metal,np.clip(1.-glossiness,0.,1.)


class GLTF:
    def __init__(self,path):
        self.path=Path(path); self.root=self.path.parent
        self.d=json.loads(self.path.read_text(encoding='utf-8-sig'))
        self.buffers=[self.bytes(b['uri']) for b in self.d.get('buffers',[])]
        self.materials={}; self.files={}; self.warnings=set(); self.specgloss_count=0
        self.unit={'mm':1000,'cm':100,'m':1,'km':.001,'in':39.37007874,'ft':3.280839895,'yd':1.0936133,'mi':.000621371}.get(c.currentUnit(q=True,linear=True),100)
        # OpenMaya points are always centimeters, regardless of UI units.
        self.preflight()
    def bytes(self,uri):
        if uri.startswith('data:'): return base64.b64decode(uri.split(',',1)[1])
        return local(self.root,uri).read_bytes()
    def preflight(self):
        unsupported=set(self.d.get('extensionsRequired',[]))-{'KHR_materials_unlit','KHR_texture_transform','KHR_materials_emissive_strength','KHR_materials_pbrSpecularGlossiness'}
        if unsupported: raise ValueError('Unsupported required glTF extensions: '+', '.join(sorted(unsupported)))
        if self.d.get('skins') or self.d.get('animations'): self.warnings.add('Skins/animations: static base pose only; no rig or animation imported.')
        for m in self.d.get('meshes',[]):
            for p in m.get('primitives',[]):
                if p.get('mode',4)!=4 or 'KHR_draco_mesh_compression' in p.get('extensions',{}): raise ValueError('Only uncompressed triangle meshes are supported.')
                if p.get('targets'): self.warnings.add('Morph targets omitted.')
                if 'COLOR_0' in p.get('attributes',{}): self.warnings.add('Vertex colors are not imported.')
        for m in self.d.get('materials',[]):
            if set(m.get('extensions',{})) - {'KHR_materials_pbrSpecularGlossiness','KHR_materials_unlit','KHR_materials_emissive_strength'}: self.warnings.add('Some material extensions are approximated or omitted.')
    def accessor(self,i):
        a=self.d['accessors'][i]
        if 'sparse' in a or 'bufferView' not in a: raise ValueError('Sparse accessors are not supported.')
        v=self.d['bufferViews'][a['bufferView']]
        fmt={5120:'b',5121:'B',5122:'h',5123:'H',5125:'I',5126:'f'}[a['componentType']]
        n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4}[a['type']]
        s=struct.Struct('<'+fmt*n); stride=v.get('byteStride',s.size); off=v.get('byteOffset',0)+a.get('byteOffset',0)
        data=self.buffers[v['buffer']]; out=[s.unpack_from(data,off+j*stride) for j in range(a['count'])]
        if a.get('normalized') and fmt!='f':
            mx={'b':127,'B':255,'h':32767,'H':65535,'I':4294967295}[fmt]
            out=[tuple(max(-1,x/mx) for x in row) for row in out]
        return out
    def image(self,i):
        a=self.d['images'][i]; uri=a.get('uri','')
        if uri and not uri.startswith('data:'): return local(self.root,uri)
        if uri: data=self.bytes(uri)
        else:
            v=self.d['bufferViews'][a['bufferView']]; off=v.get('byteOffset',0); data=self.buffers[v['buffer']][off:off+v['byteLength']]
        mime=a.get('mimeType',uri.split(';')[0].replace('data:',''))
        ext={'image/jpeg':'.jpg','image/png':'.png','image/webp':'.webp'}.get(mime)
        if not ext: raise ValueError('Unsupported embedded image: '+mime)
        p=self.root/('_embedded_'+str(i)+ext); p.write_bytes(data); return p
    def texture(self,info,space,image_override=None):
        idx=info['index']; tex=self.d['textures'][idx]; tr=info.get('extensions',{}).get('KHR_texture_transform',{})
        uv=tr.get('texCoord',info.get('texCoord',0))
        if uv!=0: raise ValueError('Material uses UV set other than TEXCOORD_0; unsupported in v1.')
        if tr: self.warnings.add('KHR_texture_transform omitted; texture placement may differ.')
        key=(idx,space,str(image_override) if image_override else None)
        if key in self.files: return self.files[key]
        if 'source' not in tex: raise ValueError('Compressed or unsupported texture format.')
        f=c.shadingNode('file',asTexture=True,name='SF_tex#'); p=c.shadingNode('place2dTexture',asUtility=True,name='SF_place#')
        for a in ('coverage','translateFrame','rotateFrame','mirrorU','mirrorV','stagger','wrapU','wrapV','repeatUV','offset','rotateUV','noiseUV','vertexUvOne','vertexUvTwo','vertexUvThree','vertexCameraOne'):
            c.connectAttr(p+'.'+a,f+'.'+a,force=True)
        c.connectAttr(p+'.outUV',f+'.uvCoord',force=True); c.connectAttr(p+'.outUvFilterSize',f+'.uvFilterSize',force=True)
        sampler=self.d.get('samplers',[])
        if 'sampler' in tex:
            sm=sampler[tex['sampler']]
            for axis,prop in [('U','wrapS'),('V','wrapT')]:
                mode=sm.get(prop,10497)
                if mode==33071: c.setAttr(p+'.wrap'+axis,0)
                elif mode==33648: c.setAttr(p+'.mirror'+axis,1)
        c.setAttr(f+'.fileTextureName',str(image_override if image_override else self.image(tex['source'])).replace('\\','/'),type='string')
        if c.attributeQuery('ignoreColorSpaceFileRules',node=f,exists=True): c.setAttr(f+'.ignoreColorSpaceFileRules',1)
        spaces=c.colorManagementPrefs(q=True,inputSpaceNames=True) or []
        candidates=['sRGB','Utility - sRGB - Texture','sRGB - Texture'] if space=='sRGB' else ['Raw','Utility - Raw']
        chosen=next((x for x in candidates if x in spaces),None)
        if not chosen: raise ValueError('Cannot find '+space+' input color space in Maya.')
        c.setAttr(f+'.colorSpace',chosen,type='string'); self.files[key]=f; return f
    def scalar(self,src,dst,factor):
        if factor==1: c.connectAttr(src,dst,force=True); return
        n=c.createNode('multDoubleLinear',name='SF_factor#'); c.connectAttr(src,n+'.input1'); c.setAttr(n+'.input2',factor); c.connectAttr(n+'.output',dst,force=True)
    def color(self,src,dst,factor):
        if tuple(factor)==(1,1,1): c.connectAttr(src,dst,force=True); return
        n=c.shadingNode('multiplyDivide',asUtility=True,name='SF_colorFactor#'); c.connectAttr(src,n+'.input1'); c.setAttr(n+'.input2',*factor,type='double3'); c.connectAttr(n+'.output',dst,force=True)
    def _sf_qimage(self, info, width=None, height=None):
        """Read an RGBA image via Maya-bundled Qt, retaining straight alpha."""
        tx = self.d['textures'][info['index']]
        if 'source' not in tx:
            raise ValueError('Specular-Glossiness texture uses unsupported compressed format.')
        filename = self.image(tx['source'])
        reader = QtGui.QImageReader(str(filename))
        original_size = reader.size()
        if original_size.isValid() and max(original_size.width(),original_size.height())>2048:
            scale=min(2048/original_size.width(),2048/original_size.height())
            reader.setScaledSize(QtCore.QSize(max(1,round(original_size.width()*scale)),max(1,round(original_size.height()*scale))))
            self.warnings.add('Specular-Glossiness source textures larger than 2K decoded at reduced resolution.')
        im = reader.read()
        if im.isNull():
            raise ValueError('Cannot decode Specular-Glossiness texture: '+filename.name+' ('+reader.errorString()+')')
        rgba = QtGui.QImage.Format_RGBA8888 if hasattr(QtGui.QImage,'Format_RGBA8888') else QtGui.QImage.Format.Format_RGBA8888
        im = im.convertToFormat(rgba)
        if width is not None and (im.width()!=width or im.height()!=height):
            mode = QtCore.Qt.SmoothTransformation if hasattr(QtCore.Qt,'SmoothTransformation') else QtCore.Qt.TransformationMode.SmoothTransformation
            im = im.scaled(width,height,QtCore.Qt.IgnoreAspectRatio if hasattr(QtCore.Qt,"IgnoreAspectRatio") else QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,mode)
        return im

    def _sf_bake_specgloss(self, index, material, ext):
        """Bake per-texel Spec/Gloss into glTF metallic-roughness maps.

        Uses Maya's bundled NumPy and PySide; no pip installation or external
        conversion tools. We do not silently bake incompatible UV transforms.
        """
        try:
            import numpy as np
        except ImportError as e:
            raise RuntimeError('Maya-bundled NumPy is required for textured Specular-Glossiness conversion.') from e
        d_info=ext.get('diffuseTexture'); s_info=ext.get('specularGlossinessTexture')
        infos=[info for info in (d_info,s_info) if info is not None]
        for info in infos:
            uv=info.get('extensions',{}).get('KHR_texture_transform',{}).get('texCoord',info.get('texCoord',0))
            if uv!=0:
                raise ValueError('Specular-Glossiness conversion requires UV0 (TEXCOORD_0).')
            if info.get('extensions',{}).get('KHR_texture_transform'):
                raise ValueError('Specular-Glossiness textures with KHR_texture_transform need a separate UV bake; no silent approximation.')
        if len(infos)==2:
            # One baked map cannot reproduce separate sampling/UV transforms.
            def sampler(info):
                tx=self.d['textures'][info['index']]
                return self.d.get('samplers',[])[tx['sampler']] if 'sampler' in tx else {}
            if any(sampler(d_info).get(k,10497)!=sampler(s_info).get(k,10497) for k in ('wrapS','wrapT')):
                raise ValueError('Diffuse and Specular-Glossiness use different wrap modes; cannot bake into a single UV set.')
        sources = []
        for info in infos:
            tx = self.d['textures'][info['index']]
            if 'source' not in tx: raise ValueError('Compressed Specular-Glossiness texture not supported.')
            sources.append(self.image(tx['source']))
        signature = json.dumps(material,sort_keys=True,ensure_ascii=False)
        for source in sources:
            stat=source.stat()
            signature += str(source.resolve())+str(stat.st_size)+str(stat.st_mtime_ns)
        signature += str(self.path.resolve())
        digest = hashlib.sha256(signature.encode('utf-8')).hexdigest()[:24]
        folder = cache_dir() / '_converted_specgloss' / digest
        bc_path=folder/('material_%d_basecolor.png'%index)
        mr_path=folder/('material_%d_metalrough.png'%index)
        if bc_path.is_file() and mr_path.is_file() and bc_path.stat().st_size>0 and mr_path.stat().st_size>0:
            return bc_path, mr_path, d_info or s_info
        images={}
        for label,info in (('diffuse',d_info),('specgloss',s_info)):
            if info is not None: images[label]=self._sf_qimage(info)
        w=max(im.width() for im in images.values())
        h=max(im.height() for im in images.values())
        # Bound converted map size to preserve responsiveness on student laptops.
        if max(w,h)>2048:
            scale=min(2048/w,2048/h); w=max(1,round(w*scale)); h=max(1,round(h*scale))
            self.warnings.add('Specular-Glossiness converted textures resized to 2K for memory safety.')
        for im in images.values():
            if abs(im.width()/im.height()-w/h)>0.02:
                raise ValueError('Diffuse and Spec/Gloss texture aspect ratios differ; cannot align baked pixels.')
        def pixels(im):
            if im.width()!=w or im.height()!=h:
                mode=QtCore.Qt.SmoothTransformation if hasattr(QtCore.Qt,'SmoothTransformation') else QtCore.Qt.TransformationMode.SmoothTransformation
                im=im.scaled(w,h,QtCore.Qt.IgnoreAspectRatio if hasattr(QtCore.Qt,"IgnoreAspectRatio") else QtCore.Qt.AspectRatioMode.IgnoreAspectRatio,mode)
            # Qt image scanlines may have padding, but RGBA8888 is 4 bytes/pixel.
            buf=im.constBits()
            if hasattr(buf,'setsize'):buf.setsize(im.sizeInBytes() if hasattr(im,'sizeInBytes') else im.byteCount())
            return np.frombuffer(buf, dtype=np.uint8, count=w*h*4).reshape((h,w,4)).copy()
        diffuse=pixels(images['diffuse']) if 'diffuse' in images else None
        spec=pixels(images['specgloss']) if 'specgloss' in images else None
        diffuse_factor=np.asarray(ext.get('diffuseFactor',[1,1,1,1]),dtype=np.float32)
        spec_factor=np.asarray(ext.get('specularFactor',[1,1,1]),dtype=np.float32)
        gloss_factor=float(ext.get('glossinessFactor',1))
        base_out=np.empty((h,w,4),dtype=np.uint8)
        mr_out=np.zeros((h,w,4),dtype=np.uint8);mr_out[:,:,3]=255
        # Iterate in strips; avoid multi-hundred-megabyte intermediates.
        for y in range(0,h,128):
            y1=min(y+128,h); size=(y1-y)*w
            d=(diffuse[y:y1].reshape(size,4).astype(np.float32)/255. if diffuse is not None else np.ones((size,4),dtype=np.float32))
            sp=(spec[y:y1].reshape(size,4).astype(np.float32)/255. if spec is not None else np.ones((size,4),dtype=np.float32))
            diffuse_linear=_sf_srgb_to_linear(d[:,:3],np)*diffuse_factor[:3]
            spec_linear=_sf_srgb_to_linear(sp[:,:3],np)*spec_factor
            gloss=np.clip(sp[:,3]*gloss_factor,0.,1.)
            base,metal,rough=_sf_convert_array(diffuse_linear,spec_linear,gloss,np)
            out=base_out[y:y1].reshape(size,4); mrt=mr_out[y:y1].reshape(size,4)
            out[:,:3]=np.rint(_sf_linear_to_srgb(base,np)*255).astype(np.uint8)
            out[:,3]=np.rint(np.clip(d[:,3]*diffuse_factor[3],0.,1.)*255).astype(np.uint8)
            mrt[:,1]=np.rint(rough*255).astype(np.uint8)
            mrt[:,2]=np.rint(metal*255).astype(np.uint8)
            if float(np.min(np.max(spec_linear,axis=1)))<_SPEC_DIELECTRIC:
                self.warnings.add('Very low dielectric F0 approximated as 0.04 in metallic/roughness conversion.')
        folder.mkdir(parents=True,exist_ok=True)
        fmt=QtGui.QImage.Format_RGBA8888 if hasattr(QtGui.QImage,'Format_RGBA8888') else QtGui.QImage.Format.Format_RGBA8888
        def save(arr,path):
            blob=arr.tobytes(); im=QtGui.QImage(blob,w,h,w*4,fmt)
            temp=path.with_name(path.stem+'.tmp.png')
            try:
                if im.isNull() or not im.save(str(temp),'PNG'):raise RuntimeError('Could not write baked texture: '+str(path))
                os.replace(temp,path)
            finally:
                if temp.exists():temp.unlink()
        save(base_out,bc_path); save(mr_out,mr_path)
        if len(images)==2 and (images['diffuse'].width()!=images['specgloss'].width() or images['diffuse'].height()!=images['specgloss'].height()):
            self.warnings.add('Spec/Gloss texture sizes differed; resampled to common resolution.')
        return bc_path,mr_path,d_info or s_info

    def _sf_specgloss_material(self, index, material, node, ext):
        df=ext.get('diffuseFactor',[1,1,1,1]);sf=ext.get('specularFactor',[1,1,1]);gf=ext.get('glossinessFactor',1)
        self.specgloss_count+=1
        if 'diffuseTexture' in ext or 'specularGlossinessTexture' in ext:
            base_path,mr_path,uv_info=self._sf_bake_specgloss(index,material,ext)
            base=self.texture(uv_info,'sRGB',image_override=base_path)
            packed=self.texture(uv_info,'Raw',image_override=mr_path)
            c.connectAttr(base+'.outColor',node+'.baseColor',force=True)
            c.connectAttr(packed+'.outColorG',node+'.specularRoughness',force=True)
            c.connectAttr(packed+'.outColorB',node+'.baseMetalness',force=True)
            return [1.,1.,1.,1.],base
        color,metal,rough=_sf_convert_factor(df[:3],sf,gf)
        c.setAttr(node+'.baseColor',*color,type='double3')
        c.setAttr(node+'.baseMetalness',metal)
        c.setAttr(node+'.specularRoughness',rough)
        if max(sf)<_SPEC_DIELECTRIC:
            self.warnings.add('Specular F0 below 0.04 approximated in metallic/roughness conversion.')
        return df,None

    def material(self,i):
        if i in self.materials: return self.materials[i]
        m=self.d.get('materials',[])[i] if i is not None else {}; p=m.get('pbrMetallicRoughness',{})
        n=c.shadingNode('openPBRSurface',asShader=True,name='SF_'+safe(m.get('name','Material'))+'#')
        sg=c.sets(renderable=True,noSurfaceShader=True,empty=True,name=n+'SG'); c.connectAttr(n+'.outColor',sg+'.surfaceShader',force=True)
        specgloss=m.get('extensions',{}).get('KHR_materials_pbrSpecularGlossiness')
        if specgloss is not None:
            # glTF requires extension materials to take priority over MR fallback.
            bc,base=self._sf_specgloss_material(i if i is not None else 0,m,n,specgloss)
        else:
            bc=p.get('baseColorFactor',[1,1,1,1]); metal=p.get('metallicFactor',1); rough=p.get('roughnessFactor',1)
            c.setAttr(n+'.baseColor',*bc[:3],type='double3'); c.setAttr(n+'.baseMetalness',metal); c.setAttr(n+'.specularRoughness',rough)
            base=None
            if 'baseColorTexture' in p:
                base=self.texture(p['baseColorTexture'],'sRGB'); self.color(base+'.outColor',n+'.baseColor',bc[:3])
            if 'metallicRoughnessTexture' in p:
                f=self.texture(p['metallicRoughnessTexture'],'Raw'); self.scalar(f+'.outColorG',n+'.specularRoughness',rough); self.scalar(f+'.outColorB',n+'.baseMetalness',metal)
        if 'normalTexture' in m:
            f=self.texture(m['normalTexture'],'Raw')
            try:
                if not c.pluginInfo('mtoa',q=True,loaded=True): c.loadPlugin('mtoa',quiet=True)
                b=c.shadingNode('aiNormalMap',asUtility=True,name='SF_normal#'); c.connectAttr(f+'.outColor',b+'.input',force=True)
                if c.attributeQuery('strength',node=b,exists=True): c.setAttr(b+'.strength',m['normalTexture'].get('scale',1))
                c.connectAttr(b+'.outValue',n+'.normalCamera',force=True)
            except Exception: self.warnings.add('Arnold normal-map connection failed; check MtoA.')
        em=m.get('emissiveFactor',[0,0,0]); strength=m.get('extensions',{}).get('KHR_materials_emissive_strength',{}).get('emissiveStrength',1)
        if any(em):
            c.setAttr(n+'.emissionColor',*em,type='double3'); c.setAttr(n+'.emissionLuminance',strength)
            if 'emissiveTexture' in m: self.color(self.texture(m['emissiveTexture'],'sRGB')+'.outColor',n+'.emissionColor',em)
        alpha=m.get('alphaMode','OPAQUE')
        if alpha!='OPAQUE':
            c.setAttr(n+'.geometryOpacity',bc[3]); src=None
            if base:
                src=base+'.outAlpha'; factor=c.createNode('multDoubleLinear',name='SF_alphaFactor#'); c.connectAttr(src,factor+'.input1'); c.setAttr(factor+'.input2',bc[3]); src=factor+'.output'
            if alpha=='MASK':
                cutoff=m.get('alphaCutoff',.5)
                if src:
                    k=c.createNode('condition',name='SF_alphaMask#'); c.setAttr(k+'.operation',3); c.connectAttr(src,k+'.firstTerm'); c.setAttr(k+'.secondTerm',cutoff); c.setAttr(k+'.colorIfTrueR',1); c.setAttr(k+'.colorIfFalseR',0); src=k+'.outColorR'
                else: c.setAttr(n+'.geometryOpacity',float(bc[3]>=cutoff))
            if src: c.connectAttr(src,n+'.geometryOpacity',force=True)
        if 'occlusionTexture' in m: self.warnings.add('AO is not multiplied into base color; use lighting or composite as needed.')
        if m.get('extensions',{}).get('KHR_materials_unlit') is not None: self.warnings.add('Unlit materials are approximated as lit OpenPBR.')
        self.materials[i]=(sg,alpha,m.get('doubleSided',False)); return self.materials[i]
    def mesh(self,p,parent,name):
        a=p['attributes']; positions=self.accessor(a['POSITION']); idx=[r[0] for r in self.accessor(p['indices'])] if 'indices' in p else list(range(len(positions)))
        if not idx or len(idx)%3: raise ValueError('Invalid triangle indices')
        sel=om.MSelectionList(); sel.add(parent); par=sel.getDependNode(0)
        fn=om.MFnMesh(); obj=fn.create([om.MPoint(x*100,y*100,z*100) for x,y,z in positions],[3]*(len(idx)//3),idx,parent=par)
        shape=om.MFnDagNode(obj).fullPathName(); shape=c.rename(shape,name+'Shape#'); shape=c.ls(shape,long=True)[0]
        if 'TEXCOORD_0' in a:
            uv=self.accessor(a['TEXCOORD_0']); fn.setUVs([x for x,y in uv],[1-y for x,y in uv]); fn.assignUVs([3]*(len(idx)//3),idx)
        if 'NORMAL' in a:
            normals=self.accessor(a['NORMAL']); fn.setVertexNormals([om.MVector(*v) for v in normals],list(range(len(normals))),om.MSpace.kObject)
        sg,alpha,double=self.material(p.get('material')); c.sets(shape,e=True,forceElement=sg)
        if c.attributeQuery('doubleSided',node=shape,exists=True): c.setAttr(shape+'.doubleSided',double)
        if alpha!='OPAQUE' and c.attributeQuery('aiOpaque',node=shape,exists=True): c.setAttr(shape+'.aiOpaque',0)
    def node(self,i,parent):
        d=self.d['nodes'][i]; n=c.createNode('transform',name='SF_'+safe(d.get('name','Node'))+'#',parent=parent); n=c.ls(n,long=True)[0]
        if 'matrix' in d:
            mat=list(d['matrix']); mat[12:15]=[x*self.unit for x in mat[12:15]]; c.xform(n,objectSpace=True,matrix=mat)
        else:
            c.setAttr(n+'.translate',*[x*self.unit for x in d.get('translation',[0,0,0])],type='double3')
            q=om.MQuaternion(*d.get('rotation',[0,0,0,1])); e=q.asEulerRotation(); import math
            c.setAttr(n+'.rotate',*[math.degrees(x) for x in (e.x,e.y,e.z)],type='double3'); c.setAttr(n+'.scale',*d.get('scale',[1,1,1]),type='double3')
        if 'mesh' in d:
            for j,p in enumerate(self.d['meshes'][d['mesh']]['primitives']):
                child=c.createNode('transform',name='SF_primitive_%d#'%j,parent=n); self.mesh(p,c.ls(child,long=True)[0],'SF_mesh')
        for ch in d.get('children',[]): self.node(ch,n)
    def run(self,name,credit):
        old=set(c.ls()); root=None
        c.undoInfo(openChunk=True,chunkName='Sketchfab Import')
        try:
            root=c.group(empty=True,name='SF_'+safe(name)+'#'); root=c.ls(root,long=True)[0]
            if c.upAxis(q=True,axis=True)=='z': c.setAttr(root+'.rotateX',90)
            scenes=self.d.get('scenes',[])
            if not scenes: raise ValueError('No glTF scenes')
            for i in scenes[self.d.get('scene',0)].get('nodes',[]): self.node(i,root)
            if not c.listRelatives(root,allDescendents=True,type='mesh'): raise ValueError('No mesh imported')
            c.addAttr(root,longName='sketchfabAttribution',dataType='string'); c.setAttr(root+'.sketchfabAttribution',credit,type='string'); c.select(root)
        except Exception:
            if root and c.objExists(root): c.delete(root)
            for n in set(c.ls())-old:
                if c.objExists(n):
                    try: c.delete(n)
                    except Exception: pass
            raise
        finally: c.undoInfo(closeChunk=True)
        return root,sorted(self.warnings)

# Qt UI: thumbnail workers never call Maya or Qt GUI APIs.
import hashlib, queue, threading
from concurrent.futures import ThreadPoolExecutor
try:
    from PySide6 import QtCore, QtGui, QtWidgets
    from shiboken6 import wrapInstance
except ImportError:
    from PySide2 import QtCore, QtGui, QtWidgets
    from shiboken2 import wrapInstance
import maya.OpenMayaUI as omui

THUMB_CACHE = Path(tempfile.gettempdir()) / 'MayaSketchfabThumbs_v11'
THUMB_LIMIT = 8 * 1024 * 1024

def thumb_url(model, width):
    images = [a for a in ((model.get('thumbnails') or {}).get('images') or [])
              if isinstance(a, dict) and isinstance(a.get('url'), str)
              and a['url'].startswith('https://')]
    if not images: return None
    return min(images, key=lambda a: abs((a.get('width') or width)-width))['url']

def fetch_thumb(url):
    if not url or not url.startswith('https://'): raise ValueError('No thumbnail URL')
    THUMB_CACHE.mkdir(parents=True, exist_ok=True)
    path = THUMB_CACHE / (hashlib.sha256(url.encode('utf-8')).hexdigest()+'.img')
    if path.is_file() and 0 < path.stat().st_size <= THUMB_LIMIT: return str(path)
    tmp = None
    try:
        data=download_bytes(url, {'User-Agent':USER_AGENT},timeout=8,limit=THUMB_LIMIT)
        if not data or len(data)>THUMB_LIMIT: raise ValueError('Invalid thumbnail size')
        with tempfile.NamedTemporaryFile(dir=str(THUMB_CACHE),delete=False) as f:
            tmp=f.name; f.write(data)
        os.replace(tmp,str(path)); tmp=None
        return str(path)
    finally:
        if tmp:
            try: os.unlink(tmp)
            except OSError: pass

def workspace_root():
    """Current Maya project, without creating directories or importing assets."""
    return Path(c.workspace(query=True, rootDirectory=True)).resolve()


def confirm_project_copy(owner, enabled=True):
    """Match PolyHaven/Material Creator: confirm once per window and project."""
    if not enabled:
        return True
    root = str(workspace_root())
    if getattr(owner, '_confirmed_copy_root', None) == root:
        return True
    box = QtWidgets.QMessageBox(owner)
    box.setWindowTitle('Set Projectの確認')
    box.setIcon(QtWidgets.QMessageBox.Question)
    box.setText('Set Projectをしたフォルダにテクスチャをコピーします。Set Projectはしましたか？')
    box.setInformativeText('現在のプロジェクト：\n' + root + '\n\n「いいえ」で中止し、File → Set Projectを実行してください。')
    check = QtWidgets.QCheckBox('次のツール起動時まで表示しない', box)
    box.setCheckBox(check)
    box.setStandardButtons(QtWidgets.QMessageBox.Yes | QtWidgets.QMessageBox.No)
    box.button(QtWidgets.QMessageBox.Yes).setText('はい')
    box.button(QtWidgets.QMessageBox.No).setText('いいえ（中止）')
    box.setDefaultButton(QtWidgets.QMessageBox.No)
    box.setEscapeButton(QtWidgets.QMessageBox.No)
    result = box.exec() if hasattr(box, 'exec') else box.exec_()
    if result != QtWidgets.QMessageBox.Yes:
        return False
    if check.isChecked():
        owner._confirmed_copy_root = root
    return True


class Browser(QtWidgets.QDialog):
    def __init__(self,parent=None):
        super(Browser,self).__init__(parent)
        self.setObjectName('SketchfabAssetBrowserV13')
        self.setWindowTitle('Sketchfab Asset Browser v1.4.0 | Windows / macOS | OpenPBR')
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose,True)
        self.resize(850,790); self.setMinimumSize(520,600)
        self.rows=[]; self.next=None; self.page=0; self.view_epoch=0; self.detail_epoch=0
        self.closed=False; self.loading=False; self.mode='grid'; self.grid_futures=[]; self.detail_future=None
        self.events=queue.Queue(); self.grid_pool=ThreadPoolExecutor(max_workers=4,thread_name_prefix='SFThumb')
        self.detail_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='SFPreview')
        self.search_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='SFSearch')
        self.download_pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='SFDownload')
        self.transfer_id=0; self.transfer_state=None; self.import_job=None; self.import_model_data=None; self.import_credit=None; self.import_project_root=None
        self.grid_pending=0; self.grid_done=0; self.grid_failed=0
        self.placeholder=self.make_placeholder()
        layout=QtWidgets.QVBoxLayout(self)
        header=QtWidgets.QHBoxLayout(); header.addWidget(QtWidgets.QLabel('Models provided by Sketchfab | Static glTF / OpenPBR (MR + Spec/Gloss)'),1)
        help_btn=QtWidgets.QPushButton('Help'); help_btn.setToolTip('日本語マニュアルを開く'); help_btn.clicked.connect(lambda checked=False: self.guard(lambda: self.open_url('https://github.com/nmasaaki-web/nTools/blob/main/docs/tools/sketchfab.md'))); header.addWidget(help_btn); layout.addLayout(header)
        form=QtWidgets.QFormLayout(); self.token=QtWidgets.QLineEdit(); self.token.setEchoMode(QtWidgets.QLineEdit.Password)
        form.addRow('API token',self.token); layout.addLayout(form)
        self.button(layout,'Get your personal token (Sketchfab settings)',lambda: self.open_url('https://sketchfab.com/settings/password'))
        sr=QtWidgets.QHBoxLayout(); self.query=QtWidgets.QLineEdit('forest'); sr.addWidget(QtWidgets.QLabel('Search')); sr.addWidget(self.query,1)
        self.search_button=self.button(sr,'Search',self.search); self.next_button=self.button(sr,'Next page',self.more); self.next_button.setEnabled(False); layout.addLayout(sr)
        self.query.returnPressed.connect(lambda: self.guard(self.search))
        mr=QtWidgets.QHBoxLayout(); self.grid_button=QtWidgets.QRadioButton('Thumbnail View'); self.list_button=QtWidgets.QRadioButton('List View (lightweight)')
        self.grid_button.setChecked(True); mr.addWidget(self.grid_button); mr.addWidget(self.list_button); mr.addStretch(1)
        self.grid_button.toggled.connect(lambda checked: self.set_mode('grid') if checked else None)
        self.list_button.toggled.connect(lambda checked: self.set_mode('list') if checked else None)
        layout.addLayout(mr)
        self.results=QtWidgets.QListWidget(); self.results.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
        self.results.setWordWrap(True); self.results.setUniformItemSizes(True); self.results.setMinimumHeight(190)
        self.results.currentRowChanged.connect(self.selected)
        self.results.itemDoubleClicked.connect(lambda *_: self.guard(self.open_model))
        layout.addWidget(self.results,1)
        self.thumb_status=QtWidgets.QLabel(''); layout.addWidget(self.thumb_status)
        detail=QtWidgets.QHBoxLayout(); self.preview=QtWidgets.QLabel('Select an asset'); self.preview.setAlignment(QtCore.Qt.AlignCenter); self.preview.setFixedSize(260,160)
        self.preview.setStyleSheet('QLabel { background-color: #333333; color: #dddddd; }'); detail.addWidget(self.preview)
        self.info=QtWidgets.QPlainTextEdit(); self.info.setReadOnly(True); self.info.setFixedHeight(160); self.info.setPlainText('Select an asset to inspect its license and author.'); detail.addWidget(self.info,1); layout.addLayout(detail)
        self.open_button=self.button(layout,'Open selected model on Sketchfab',self.open_model)
        self.import_button=self.button(layout,'Download & Import OpenPBR',self.download); self.import_button.setMinimumHeight(38)
        download_row=QtWidgets.QHBoxLayout()
        self.download_bar=QtWidgets.QProgressBar(); self.download_bar.setRange(0,100); self.download_bar.setValue(0); self.download_bar.setVisible(False)
        download_row.addWidget(self.download_bar,1)
        self.stop_button=self.button(download_row,'Cancel download',self.cancel_download); self.stop_button.setVisible(False)
        layout.addLayout(download_row)
        self.download_info=QtWidgets.QLabel(''); self.download_info.setWordWrap(True); self.download_info.setVisible(False); layout.addWidget(self.download_info)
        self.button(layout,'Import local .gltf (static, no login)',self.import_local)
        layout.addWidget(QtWidgets.QLabel('Textures: original resolution | Cache: project/sourceimages/Sketchfab'))
        self.status=QtWidgets.QLabel('Ready'); self.status.setWordWrap(True); layout.addWidget(self.status)
        self.set_mode('grid',force=True); self.update_buttons()
        self.timer=QtCore.QTimer(self); self.timer.setInterval(60); self.timer.timeout.connect(self.poll); self.timer.start()
    def button(self,layout,label,fn):
        b=QtWidgets.QPushButton(label); b.clicked.connect(lambda checked=False: self.guard(fn)); layout.addWidget(b); return b
    def make_placeholder(self):
        p=QtGui.QPixmap(160,100); p.fill(QtGui.QColor('#393939')); painter=QtGui.QPainter(p)
        painter.setPen(QtGui.QColor('#bcbcbc')); painter.drawText(p.rect(),QtCore.Qt.AlignCenter,'No preview'); painter.end(); return QtGui.QIcon(p)
    def guard(self,fn):
        if self.closed: return
        try: fn()
        except Exception as e:
            self.status.setText('Error: '+str(e)[:150]); c.warning(str(e)); QtWidgets.QMessageBox.warning(self,'Sketchfab Browser',str(e))
    def enqueue(self,pool,key,fn):
        # Future callback writes plain Python data only; no GUI or Maya calls.
        events=self.events
        future=pool.submit(fn)
        def done(f):
            if f.cancelled(): return
            try: events.put((key,f.result(),None))
            except Exception as exc: events.put((key,None,('TransferInterrupted: ' if isinstance(exc,TransferInterrupted) else '')+str(exc)))
        future.add_done_callback(done); return future
    def cancel_grid(self):
        self.view_epoch+=1
        for f in self.grid_futures: f.cancel()
        self.grid_futures=[]; self.grid_pending=self.grid_done=self.grid_failed=0
    def cancel_detail(self):
        self.detail_epoch+=1
        if self.detail_future: self.detail_future.cancel()
        self.detail_future=None
    def set_mode(self,mode,force=False):
        if self.closed or (mode==self.mode and not force): return
        self.cancel_grid(); self.mode=mode
        w=self.results; w.setUpdatesEnabled(False)
        try:
            if mode=='grid':
                w.setViewMode(QtWidgets.QListView.IconMode); w.setFlow(QtWidgets.QListView.LeftToRight); w.setWrapping(True)
                w.setResizeMode(QtWidgets.QListView.Adjust); w.setMovement(QtWidgets.QListView.Static)
                w.setIconSize(QtCore.QSize(164,104)); w.setGridSize(QtCore.QSize(188,158)); w.setSpacing(3)
            else:
                w.setViewMode(QtWidgets.QListView.ListMode); w.setFlow(QtWidgets.QListView.TopToBottom); w.setWrapping(False)
                w.setResizeMode(QtWidgets.QListView.Adjust); w.setMovement(QtWidgets.QListView.Static)
                w.setGridSize(QtCore.QSize()); w.setIconSize(QtCore.QSize(0,0)); w.setSpacing(1)
            for i,m in enumerate(self.rows): self.style_item(i,m)
        finally: w.setUpdatesEnabled(True)
        if mode=='grid': self.start_grid()
        else: self.thumb_status.setText('Lightweight: only the selected model preview is loaded.')
    def style_item(self,i,m):
        item=self.results.item(i); name=m.get('name') or 'Untitled'; author=(m.get('user') or {}).get('username') or '?'
        if self.mode=='grid':
            item.setText(name+'\n'+author); item.setIcon(self.placeholder); item.setTextAlignment(QtCore.Qt.AlignHCenter)
        else:
            item.setText('%d. %s — %s'%(i+1,name,author)); item.setIcon(QtGui.QIcon()); item.setTextAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter)
        item.setToolTip(name+'\nAuthor: '+author)
    def start_grid(self):
        self.grid_pending=len(self.rows); self.grid_done=self.grid_failed=0; epoch=self.view_epoch; page=self.page
        for i,m in enumerate(self.rows):
            url=thumb_url(m,256)
            if not url:
                self.grid_done+=1; self.grid_failed+=1; continue
            self.grid_futures.append(self.enqueue(self.grid_pool,('grid',page,epoch,i),lambda u=url:fetch_thumb(u)))
        self.grid_status()
    def grid_status(self):
        if not self.grid_pending: self.thumb_status.setText(''); return
        self.thumb_status.setText('Thumbnails: %d / %d%s'%(self.grid_done,self.grid_pending,(' | %d unavailable'%self.grid_failed) if self.grid_failed else ''))
    def search(self):
        if self.loading: return
        q=self.query.text().strip(); self.load(API+'search?'+urllib.parse.urlencode({'type':'models','q':q,'downloadable':'true','count':24}))
    def more(self):
        if self.next and not self.loading: self.load(self.next)
    def load(self,url):
        if not url.startswith(API): raise ValueError('Unexpected search URL')
        self.loading=True; self.update_buttons(); self.status.setText('Searching Sketchfab…')
        self.enqueue(self.search_pool,('search',),lambda:request(url,timeout=20))
    def apply_search(self,result):
        self.cancel_grid(); self.cancel_detail(); self.page+=1
        self.rows=result.get('results') or []; self.next=result.get('next'); self.results.blockSignals(True)
        try:
            self.results.clear()
            for i,m in enumerate(self.rows): self.results.addItem(QtWidgets.QListWidgetItem()); self.style_item(i,m)
        finally: self.results.blockSignals(False)
        self.info.setPlainText('Select an asset.'); self.preview.setPixmap(QtGui.QPixmap()); self.preview.setText('Select an asset'); self.update_buttons()
        self.status.setText('%d results'%len(self.rows))
        if self.mode=='grid': self.start_grid()
        else: self.thumb_status.setText('Lightweight: only the selected model preview is loaded.')
    def update_buttons(self):
        self.search_button.setEnabled(not self.loading); self.next_button.setEnabled(bool(self.next) and not self.loading)
        selected=0<=self.results.currentRow()<len(self.rows) and not self.loading
        self.open_button.setEnabled(selected); self.import_button.setEnabled(selected and self.transfer_state is None)
    def model(self):
        i=self.results.currentRow()
        if not 0<=i<len(self.rows): raise ValueError('Select an asset first.')
        return self.rows[i]
    def selected(self,i):
        if self.closed: return
        self.cancel_detail(); self.update_buttons()
        self.preview.setPixmap(QtGui.QPixmap()); self.preview.setText('Select an asset')
        if not 0<=i<len(self.rows): self.info.setPlainText('Select an asset.'); return
        m=self.rows[i]; self.info.setPlainText(self.credit(m)); self.preview.setText('Loading preview…')
        url=thumb_url(m,640)
        if not url: self.preview.setText('No preview available'); return
        self.detail_future=self.enqueue(self.detail_pool,('detail',self.page,self.detail_epoch,i),lambda:fetch_thumb(url))
    def pixmap(self,path):
        # QImageReader detects content rather than relying on the cache extension.
        reader=QtGui.QImageReader(path); reader.setDecideFormatFromContent(True); reader.setAutoTransform(True)
        size=reader.size()
        if size.isValid() and (size.width()>2048 or size.height()>2048):
            reader.setScaledSize(size.scaled(QtCore.QSize(2048,2048),QtCore.Qt.KeepAspectRatio))
        im=reader.read()
        if im.isNull():
            try: Path(path).unlink()
            except OSError: pass
            return QtGui.QPixmap()
        return QtGui.QPixmap.fromImage(im)
    def poll(self):
        if self.closed: return
        for _ in range(16):
            try: key,value,error=self.events.get_nowait()
            except queue.Empty: break
            kind=key[0]
            if kind=='search':
                self.loading=False; self.update_buttons()
                if error: self.status.setText('Search failed: '+error[:160]); continue
                try: self.apply_search(value)
                except Exception as e: self.status.setText('Search failed: '+str(e)[:160])
            elif kind=='grid':
                _,page,epoch,i=key
                if page!=self.page or epoch!=self.view_epoch or self.mode!='grid': continue
                self.grid_done+=1; pix=self.pixmap(value) if not error else QtGui.QPixmap()
                if pix.isNull(): self.grid_failed+=1
                elif self.results.item(i):
                    self.results.item(i).setIcon(QtGui.QIcon(pix.scaled(164,104,QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation)))
                self.grid_status()
            elif kind=='import_detail':
                if key[1]!=self.transfer_id or self.transfer_state!='detail': continue
                if error:
                    if _sf_retryable_error(error): self._offer_retry('detail','Model details could not be retrieved.')
                    else:
                        self._clear_transfer(); self.status.setText('Error: '+error[:140]); QtWidgets.QMessageBox.warning(self,'Sketchfab',error[:280])
                    continue
                try: self._detail_ready(value)
                except Exception as exc:
                    self._clear_transfer(); self.status.setText('Error: '+str(exc)[:140]); QtWidgets.QMessageBox.warning(self,'Sketchfab',str(exc)[:280])
            elif kind=='import_progress':
                if key[1]!=self.transfer_id or self.transfer_state!='asset': continue
                phase,done,total=value; self._set_transfer_ui(phase,done,total)
            elif kind=='import_asset':
                if key[1]!=self.transfer_id or self.transfer_state!='asset': continue
                if self.import_job and self.import_job.cancel.is_set():
                    self._clear_transfer(); self.status.setText('Download cancelled.'); continue
                if error:
                    if 'TransferInterrupted' in error or _sf_retryable_error(error):
                        self._offer_retry('asset',error.replace('TransferInterrupted:',''))
                    else:
                        self._clear_transfer(); self.status.setText('Error: '+error[:140]); QtWidgets.QMessageBox.warning(self,'Sketchfab',error[:280])
                    continue
                name=self.import_model_data.get('name','Asset'); credit=self.import_credit
                if self.import_project_root != workspace_root():
                    QtWidgets.QMessageBox.warning(self,'Sketchfab',
                        'ダウンロード中にSet Projectが変更されました。\n'
                        '誤ったプロジェクトへ読み込まないためインポートを中止します。\n'
                        '元のプロジェクトに戻し、再度取り込んでください。')
                    self._clear_transfer(); self.status.setText('Import cancelled: Set Project changed.')
                    continue
                try:
                    self.transfer_state='import'; self.stop_button.setVisible(False)
                    self._set_transfer_ui('Importing into Maya')
                    (cache_dir()/self.import_model_data['uid']/'ATTRIBUTION.txt').write_text(credit,encoding='utf-8')
                    self.finish(value,name,credit)
                except Exception as exc:
                    self.status.setText('Import failed: '+str(exc)[:140]); QtWidgets.QMessageBox.warning(self,'Sketchfab',str(exc)[:280])
                finally: self._clear_transfer()
            elif kind=='detail':
                _,page,epoch,i=key
                if page!=self.page or epoch!=self.detail_epoch or i!=self.results.currentRow(): continue
                pix=self.pixmap(value) if not error else QtGui.QPixmap()
                if pix.isNull(): self.preview.setText('Preview unavailable'); continue
                self.preview.setPixmap(pix.scaled(self.preview.size(),QtCore.Qt.KeepAspectRatio,QtCore.Qt.SmoothTransformation))
    def credit(self,m):
        l=m.get('license') or {}; u=m.get('user') or {}; url=m.get('viewerUrl') or m.get('url') or 'https://sketchfab.com/3d-models/'+m['uid']; return '%s\nAuthor: %s\nSource: %s\nLicense: %s %s'%(m.get('name','Untitled'),u.get('username','Unknown'),url,l.get('label','Check model page'),l.get('url',''))
    def open_url(self,url):
        https_url(url)
        if not QtGui.QDesktopServices.openUrl(QtCore.QUrl(url)):
            raise RuntimeError('Could not open the system web browser.')
    def open_model(self):
        m=self.model(); self.open_url(m.get('viewerUrl') or 'https://sketchfab.com/3d-models/'+m['uid'])
    def _set_transfer_ui(self, stage, done=0, total=None):
        self.download_bar.setVisible(True)
        self.download_info.setVisible(True)
        if total and total>0:
            pct=min(100,max(0,int(done*100/total)))
            self.download_bar.setRange(0,100); self.download_bar.setValue(pct)
            info='%s: %d%% (%.1f / %.1f MB)' % (stage,pct,done/1048576.,total/1048576.)
        else:
            self.download_bar.setRange(0,0)
            info=('%s: %.1f MB received (total size unknown)' % (stage,done/1048576.)) if done else stage+'…'
        self.download_info.setText(info)
        self.status.setText(info)

    def _clear_transfer(self):
        if self.import_job:
            self.import_job.cleanup()
        self.import_job=None
        self.transfer_state=None
        self.import_model_data=None
        self.import_credit=None
        self.import_project_root=None
        self.download_bar.setVisible(False)
        self.download_info.setVisible(False)
        self.stop_button.setVisible(False)
        self.update_buttons()

    def cancel_download(self):
        if self.transfer_state is None: return
        if self.import_job:
            self.import_job.cancel.set()
        if self.transfer_state == 'detail':
            self.transfer_id+=1  # Ignore any in-flight metadata response.
            self._clear_transfer()
            self.status.setText('Download cancelled.')
        else:
            self.stop_button.setEnabled(False)
            self.status.setText('Cancelling download…')

    def _start_detail(self):
        self.transfer_state='detail'; self.stop_button.setVisible(True); self.stop_button.setEnabled(True)
        self._set_transfer_ui('Getting model details')
        uid=self.import_model_data['uid']; key=self.transfer_id
        self.enqueue(self.download_pool,('import_detail',key),lambda:request(API+'models/'+uid,timeout=40))
        self.update_buttons()

    def _start_asset(self):
        self.transfer_state='asset'; self.stop_button.setVisible(True); self.stop_button.setEnabled(True)
        self._set_transfer_ui('Preparing secure download')
        job=self.import_job; key=self.transfer_id; events=self.events
        def work():
            import time
            last=[0.]
            def report(stage,done,total):
                now=time.monotonic()
                if now-last[0] >= .22 or stage!='Downloading archive':
                    events.put((('import_progress',key), (stage,done,total),None)); last[0]=now
            return job.run(report)
        self.enqueue(self.download_pool,('import_asset',key),work)
        self.update_buttons()

    def _offer_retry(self,phase,detail):
        if self.closed: return
        question=('通信が一時停止したか、時間がかかっています。\n'
                  '取得済みのデータは可能なら保持します。\n\n'
                  '続けますか？（再接続・再試行）\n\n'+detail[:190])
        box=QtWidgets.QMessageBox(self)
        box.setWindowTitle('Sketchfab ダウンロード')
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setText(question)
        resume=box.addButton('続ける（再試行）',QtWidgets.QMessageBox.AcceptRole)
        box.addButton('キャンセル',QtWidgets.QMessageBox.RejectRole)
        box.setDefaultButton(resume)
        box.exec() if hasattr(box,'exec') else box.exec_()
        if box.clickedButton() is resume:
            if phase=='detail': self._start_detail()
            else: self._start_asset()
        else:
            if self.import_job: self.import_job.cancel.set()
            self._clear_transfer(); self.status.setText('Download cancelled.')

    def download(self):
        if self.transfer_state is not None: return
        m=self.model()
        if not re.fullmatch(r'[a-fA-F0-9]{32}',m.get('uid','')):
            raise ValueError('Invalid Sketchfab model UID.')
        self.import_model_data=dict(m)
        self.transfer_id+=1
        self._start_detail()

    def _detail_ready(self,detail):
        m=self.import_model_data
        if not m: return
        credit=self.credit(detail)
        if c.confirmDialog(title='License / Attribution',message=credit+'\n\nImport this asset under its license?',
                  button=['Import','Cancel'],defaultButton='Import',cancelButton='Cancel',dismissString='Cancel')!='Import':
            self._clear_transfer(); self.status.setText('Import cancelled.'); return
        if not confirm_project_copy(self):
            self._clear_transfer(); self.status.setText('Import cancelled: Set Project first (File → Set Project).'); return
        token=self.token.text().strip()
        if not token:
            self._clear_transfer(); raise ValueError('Enter your own Sketchfab API token first.')
        self.import_credit=credit
        self.import_project_root=workspace_root()
        self.import_job=SketchfabDownloadJob(m['uid'],token,cache_dir())
        self._start_asset()

    def import_local(self):
        paths=c.fileDialog2(fileMode=1,fileFilter='glTF (*.gltf)',caption='Import local glTF') or []
        if not paths: return
        if not confirm_project_copy(self):
            self.status.setText('Import cancelled: Set Project first (File → Set Project).')
            return
        # Local glTF source files stay where the student chose them.
        # Converted Spec/Gloss textures may be written to this Maya project.
        self.finish(Path(paths[0]),Path(paths[0]).stem,'Local asset: verify original license and author.')
    def finish(self,path,name,credit):
        gltf=GLTF(path); root,warnings=gltf.run(name,credit)
        label='Imported: '+root.split('|')[-1]
        if gltf.specgloss_count: label+=' | Converted %d Spec/Gloss materials'%gltf.specgloss_count
        self.status.setText(label)
        for w in warnings: c.warning(w)
        if warnings: c.confirmDialog(title='Imported with limitations',message='\n'.join(warnings),button=['OK'])
    def closeEvent(self,event):
        self.closed=True; self.timer.stop(); self.cancel_grid(); self.cancel_detail()
        if self.import_job: self.import_job.cancel.set()
        for pool in (self.grid_pool,self.detail_pool,self.search_pool,self.download_pool): pool.shutdown(wait=False,cancel_futures=True)
        super(Browser,self).closeEvent(event)

def show():
    global _browser
    if c.window(WIN,exists=True): c.deleteUI(WIN)
    ptr=omui.MQtUtil.mainWindow(); parent=wrapInstance(int(ptr),QtWidgets.QWidget) if ptr else None
    if parent:
        for version in ('SketchfabAssetBrowserV11','SketchfabAssetBrowserV12','SketchfabAssetBrowserV13'):
            for old in parent.findChildren(QtWidgets.QDialog,version):
                old.close()
    _browser=Browser(parent); _browser.show(); _browser.raise_(); _browser.activateWindow(); return _browser

if __name__=='__main__': show()
