"""Concrete Rain's look lab (Docs/Tasks/Design/Concrete_Rain.md): street.glsl marched into kept images, live.glsl's water over
them, offscreen in OpenGL compute. It is for judging the picture only; the mode draws the same texts through the core.

  cd <a scratch folder>; python <repo>/tools/labs/concrete_rain/lab.py 1920 1080 96 out.png 2.3,0.15,0.6 3.1,1.0,1.7
Width, height, samples, picture, then one "time,rain,stir" a frame (stacked). The kept images are cached beside the picture."""
import sys, time, ctypes, hashlib, os
import numpy as np
from PIL import Image
from PySide6.QtGui import QGuiApplication, QOffscreenSurface, QOpenGLContext, QSurfaceFormat
from OpenGL import GL
W, H, N = (int(v) for v in sys.argv[1:4]); out = sys.argv[4]; shots = [tuple(float(v) for v in a.split(',')) for a in sys.argv[5:]]
app = QGuiApplication([]); f = QSurfaceFormat(); f.setVersion(4, 6); f.setProfile(QSurfaceFormat.CoreProfile)
s = QOffscreenSurface(); s.setFormat(f); s.create(); c = QOpenGLContext(); c.setFormat(f); assert c.create(); assert c.makeCurrent(s)
HERE = os.path.dirname(os.path.abspath(__file__))
street, live = (open(os.path.join(HERE, name), encoding='utf-8').read() for name in ('street.glsl', 'live.glsl'))
HEAD = 'layout(local_size_x=8,local_size_y=8) in;\nlayout(rgba32f,binding=0) uniform image2D uOut;\nuniform ivec2 uAt; uniform ivec2 uSize; uniform int uSample;\n'
def build(text, defs=''):
    sh = GL.glCreateShader(GL.GL_COMPUTE_SHADER); GL.glShaderSource(sh, '#version 460 core\n' + defs + HEAD + text); GL.glCompileShader(sh)
    if not GL.glGetShaderiv(sh, GL.GL_COMPILE_STATUS): print(GL.glGetShaderInfoLog(sh).decode()[:2500]); sys.exit(1)
    p = GL.glCreateProgram(); GL.glAttachShader(p, sh); GL.glLinkProgram(p)
    if not GL.glGetProgramiv(p, GL.GL_LINK_STATUS): print(GL.glGetProgramInfoLog(p).decode()[:2500]); sys.exit(1)
    return p
def tex(w, h, data=None, mips=1):
    t = GL.glGenTextures(1); GL.glBindTexture(GL.GL_TEXTURE_2D, t); GL.glTexStorage2D(GL.GL_TEXTURE_2D, mips, GL.GL_RGBA32F, w, h)
    if data is None: GL.glClearTexImage(t, 0, GL.GL_RGBA, GL.GL_FLOAT, (ctypes.c_float * 4)())
    else: GL.glTexSubImage2D(GL.GL_TEXTURE_2D, 0, 0, 0, w, h, GL.GL_RGBA, GL.GL_FLOAT, data)
    for k, v in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR_MIPMAP_LINEAR), (GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE)): GL.glTexParameteri(GL.GL_TEXTURE_2D, k, v)
    if mips > 1: GL.glGenerateMipmap(GL.GL_TEXTURE_2D)
    return t
def read(t): GL.glMemoryBarrier(GL.GL_ALL_BARRIER_BITS); GL.glBindTexture(GL.GL_TEXTURE_2D, t); w = GL.glGetTexLevelParameteriv(GL.GL_TEXTURE_2D, 0, GL.GL_TEXTURE_WIDTH); h = GL.glGetTexLevelParameteriv(GL.GL_TEXTURE_2D, 0, GL.GL_TEXTURE_HEIGHT); return np.frombuffer(GL.glGetTexImage(GL.GL_TEXTURE_2D, 0, GL.GL_RGBA, GL.GL_FLOAT), np.float32).reshape(h, w, 4).copy()
TIMES = []
def run(p, w, h, n):
    TIMES.clear()
    GL.glUseProgram(p); GL.glUniform2i(GL.glGetUniformLocation(p, 'uSize'), w, h)
    for k in range(n):
        GL.glUniform1i(GL.glGetUniformLocation(p, 'uSample'), k)
        for y in range(0, h, 256):
            for x in range(0, w, 256): GL.glUniform2i(GL.glGetUniformLocation(p, 'uAt'), x, y); GL.glDispatchCompute(32, 32, 1)
        GL.glMemoryBarrier(GL.GL_ALL_BARRIER_BITS); GL.glFinish(); TIMES.append(time.perf_counter())
