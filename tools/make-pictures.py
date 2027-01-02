#!/usr/bin/env python3
"""Draws every companion and mount of Data.lua from the game's own 3D models: WillScarlet_PetCollector/Pictures/*.blp and Pictures.lua (which creature has which one).
The drawing itself is the same as in Beastmaster's tools/make-pictures.py.

    MASTER_CLIENT_DIR="/path/to/World of Warcraft" MASTER_DATA_DIR=/path/to/server/data python3 tools/make-pictures.py
    ... make-pictures.py --sheet out.png [name ...]      only an overview picture (all looks without names); changes nothing

Needs numpy and pillow. MASTER_CLIENT_DIR is the folder with Wow.exe (3.3.5a); it and the database (MASTER_MYSQL_*, see make-data.py) are only read.
Run it again after Data.lua changed.
"""
import collections, math, os, re, struct, subprocess, sys, zlib
from multiprocessing import Pool
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")     # one worker per picture is enough
import numpy as np
from PIL import Image, ImageDraw
import io

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
ADDON = os.path.join(ROOT, "WillScarlet_PetCollector")
DATA = os.environ.get("MASTER_DATA_DIR", os.path.join(ROOT, "data"))
CLIENT = os.path.join(os.environ.get("MASTER_CLIENT_DIR", "."), "Data")
SIZE, SUPER, ASPECT = 256, 3, 200 / 150      # texture size, supersampling, shape of the picture in the window (the square texture is stretched to it)
TURN, TILT = 0.75, 0.16                      # three quarter view, seen from slightly above (radians)

# ------------------------------------------------------------------------------------------------ the client's archives
T, _seed = [0] * 0x500, 0x100001
for _i in range(256):
    for _j in range(5):
        _seed = (_seed * 125 + 3) % 0x2AAAAB; _a = (_seed & 0xFFFF) << 16; _seed = (_seed * 125 + 3) % 0x2AAAAB
        T[_i + _j * 256] = _a | (_seed & 0xFFFF)

def mpq_hash(s, kind):
    a, b = 0x7FED7FED, 0xEEEEEEEE
    for c in s.upper().encode():
        a = T[(kind << 8) + c] ^ ((a + b) & 0xFFFFFFFF); b = (c + a + b + (b << 5) + 3) & 0xFFFFFFFF
    return a

