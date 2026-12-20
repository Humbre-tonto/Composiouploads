"""The Daily Brainy v3 prototype: "Guess the country" Short with a points-for-speed reveal.
Each video takes its colors from the country's flag and its picture from the real map outline,
so no two videos share one template look.
Usage: python3 render_v3.py <geojson> <spec.json> <out.mp4>
"""
import json, math, subprocess, sys, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter

W, H, FPS = 1080, 1920, 30
VOICE_DIR = "/home/user/voice"
BOLD = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
F = lambda s, b=True: ImageFont.truetype(BOLD if b else REG, s)

# timeline (seconds)
T_IN, T_H1, T_H2, T_END_Q, T_REVEAL, T_OUTRO, T_TOTAL = 0.7, 2.8, 4.9, 7.0, 7.3, 11.6, 13.8


def ease(x):
    x = max(0.0, min(1.0, x))
    return 1 - (1 - x) ** 3


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


def load_country(path, name):
    gj = json.load(open(path))
    for f in gj["features"]:
        p = f["properties"]
        if name in (p.get("ADMIN"), p.get("NAME"), p.get("NAME_LONG")):
            g = f["geometry"]
            polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
            return polys, gj
    raise SystemExit(f"country not found: {name}")


def project(polys, box, keep_largest=True, only_largest=False, min_area=0.15):
    rings = [poly[0] for poly in polys]
    if keep_largest and len(rings) > 1:  # drop far-away islands so the shape stays readable
        areas = [abs(sum(x0 * y1 - x1 * y0 for (x0, y0), (x1, y1) in zip(r, r[1:]))) for r in rings]
        big = max(areas)
        rings = [r for r, a in zip(rings, areas) if a > big * (0.999 if only_largest else min_area)]
    lat0 = np.mean([pt[1] for r in rings for pt in r])
    k = math.cos(math.radians(lat0))
    pts = [[(x * k, -y) for x, y in r] for r in rings]
    xs = [p[0] for r in pts for p in r]; ys = [p[1] for r in pts for p in r]
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    bx, by, bw, bh = box
    s = min(bw / (x1 - x0), bh / (y1 - y0))
    ox = bx + (bw - (x1 - x0) * s) / 2; oy = by + (bh - (y1 - y0) * s) / 2
    return [[(ox + (x - x0) * s, oy + (y - y0) * s) for x, y in r] for r in pts]


def silhouette(rings, fill, size=(W, 1000)):
    img = Image.new("RGBA", size, (0, 0, 0, 0))
    glow = Image.new("RGBA", size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow); d = ImageDraw.Draw(img)
    for r in rings:
        gd.polygon(r, fill=(255, 255, 255, 140))
    glow = glow.filter(ImageFilter.GaussianBlur(18))
    for r in rings:
        d.polygon(r, fill=fill + (255,), outline=(255, 255, 255, 255))
        d.line(r + [r[0]], fill=(255, 255, 255, 255), width=6, joint="curve")
    out = Image.alpha_composite(glow, img)
    return out