key = hashlib.md5((street + f'{W} {H} {N} b' + os.environ.get('DEFS', '')).encode()).hexdigest()[:10]; cache = f'kept_{key}.npz'
if os.path.exists(cache): kept = dict(np.load(cache))
else:
    vp = build(street, '#define VOLUME\n'); GL.glUseProgram(vp); vols = []
    def volume(at, size, n):
        v = GL.glGenTextures(1); GL.glBindTexture(GL.GL_TEXTURE_3D, v); GL.glTexStorage3D(GL.GL_TEXTURE_3D, 1, GL.GL_R32F, *n)
        for k, q in ((GL.GL_TEXTURE_MIN_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_MAG_FILTER, GL.GL_LINEAR), (GL.GL_TEXTURE_WRAP_S, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_T, GL.GL_CLAMP_TO_EDGE), (GL.GL_TEXTURE_WRAP_R, GL.GL_CLAMP_TO_EDGE)): GL.glTexParameteri(GL.GL_TEXTURE_3D, k, q)
        GL.glBindImageTexture(5, v, 0, True, 0, GL.GL_WRITE_ONLY, GL.GL_R32F); GL.glUniform3f(GL.glGetUniformLocation(vp, 'uAtV'), *at); GL.glUniform3f(GL.glGetUniformLocation(vp, 'uSizeV'), *size)
        for z in range(n[2]): GL.glUniform2i(GL.glGetUniformLocation(vp, 'uAt'), z, 0); GL.glDispatchCompute((n[0] + 7) // 8, (n[1] + 7) // 8, 1)
        GL.glMemoryBarrier(GL.GL_ALL_BARRIER_BITS); GL.glFinish(); return v
    began = time.time(); near = volume((-5., -.5, -6.), (14., 6., 16.), (280, 120, 320)); far = volume((-30., -1., -8.), (72., 18., 66.), (360, 90, 330)); print(f'volumes {time.time()-began:.2f} s')
    for u, v in ((6, near), (7, far)): GL.glActiveTexture(GL.GL_TEXTURE0 + u); GL.glBindTexture(GL.GL_TEXTURE_3D, v)
    GL.glActiveTexture(GL.GL_TEXTURE0)
    began = time.time(); t = [tex(W, H) for _ in range(4)]
    for i, x in enumerate(t): GL.glBindImageTexture(i, x, 0, False, 0, GL.GL_READ_WRITE, GL.GL_RGBA32F)
    run(build(street, '#define SPLIT\n' + os.environ.get('DEFS', '').replace(';', '\n') + '\n'), W, H, N); print('ms', [round((b - a) * 1000, 1) for a, b in zip(TIMES, TIMES[1:])][:5], f'last {np.median(np.diff(TIMES)[-6:])*1000:.1f} ms, whole {time.time()-began:.1f} s'); kept = {n: read(x) for n, x in zip(('street', 'skin', 'ra', 'rb'), t)}
    for n in ('street', 'ra', 'rb'): kept[n] /= N
    m = tex(W // 2, H // 2); GL.glBindImageTexture(0, m, 0, False, 0, GL.GL_READ_WRITE, GL.GL_RGBA32F); run(build(street, '#define MIRROR\n'), W // 2, H // 2, N); kept['mirror'] = read(m) / N
    np.savez(cache, **kept); print(f'marched in {time.time()-began:.1f} s')
bound = [tex(W, H, kept[n]) for n in ('street', 'skin', 'ra', 'rb')] + [tex(W // 2, H // 2, kept['mirror'], 9)]
i = street.index('#ifndef VOLUME\nvoid main() {'); p = build(street[:i] + live); o = tex(W, H); GL.glBindImageTexture(0, o, 0, False, 0, GL.GL_READ_WRITE, GL.GL_RGBA32F)
for i, x in enumerate(bound): GL.glActiveTexture(GL.GL_TEXTURE0 + i); GL.glBindTexture(GL.GL_TEXTURE_2D, x)
GL.glActiveTexture(GL.GL_TEXTURE0 + 9)
opts = {}
def blur(im, r):
    k = max(int(r), 1); h, w = im.shape[:2]
    def one(c):
        c = Image.fromarray(c.astype(np.float32)).resize((max(w // k, 1), max(h // k, 1)), Image.BOX)
        from PIL import ImageFilter
        b = np.asarray(c); kern = np.array([1, 4, 6, 4, 1]) / 16
        for ax in (0, 1): b = np.apply_along_axis(lambda v: np.convolve(np.pad(v, 2, 'edge'), kern, 'valid'), ax, b)
        return np.asarray(Image.fromarray(b.astype(np.float32)).resize((w, h), Image.BICUBIC))
    return np.stack([one(im[..., i]) for i in range(3)], -1)
def tone(a, exposure=1.):
    a = np.nan_to_num(np.maximum(a, 0)) * exposure
    a = a + .05 * blur(np.minimum(a, 30), W / 400) + .035 * blur(np.minimum(a, 30), W / 80)
    x = a * .6; curve = lambda v: np.clip((v * (2.51 * v + .03)) / (v * (2.43 * v + .59) + .14), 0, 1)
    top = x.max(-1, keepdims=True); kept = x / np.maximum(top, 1e-6) * curve(top); a = .35 * curve(x) + .65 * (kept + (1 - kept) * np.clip((top - 2.2) / 14, 0, 1) ** .7)      # by light, so amber stays amber
    return (np.where(a < .0031308, a * 12.92, 1.055 * a ** (1 / 2.4) - .055) * 255 + .5).astype(np.uint8)
def ms(q):
    v = (ctypes.c_uint64 * 1)(); GL.glGetQueryObjectui64v(q, GL.GL_QUERY_RESULT, v); return v[0] / 1e6
pics = []
for shot in shots:
    GL.glUseProgram(p)
    for n, v in zip(('uTime', 'uRain', 'uStir'), shot): GL.glUniform1f(GL.glGetUniformLocation(p, n), v)
    ids = (ctypes.c_uint * 1)(); GL.glGenQueries(1, ids); q = ids[0]; GL.glBeginQuery(GL.GL_TIME_ELAPSED, q); run(p, W, H, 1); GL.glEndQuery(GL.GL_TIME_ELAPSED)
    print(shot, f'{ms(q):.2f} ms'); pics.append(tone(read(o)[..., :3]))
Image.fromarray(np.concatenate(pics)).save(out)