def mpq_table(d, key):
    k, s, out = mpq_hash(key, 3), 0xEEEEEEEE, []
    for v in struct.unpack("<%dI" % (len(d) // 4), d):
        s = (s + T[0x400 + (k & 0xFF)]) & 0xFFFFFFFF; v ^= (k + s) & 0xFFFFFFFF
        k = (((~k << 21) + 0x11111111) | (k >> 11)) & 0xFFFFFFFF; s = (v + s + (s << 5) + 3) & 0xFFFFFFFF; out.append(v)
    return out

class Archive:
    def __init__(self, path):
        self.path, self.base = path, 0
        with open(path, "rb") as f:
            while True:
                f.seek(self.base); h = f.read(44)
                if h[:4] == b"MPQ\x1a": break
                self.base += 512
                if self.base > 1 << 20: raise ValueError("not an archive: " + path)
            version, shift, hash_at, block_at, hashes, blocks = struct.unpack("<HHIIII", h[12:32])
            high = hash_high = block_high = 0
            if version >= 1: high, hash_high, block_high = struct.unpack("<QHH", h[32:44])
            self.sector = 512 << shift
            f.seek(self.base + hash_at + (hash_high << 32)); t = mpq_table(f.read(hashes * 16), "(hash table)")
            self.names = {(t[i], t[i + 1]): t[i + 3] for i in range(0, len(t), 4) if t[i + 3] < 0xFFFFFFFE}
            f.seek(self.base + block_at + (block_high << 32)); t = mpq_table(f.read(blocks * 16), "(block table)")
            self.blocks = [t[i:i + 4] for i in range(0, len(t), 4)]
            self.high = [0] * blocks
            if high: f.seek(self.base + high); self.high = struct.unpack("<%dH" % blocks, f.read(blocks * 2))
    def read(self, name):
        i = self.names.get((mpq_hash(name, 1), mpq_hash(name, 2)))
        if i is None or i >= len(self.blocks) or not self.blocks[i][3] & 0x80000000: return None
        at, packed, size, flags = self.blocks[i]
        with open(self.path, "rb") as f: f.seek(self.base + at + (self.high[i] << 32)); d = f.read(packed)
        if flags & 0x10000: raise ValueError("encrypted: " + name)
        def unpack(s, want):
            if len(s) >= want: return s
            if s[0] == 2: return zlib.decompress(s[1:])
            raise ValueError("compression %d: %s" % (s[0], name))
        if not flags & 0x200: return d[:size]
        if flags & 0x01000000: return unpack(d, size)
        n = (size + self.sector - 1) // self.sector; t = struct.unpack_from("<%dI" % (n + 1), d)
        return b"".join(unpack(d[t[k]:t[k + 1]], min(self.sector, size - k * self.sector)) for k in range(n))

ARCHIVES = []
def open_archives():
    found = {f.lower(): f for f in os.listdir(CLIENT) if f.lower().endswith(".mpq")}
    order = ["patch-%s.mpq" % c for c in "zyxwvutsrqponmlkjihgfedcba987654"] + ["patch-3.mpq", "patch-2.mpq", "patch.mpq", "lichking.mpq", "expansion.mpq",
             "common-2.mpq", "common.mpq"]
    ARCHIVES[:] = [Archive(os.path.join(CLIENT, found[f])) for f in order if f in found]

def game_file(name):
    name = name.replace("/", "\\")          # some new models write their textures with /
    for a in ARCHIVES:
        d = a.read(name)
        if d is not None: return d

def dbc(name):
    """a table of the client: a patch with new models (Project Reforged) brings its own, which name them; else the server's copy of the original"""
    if not ARCHIVES: open_archives()
    d = game_file("DBFilesClient\\%s.dbc" % name) or open(os.path.join(DATA, "dbc", name + ".dbc"), "rb").read()
    n, f, r, _ = struct.unpack("<4I", d[4:20]); s = d[20 + n * r:]
    return [struct.unpack_from("<%di" % f, d, 20 + i * r) for i in range(n)], lambda o: s[o:s.index(b"\0", o)].decode("latin1")

# ------------------------------------------------------------------------------------------------ models
def quat(q):
    x, y, z, w = q / max(np.linalg.norm(q), 1e-9)
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])