def world_inset(gj, name, col, size=(520, 270)):
    img = Image.new("RGBA", size, (0, 0, 0, 0)); d = ImageDraw.Draw(img)
    d.rounded_rectangle([0, 0, size[0] - 1, size[1] - 1], 24, fill=(0, 0, 0, 120))
    sx, sy = size[0] / 360, size[1] / 180
    for f in gj["features"]:
        g = f["geometry"]; p = f["properties"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        hit = name in (p.get("ADMIN"), p.get("NAME"))
        for poly in polys:
            r = [((x + 180) * sx, (90 - y) * sy) for x, y in poly[0]]
            if len(r) > 2:
                d.polygon(r, fill=(col + (255,)) if hit else (255, 255, 255, 70))
    return img


def background(c1, c2):
    y = np.linspace(0, 1, H)[:, None]
    a, b = np.array(c1, float), np.array(c2, float)
    grad = (a * (1 - y) + b * y)[:, None, :].repeat(W, 1)
    yy, xx = np.mgrid[0:H, 0:W]
    vign = 1 - 0.45 * (((xx - W / 2) / W) ** 2 + ((yy - H / 2) / H) ** 2) * 2.2
    img = np.clip(grad[:, :, 0, :] if grad.ndim == 4 else grad, 0, 255)
    img = (img * vign[..., None]).clip(0, 255).astype(np.uint8)
    im = Image.fromarray(img, "RGB")
    d = ImageDraw.Draw(im, "RGBA")
    for gx in range(0, W, 90):  # faint map graticule
        d.line([(gx, 0), (gx, H)], fill=(255, 255, 255, 9), width=2)
    for gy in range(0, H, 90):
        d.line([(0, gy), (W, gy)], fill=(255, 255, 255, 9), width=2)
    return im


def text_c(d, y, s, font, fill, w=W):
    tw = d.textlength(s, font=font)
    d.text(((w - tw) / 2, y), s, font=font, fill=fill)


def wrap(d, s, font, maxw):
    words, lines, cur = s.split(), [], ""
    for w_ in words:
        t = (cur + " " + w_).strip()
        if d.textlength(t, font=font) <= maxw: cur = t
        else: lines.append(cur); cur = w_
    return lines + ([cur] if cur else [])


def voice_clips(spec, sr=44100):
    import soundfile as sf
    sys.path.insert(0, VOICE_DIR)
    lines = {"intro": spec["hook"], "h1": "Hint one. " + spec["hints"][0] + ".", "h2": "Hint two. " + spec["hints"][1] + ".",
             "reveal": spec["country_display"] + " " + spec["fact"], "outro": "How many points did you get? Comment your score."}
    clips = {}
    for k, txt in lines.items():
        tmp = f"/tmp/_v3_{k}.wav"
        subprocess.run([sys.executable, "-m", "piper", "--model", VOICE_DIR + "/en-us-lessac-medium.onnx", "--output_file", tmp],
                       input=txt, capture_output=True, text=True, timeout=60, check=True)
        a, vsr = sf.read(tmp)
        a = a.astype(np.float32)
        a = np.interp(np.linspace(0, 1, int(len(a) * sr / vsr)), np.linspace(0, 1, len(a)), a)
        a = a / (np.max(np.abs(a)) + 1e-9) * 0.9
        clips[k] = a
    return clips


def render(spec, gj_path, out):
    global T_OUTRO, T_TOTAL
    clips = voice_clips(spec)
    dur = {k: len(v) / 44100 for k, v in clips.items()}
    starts = {"intro": 0.3, "h1": T_H1 + 0.1, "h2": T_H2 + 0.1, "reveal": T_REVEAL + 0.3}
    T_OUTRO = max(11.6, starts["reveal"] + dur["reveal"] + 0.5)
    starts["outro"] = T_OUTRO + 0.3
    T_TOTAL = starts["outro"] + dur["outro"] + 1.2
    polys, gj = load_country(gj_path, spec["country"])
    pal = [hexrgb(c) for c in spec["palette"]]  # [dark1, dark2, accent]
    bg = background(pal[0], pal[1])
    rings = project(polys, (170, 60, 740, 640), only_largest=spec.get("mainland_only", False), min_area=spec.get("min_area", 0.15))
    sil = silhouette(rings, pal[2])
    inset = world_inset(gj, spec["country"], pal[2])
    opts, ans = spec["options"], spec["answer"]
    green, red = (46, 204, 113), (231, 76, 60)

    make_audio(out + ".wav", clips=clips, starts=starts)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
                           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-i", out + ".wav",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                           "-c:a", "aac", "-b:a", "160k", "-shortest", out], stdin=subprocess.PIPE)
    n = int(T_TOTAL * FPS)
    for i in range(n):
        t = i / FPS
        fr = bg.copy(); d = ImageDraw.Draw(fr, "RGBA")
        # header
        kw = d.textlength(spec["kicker"], font=F(36)) + 64
        d.rounded_rectangle([(W - kw) / 2, 110, (W + kw) / 2, 176], 33, fill=pal[2] + (255,))
        lum = 0.299 * pal[2][0] + 0.587 * pal[2][1] + 0.114 * pal[2][2]
        text_c(d, 121, spec["kicker"], F(36), (20, 20, 28) if lum > 150 else (255, 255, 255))
        hook = spec["hook"] if t < T_REVEAL else spec["country_display"]
        for k, ln in enumerate(wrap(d, hook, F(64), 940)):
            text_c(d, 205 + k * 78, ln, F(64), (255, 255, 255))
        # silhouette with entrance + slow push-in
        sc = 0.6 + 0.4 * ease(t / T_IN) + 0.04 * min(t, T_REVEAL) / T_REVEAL
        s = sil.resize((int(W * sc), int(1000 * sc)), Image.LANCZOS)
        pos = (int((W - s.width) / 2), int(420 + (1000 - s.height) / 2 - 60)); fr.paste(s, pos, s)
        # points HUD + timer ring
        pts = 3 if t < T_H1 else 2 if t < T_H2 else 1
        if t < T_REVEAL:
            d.rounded_rectangle([60, 1268, 300, 1340], 36, fill=(0, 0, 0, 150))
            text_c(d, 1280, f"{pts} POINT{'S' if pts > 1 else ''}", F(40), (255, 215, 90), w=360)
            frac = max(0.0, 1 - t / T_END_Q)
            d.ellipse([840, 1250, 1010, 1420], outline=(255, 255, 255, 60), width=14)
            if frac > 0:
                d.arc([840, 1250, 1010, 1420], -90, -90 + 360 * frac, fill=(255, 215, 90), width=14)
            text_c(d, 1302, str(math.ceil(T_END_Q - t)) if t < T_END_Q else "0", F(64), (255, 255, 255), w=1850)
            # hints
            for k, (th, hint) in enumerate([(T_H1, spec["hints"][0]), (T_H2, spec["hints"][1])]):
                if t >= th:
                    a = ease((t - th) / 0.35)
                    y = 1370 + k * 0 if False else 1268 + 0
                    hy = 1350 + k * 70 - int(20 * (1 - a))
                    txt = f"Hint {k + 1}: {hint}"
                    tw = d.textlength(txt, font=F(34, False))
                    d.rounded_rectangle([(W - tw) / 2 - 28, hy, (W + tw) / 2 + 28, hy + 56], 28,
                                        fill=(255, 255, 255, int(40 * a)))
                    d.text(((W - tw) / 2, hy + 9), txt, font=F(34, False), fill=(255, 255, 255, int(255 * a)))
        # option cards
        for k, o in enumerate(opts):
            y = 1520 + k * 120
            col = (255, 255, 255, 235)
            tc = (25, 25, 35)
            if t >= T_REVEAL:
                if o == ans: col = green + (255,); tc = (255, 255, 255)
                else: col = (255, 255, 255, 70); tc = (255, 255, 255)
            d.rounded_rectangle([120, y, 960, y + 96], 48, fill=col)
            d.text((165, y + 22), "ABC"[k], font=F(46), fill=pal[2] if t < T_REVEAL else tc)
            d.text((240, y + 22), o, font=F(46), fill=tc)
        # reveal extras
        if t >= T_REVEAL:
            a = ease((t - T_REVEAL) / 0.4)
            fr.paste(inset, (280, 1215 - int(30 * (1 - a))), inset)
            for k, ln in enumerate(wrap(d, spec["fact"], F(38, False), 900)):
                text_c(d, 1095 + k * 50, ln, F(38, False), (255, 255, 255))
            if T_REVEAL <= t < T_REVEAL + 0.15:
                d.rectangle([0, 0, W, H], fill=(255, 255, 255, 90))
        if t >= T_OUTRO:
            a = ease((t - T_OUTRO) / 0.4)
            d.rectangle([0, 0, W, H], fill=pal[0] + (int(225 * a),))
            text_c(d, 760, "How many points", F(72), (255, 255, 255, int(255 * a)))
            text_c(d, 850, "did you get?", F(72), (255, 255, 255, int(255 * a)))
            text_c(d, 990, "3 = sight only, 2 = one hint, 1 = two hints", F(36, False), (255, 255, 255, int(255 * a)))
            text_c(d, 1080, "Comment your score. New country tomorrow.", F(38), (255, 215, 90, int(255 * a)))
        ff.stdin.write(fr.convert("RGB").tobytes())
    ff.stdin.close(); ff.wait()


def make_audio(path, sr=44100, clips=None, starts=None):
    n = int(T_TOTAL * sr); t = np.arange(n) / sr
    out = np.zeros(n)
    # soft pad (two detuned chords), quieter under the outro
    for f0 in (220.0, 277.18, 329.63):
        out += 0.025 * np.sin(2 * np.pi * f0 * t) * (0.6 + 0.4 * np.sin(2 * np.pi * 0.25 * t))
    def add(sig, at):
        s = int(at * sr); e = min(n, s + len(sig)); out[s:e] += sig[: e - s]
    tick = np.sin(2 * np.pi * 1800 * np.arange(int(0.04 * sr)) / sr) * np.exp(-np.arange(int(0.04 * sr)) / (0.008 * sr)) * 0.35
    for k in range(1, int(T_END_Q)):
        add(tick, k)
    for th in (T_H1, T_H2):  # hint blip
        tt = np.arange(int(0.18 * sr)) / sr
        add(0.18 * np.sin(2 * np.pi * (600 + 900 * tt / 0.18) * tt) * np.exp(-tt * 12), th)
    ww = np.random.default_rng(1).normal(size=int(0.35 * sr)) * np.linspace(0, 1, int(0.35 * sr)) ** 2 * 0.12
    add(ww, T_REVEAL - 0.35)
    tt = np.arange(int(1.2 * sr)) / sr  # reveal chime
    add(sum(0.16 * np.sin(2 * np.pi * f * tt) for f in (880, 1108.73, 1318.5)) * np.exp(-tt * 3.5), T_REVEAL)
    if clips:
        out *= 0.55  # duck music and effects under the voice
        for k, v in clips.items():
            add(v * 0.95, starts[k])
    out = np.clip(out, -1, 1)
    pcm = (np.repeat(out[:, None], 2, 1) * 32767).astype(np.int16)
    with wave.open(path, "wb") as w:
        w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr); w.writeframes(pcm.tobytes())


if __name__ == "__main__":
    gj_path, spec_path, out = sys.argv[1:4]
    render(json.load(open(spec_path)), gj_path, out)