class Model:
    def __init__(self, stem):
        d = self.d = game_file(stem + ".m2"); assert d[:4] == b"MD20"
        self.skin = game_file(stem + "00.skin")
        u = lambda o: struct.unpack_from("<II", d, o)
        n, o = u(0x1C); seq = [struct.unpack_from("<HHIfI", d, o + 64 * i) + struct.unpack_from("<hH", d, o + 64 * i + 60) for i in range(n)]
        stand = next((i for i, s in enumerate(seq) if s[0] == 0 and s[1] == 0), 0)
        for _ in range(8):
            if seq and seq[stand][4] & 0x40 and seq[stand][6] != stand: stand = seq[stand][6]
        self.stand = stand
        n, o = u(0x3C); v = np.frombuffer(d, np.dtype([("p", "<f4", 3), ("w", "u1", 4), ("b", "u1", 4), ("n", "<f4", 3), ("uv", "<f4", 2), ("uv2", "<f4", 2)]), n, o)
        n, o = u(0x2C); mats = []
        for i in range(n):
            b = o + 88 * i; parent = struct.unpack_from("<h", d, b + 8)[0]; pivot = np.array(struct.unpack_from("<3f", d, b + 76))
            t, r, s = self.key(b + 16, "<3f"), self.key(b + 36, "<4h"), self.key(b + 56, "<3f"); m = np.eye(4)
            if r is not None: m[:3, :3] = quat(np.array([(x + 32768 if x < 0 else x - 32767) / 32767 for x in r]))
            if s is not None: m[:3, :3] = m[:3, :3] * np.array(s)
            m[:3, 3] = pivot + (np.array(t) if t is not None else 0) - m[:3, :3] @ pivot
            mats.append(mats[parent] @ m if 0 <= parent < i else m)
        mats = np.array(mats) if mats else np.eye(4)[None]; w = v["w"] / np.maximum(v["w"].sum(1, keepdims=True), 1)
        m = (mats[np.minimum(v["b"].astype(int), len(mats) - 1)] * w[..., None, None]).sum(1)
        self.pos = (m[:, :3, :3] @ v["p"][..., None])[..., 0] + m[:, :3, 3]; self.nor = (m[:, :3, :3] @ v["n"][..., None])[..., 0]; self.uv = v["uv"]
    def key(self, at, fmt):
        """first key of the standing animation of a track, or None"""
        n, o = struct.unpack_from("<II", self.d, at + 12)
        if not n: return None
        k, p = struct.unpack_from("<II", self.d, o + 8 * (self.stand if self.stand < n else 0))
        return struct.unpack_from(fmt, self.d, p) if k and p + struct.calcsize(fmt) <= len(self.d) else None
    def textures(self, folder, skins):
        n, o = struct.unpack_from("<II", self.d, 0x50); out = []
        for i in range(n):
            t, flags, size, at = struct.unpack_from("<4I", self.d, o + 16 * i)
            name = self.d[at:at + size].split(b"\0")[0].decode("latin1") if t == 0 else (folder + "\\" + skins[t - 11] + ".blp" if 11 <= t <= 13 and skins[t - 11] else "")
            out.append(name)
        return out
    def parts(self, geosets):
        """(triangles, texture number, blend mode, two sided, unlit, opacity) in drawing order"""
        d, s = self.d, self.skin; u = lambda o: struct.unpack_from("<II", d, o)
        ni, oi, nt, ot, _, _, nm, om, nu, ou = struct.unpack_from("<10I", s, 4)
        look = np.frombuffer(s, "<u2", ni, oi); tri = np.frombuffer(s, "<u2", nt, ot); out = []
        for i in range(nu):
            fl, pri, shader, mesh, _, color, rf, layer, count, tex, _, trans, _ = struct.unpack_from("<BbHHHhHHHHHHH", s, ou + 24 * i)
            ident, level, _, _, start, size = struct.unpack_from("<6H", s, om + 48 * mesh)
            if ident and geosets and (geosets >> (4 * (ident // 100 - 1))) & 15 != ident % 100: continue
            if ident and not geosets and ident % 100 > 1: continue
            flags, blend = struct.unpack_from("<HH", d, u(0x70)[1] + 4 * rf); alpha = 1.0
            if trans < u(0x90)[0]:
                k = struct.unpack_from("<h", d, u(0x90)[1] + 2 * trans)[0]
                if 0 <= k < u(0x58)[0]:
                    x = self.key(u(0x58)[1] + 20 * k, "<h"); alpha *= x[0] / 32767 if x else 1
            if 0 <= color < u(0x48)[0]:
                x = self.key(u(0x48)[1] + 40 * color + 20, "<h"); alpha *= x[0] / 32767 if x else 1
            t = struct.unpack_from("<h", d, u(0x80)[1] + 2 * tex)[0] if tex < u(0x80)[0] else -1
            if t < 0: t = 0                                      # names no texture: the first one (the new crystal spider)
            start += level << 16
            if alpha > 0.02: out.append((look[tri[start:start + size]].reshape(-1, 3), t, blend, bool(flags & 4), bool(flags & 1), alpha, (blend > 1, pri, layer)))
        return sorted(out, key=lambda p: p[6])

def texture(name):
    d = game_file(name) if name else None
    if d is None: return None
    return np.asarray(Image.open(io.BytesIO(d)).convert("RGBA"), np.float32) / 255

def draw(job):
    """one look -> picture (SIZE x SIZE, stretched)"""
    stem, skins, geosets = job
    m = Model(stem); names = m.textures(stem.rsplit("\\", 1)[0], skins); tex = [texture(n) for n in names]
    parts = [p for p in m.parts(geosets) if 0 <= p[1] < len(tex) and tex[p[1]] is not None]
    if not parts: return None
    c, s = math.cos(TURN), math.sin(TURN); turn = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])
    c, s = math.cos(TILT), math.sin(TILT); view = np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]) @ turn      # x towards us, y to the right of the beast, z up
    p, n = m.pos @ view.T, m.nor @ view.T; n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
    solid = [q for q in parts if q[2] < 3 or len(q[0]) > 1000]      # what the picture is fitted to: without glows, unless they are a part of the body (tails of the new mana wyrms)
    if sum(len(q[0]) for q in solid) < 0.4 * sum(len(q[0]) for q in parts): solid = parts
    used = np.unique(np.concatenate([q[0].ravel() for q in solid])); lo, hi = p[used].min(0), p[used].max(0); mid = (lo + hi) / 2
    far = max(hi - lo) * 3.2; k = far / (far - (p[:, 0] - mid[0])); sx, sy = (p[:, 1] - mid[1]) * k, (p[:, 2] - mid[2]) * k      # mild perspective
    x0, x1, y0, y1 = sx[used].min(), sx[used].max(), sy[used].min(), sy[used].max()
    W = SIZE * SUPER; unit = 0.9 * min(ASPECT / (x1 - x0), 1 / (y1 - y0))
    X = ((sx - (x0 + x1) / 2) * unit / ASPECT + 0.5) * W; Y = (0.5 - (sy - (y0 + y1) / 2) * unit) * W
    yy, xx = np.mgrid[0:W, 0:W] / W - 0.5
    glow = np.clip(1 - np.hypot(xx, yy + 0.05) * 1.5, 0, 1)[..., None]
    img = np.array([0.045, 0.04, 0.035], np.float32) + glow * np.array([0.17, 0.145, 0.11], np.float32); depth = np.full((W, W), -1e9, np.float32)
    light = np.array([0.62, 0.35, 0.70]); light /= np.linalg.norm(light); fill = np.array([0.6, -0.8, 0.1])
    shade = 0.60 + 0.68 * np.clip(n @ light, 0, 1) + 0.16 * np.clip(n @ fill, 0, 1)
    for tris, t, blend, two, unlit, alpha, _ in parts:
        im = tex[t]; h, w = im.shape[:2]
        for a, b, e in tris:
            ax, ay, bx, by, ex, ey = X[a], Y[a], X[b], Y[b], X[e], Y[e]; area = (bx - ax) * (ey - ay) - (by - ay) * (ex - ax)
            if abs(area) < 1e-6 or area > 0 and not two: continue        # seen from behind
            l, r = max(int(min(ax, bx, ex)), 0), min(int(max(ax, bx, ex)) + 2, W); q, z = max(int(min(ay, by, ey)), 0), min(int(max(ay, by, ey)) + 2, W)
            if l >= r or q >= z: continue
            gx = np.arange(l, r) + 0.5; gy = (np.arange(q, z) + 0.5)[:, None]
            u = ((gx - ax) * (ey - ay) - (gy - ay) * (ex - ax)) / area; v = ((bx - ax) * (gy - ay) - (by - ay) * (gx - ax)) / area
            hit = (u >= 0) & (v >= 0) & (u + v <= 1)
            if not hit.any(): continue
            u, v = u[hit], v[hit]; o = 1 - u - v; dz = p[a, 0] * o + p[b, 0] * u + p[e, 0] * v
            ys, xs = np.nonzero(hit); ys += q; xs += l; see = dz > depth[ys, xs] - (1e-4 * far if blend > 1 else 0)
            if not see.any(): continue
            u, v, o, dz, ys, xs = u[see], v[see], o[see], dz[see], ys[see], xs[see]
            f = (m.uv[a] * o[:, None] + m.uv[b] * u[:, None] + m.uv[e] * v[:, None]) * (w, h) - 0.5
            i0 = np.floor(f).astype(int); fr = (f - i0).astype(np.float32); iu, iv = i0[:, 0], i0[:, 1]; fu, fv = fr[:, :1], fr[:, 1:]
            col = (im[iv % h, iu % w] * (1 - fu) + im[iv % h, (iu + 1) % w] * fu) * (1 - fv) + (im[(iv + 1) % h, iu % w] * (1 - fu) + im[(iv + 1) % h, (iu + 1) % w] * fu) * fv
            rgb, al = col[:, :3], col[:, 3:] * alpha
            if not unlit: rgb = rgb * (shade[a] * o + shade[b] * u + shade[e] * v)[:, None]
            if blend <= 1:
                if blend == 1:
                    keep = al[:, 0] > 0.5; ys, xs, rgb, dz = ys[keep], xs[keep], rgb[keep], dz[keep]
                img[ys, xs] = rgb; depth[ys, xs] = dz
            elif blend == 2: img[ys, xs] = img[ys, xs] * (1 - al) + rgb * al
            elif blend in (3, 4): img[ys, xs] += rgb * (al if blend == 4 else alpha)
            elif blend == 5: img[ys, xs] *= rgb
            else: img[ys, xs] *= 2 * rgb
    img = np.clip(img, 0, 1).reshape(SIZE, SUPER, SIZE, SUPER, 3).mean((1, 3))
    return np.rint(np.clip(img, 0, 1) ** 0.85 * 255).astype(np.uint8)

# ------------------------------------------------------------------------------------------------ BLP with DXT1 colours
def blp(img):
    h, w = img.shape[:2]; px = img.reshape(h // 4, 4, w // 4, 4, 3).transpose(0, 2, 1, 3, 4).reshape(-1, 16, 3).astype(np.float64)
    mean = px.mean(1, keepdims=True); q = px - mean; axis = np.array([[0.3, 0.6, 0.1]]).repeat(len(px), 0)
    cov = np.einsum("nij,nik->njk", q, q)
    for _ in range(8): axis = np.einsum("njk,nk->nj", cov, axis) + 1e-9; axis /= np.linalg.norm(axis, axis=1, keepdims=True)
    t = np.einsum("nij,nj->ni", q, axis); a = mean[:, 0] + axis * t.max(1, keepdims=True); b = mean[:, 0] + axis * t.min(1, keepdims=True)
    to = lambda c: (np.rint(np.clip(c[:, 0], 0, 255) * 31 / 255).astype(int) << 11) | (np.rint(np.clip(c[:, 1], 0, 255) * 63 / 255).astype(int) << 5) | np.rint(np.clip(c[:, 2], 0, 255) * 31 / 255).astype(int)
    back = lambda c: np.stack([(c >> 11) * 255 / 31, ((c >> 5) & 63) * 255 / 63, (c & 31) * 255 / 31], -1)
    for turn in range(2):
        c0, c1 = to(a), to(b); c0, c1 = np.maximum(c0, c1), np.minimum(c0, c1); A, B = back(c0), back(c1)
        pal = np.stack([A, B, (2 * A + B) / 3, (A + 2 * B) / 3], 1); ix = ((px[:, :, None] - pal[:, None]) ** 2).sum(-1).argmin(-1); ix[c0 == c1] = 0
        if turn == 0:                    # with the chosen shades fixed, the best two end colours (least squares)
            f = np.array([0, 1, 1 / 3, 2 / 3])[ix][..., None]; aa, ab, bb = ((1 - f) ** 2).sum(1), (f * (1 - f)).sum(1), (f * f).sum(1); det = aa * bb - ab * ab
            x, y = ((1 - f) * px).sum(1), (f * px).sum(1); ok = (det > 1e-6)[:, 0]; det = np.where(det > 1e-6, det, 1)
            a, b = np.where(ok[:, None], (x * bb - y * ab) / det, A), np.where(ok[:, None], (y * aa - x * ab) / det, B)
    bits = (ix.astype(np.uint64) << (2 * np.arange(16, dtype=np.uint64))).sum(1).astype("<u4")
    body = np.zeros(len(px), np.dtype([("a", "<u2"), ("b", "<u2"), ("i", "<u4")])); body["a"], body["b"], body["i"] = c0, c1, bits; body = body.tobytes()
    head = b"BLP2" + struct.pack("<IBBBBII", 1, 2, 0, 0, 0, w, h) + struct.pack("<16I", 1172, *[0] * 15) + struct.pack("<16I", len(body), *[0] * 15) + bytes(1024)
    return head + body

# ------------------------------------------------------------------------------------------------ which beast looks like what
def looks():
    s = open(os.path.join(ADDON, "Data.lua"), encoding="utf8").read(); s = s[s.index("ns.Entries = {"):]
    names = {int(e): n for n, e in re.findall(r'^\[\d+\]=\{n="((?:[^"\\]|\\.)*)",c=(\d+)', s, re.M)}
    env = os.environ.get
    r = subprocess.run(["mysql", "-u" + env("MASTER_MYSQL_USER", "acore"), "-p" + env("MASTER_MYSQL_PASSWORD", "acore"), "-h" + env("MASTER_MYSQL_HOST", "127.0.0.1"),
                        env("MASTER_MYSQL_DB", "acore_world"), "-N", "-B", "-e", "SELECT CreatureID, CreatureDisplayID FROM creature_template_model WHERE CreatureID IN (%s) ORDER BY "
                        "CreatureID, Idx DESC" % ",".join(map(str, names))], capture_output=True, text=True)
    if r.returncode: sys.exit("mysql failed: " + r.stderr)
    rows, st = dbc("CreatureModelData"); model = {x[0]: st(x[2]).rsplit(".", 1)[0] for x in rows}
    rows, st = dbc("CreatureDisplayInfo"); disp = {x[0]: (model.get(x[1]), (st(x[6]), st(x[7]), st(x[8])), x[13] & 0xFFFFFFFF) for x in rows}
    out = {}
    for line in r.stdout.split("\n"):
        if line:
            e, look = map(int, line.split())
            if disp.get(look, (None,))[0]: out[e] = disp[look]
    return names, out

def safe(job):
    try: return draw(job)
    except Exception as x: print("could not draw", job, repr(x), file=sys.stderr)

def main():
    names, look = looks(); groups = collections.OrderedDict()
    for e in sorted(look):
        stem, skins, geosets = look[e]; groups.setdefault((stem.lower(), tuple(x.lower() for x in skins), geosets), []).append(e)
    print(len(names), "companions and mounts,", len(groups), "looks; no look:", [names[e] for e in names if e not in look])
    jobs = list(groups)
    if "--sheet" in sys.argv:
        rest = sys.argv[sys.argv.index("--sheet") + 1:]; want = rest[1:]
        if want: jobs = [next(j for j in jobs if any(names[e] == w for e in groups[j])) for w in want]
    with Pool(max(1, (os.cpu_count() or 2) - 4), open_archives) as pool: pics = pool.map(safe, jobs, 4)
    if "--sheet" in sys.argv:
        cols = 6 if len(jobs) < 40 else 16; w, h = (200, 150) if len(jobs) < 40 else (120, 90); sheet = Image.new("RGB", (cols * w, -(-len(jobs) // cols) * (h + 12)))
        for i, (j, p) in enumerate(zip(jobs, pics)):
            at = (i % cols * w, i // cols * (h + 12))
            if p is not None: sheet.paste(Image.fromarray(p).resize((w - 2, h), Image.LANCZOS), at)
            ImageDraw.Draw(sheet).text((at[0] + 2, at[1] + h - 1), names[groups[j][0]][:w // 6], fill=(255, 220, 120))
        sheet.save(rest[0]); return
    folder = os.path.join(ADDON, "Pictures"); os.makedirs(folder, exist_ok=True)
    for f in os.listdir(folder):
        if re.fullmatch(r"\d{3}\.blp", f): os.remove(os.path.join(folder, f))
    lines, total = [], 0
    for i, (j, p) in enumerate(zip(jobs, pics), 1):
        if p is None: continue
        d = blp(p); total += len(d); open(os.path.join(folder, "%03d.blp" % i), "wb").write(d)
        lines += [(e, i) for e in groups[j]]
    with open(os.path.join(ADDON, "Pictures.lua"), "w", encoding="utf8", newline="\n") as f:
        f.write("-- GENERATED by tools/make-pictures.py. Do not edit by hand.\nlocal _, ns = ...\n-- ns.Pictures[creature] = number of the file in Pictures\\\nns.Pictures = {\n")
        lines.sort()
        for i in range(0, len(lines), 14): f.write("".join("[%d]=%d," % x for x in lines[i:i + 14]) + "\n")
        f.write("}\n")
    print("pictures:", sum(p is not None for p in pics), "companions with one:", len(lines), "MB: %.1f" % (total / 1e6))

if __name__ == "__main__":
    main()
