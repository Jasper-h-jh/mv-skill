# -*- coding: utf-8 -*-
"""
《一笑倾城》像素风 MV 初版样片渲染引擎
- Python/PIL 逐帧合成 1920x1080@30fps，rawvideo 管道给 ffmpeg 编码 H.264
- 背景：11 张 KF 关键帧 Ken Burns + 程序地图；sprite 统一身高/基线；黑底特效转 alpha
- 字幕：lyrics.lrc；片头署名/片尾标题为全局文字层
用法：
  python render_mv.py --stills 4,51,83      # 输出测试帧
  python render_mv.py --video               # 渲染全片
"""
import argparse
import random
import re
import subprocess
import sys
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageChops

from mv_shots import SHOTS, FXA, FXB

# ---------- 路径 ----------
MV = Path(r"C:\Users\QingKong\Desktop\DoubaoAgent\MV")
ENG = MV / "合成工程"
KF_DIR = MV / "关键帧"
FRAME_DIR = MV / "sprite素材" / "单帧"
LRC = ENG / "lyrics.lrc"
AUDIO = MV / "汪苏泷一笑倾城.mp3"
OUT = MV / "一笑倾城_像素MV_帧动画版v10.mp4"
FFMPEG = r"C:\Users\QingKong\AppData\Local\Microsoft\WinGet\Packages\Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe\ffmpeg-9.1-full_build\bin\ffmpeg.exe"

W, H, FPS = 1920, 1080, 30
DURATION = 231.91
BW, BH = 2560, 1440  # Ken Burns 运动底图

FONT_SUB = r"C:\Windows\Fonts\simhei.ttf"
FONT_TITLE = r"C:\Windows\Fonts\STKAITI.TTF"
if not Path(FONT_TITLE).exists():
    FONT_TITLE = r"C:\Windows\Fonts\simhei.ttf"

# ---------- 工具 ----------
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def cover(im: Image.Image, w: int, h: int) -> Image.Image:
    sw, sh = im.size
    s = max(w / sw, h / sh)
    nw, nh = max(1, round(sw * s)), max(1, round(sh * s))
    im = im.resize((nw, nh), Image.BILINEAR)
    x, y = (nw - w) // 2, (nh - h) // 2
    return im.crop((x, y, x + w, y + h))


def load_font(path, size):
    return ImageFont.truetype(path, size)


# ---------- LRC ----------
def parse_lrc():
    rows = []
    for line in LRC.read_text(encoding="utf-8").splitlines():
        m = re.match(r"\[(\d+):(\d+(?:\.\d+)?)\]\s*(.*)", line.strip())
        if not m:
            continue
        mm, ss, text = int(m.group(1)), float(m.group(2)), m.group(3).strip()
        rows.append((mm * 60 + ss, text))
    rows.sort(key=lambda r: r[0])
    return rows


LRC_ROWS = parse_lrc()
# 歌词轨：30s 之后、非音符
LYRICS = [(t, x) for t, x in LRC_ROWS if t >= 30 and x and x != "♪"]
# 每句结束时间 = 下一条 LRC 行时间
def lyric_end(i):
    t = LYRICS[i][0]
    for nt, _ in LRC_ROWS:
        if nt > t + 0.01:
            return nt
    return DURATION

# ---------- 背景 ----------
KF_FILES = {
    "KF01": "KF01_古城晨景.png", "KF02": "KF02_长桥回眸.png",
    "KF03": "KF03_桃花旋转.png", "KF04": "KF04_夕阳并肩.png",
    "KF05": "KF05_书案余生.png", "KF06": "KF06_四季长卷.png",
    "KF07": "KF07_桃花拥抱.png", "KF08": "KF08_林荫单车.png",
    "KF09": "KF09_琴刀高潮.png", "KF10": "KF10_孔明灯夜.png",
    "KF11": "KF11_片尾标题卡.png",
    "KF12": "KF12_琴亭初遇.png", "KF13": "KF13_竹林山道.png",
    "KF14": "KF14_琴亭同框.png", "KF15": "KF15_市井寻宝.png",
    "KF16": "KF16_长街车马.png", "KF17": "KF17_六月花巷.png",
    "KF18": "KF18_桥头诉愿.png", "KF19": "KF19_夏日风荷.png",
    "KF20": "KF20_琴前羞涩.png", "KF21": "KF21_琴亭听琴.png",
    "KF22": "KF22_竹林退匪.png", "KF23": "KF23_琴亭拥抱.png",
    "KF24": "KF24_长桥夜灯.png", "KF25": "KF25_灯会人潮.png",
    "KF26": "KF26_灯笑回眸.png", "KF27": "KF27_荷塘泛舟.png",
    "KF28": "KF28_雨后单车.png", "KF29": "KF29_溪畔小憩.png",
    "KF30": "KF30_簪花一笑.png", "KF31": "KF31_烟雨撑伞.png",
    "KF32": "KF32_江畔落日.png", "KF33": "KF33_雪山行旅.png",
    "KF34": "KF34_同案执笔.png", "KF35": "KF35_风雨同舟.png",
    "KF36": "KF36_长亭远行.png",
    "KF37": "KF37_花窗凝眸.png", "KF38": "KF38_长桥同行.png",
    "KF39": "KF39_凭栏一笑.png", "KF40": "KF40_花廊回首.png",
}
BG_CACHE = {}


def make_map_bg() -> Image.Image:
    """程序绘制仿古游历地图。"""
    im = Image.new("RGB", (BW, BH), (233, 219, 184))
    d = ImageDraw.Draw(im)
    # 纸纹斑点
    rng = np.random.default_rng(7)
    for _ in range(2600):
        x, y = int(rng.integers(0, BW)), int(rng.integers(0, BH))
        c = int(rng.integers(0, 18))
        d.point((x, y), fill=(220 - c, 205 - c, 168 - c))
    # 边框
    d.rectangle([46, 46, BW - 46, BH - 46], outline=(122, 84, 52), width=10)
    d.rectangle([70, 70, BW - 70, BH - 70], outline=(150, 110, 70), width=3)
    # 河流
    river = [(120, 1080), (520, 980), (820, 1080), (1180, 900), (1560, 980), (2000, 760), (2440, 820)]
    d.line(river, fill=(120, 160, 180), width=46, joint="curve")
    d.line(river, fill=(160, 195, 210), width=18, joint="curve")
    # 山
    for mx, my, sc in [(360, 430, 1.0), (620, 360, 1.3), (1500, 330, 1.1), (1820, 420, .9), (2180, 360, 1.2)]:
        w = 150 * sc
        d.polygon([(mx - w, my + 120 * sc), (mx, my - 90 * sc), (mx + w, my + 120 * sc)],
                  fill=(138, 154, 139), outline=(96, 112, 100))
        d.polygon([(mx - 34 * sc, my - 30 * sc), (mx, my - 90 * sc), (mx + 34 * sc, my - 30 * sc),
                   (mx + 12 * sc, my - 40 * sc), (mx - 12 * sc, my - 38 * sc)], fill=(240, 238, 228))
    # 城镇
    towns = [(520, 880, "城"), (1080, 760, "湖"), (1620, 820, "镇"), (2120, 640, "关")]
    for tx, ty, name in towns:
        d.rectangle([tx - 52, ty - 40, tx + 52, ty + 44], fill=(196, 150, 96), outline=(110, 74, 48), width=5)
        d.polygon([(tx - 64, ty - 38), (tx, ty - 92), (tx + 64, ty - 38)], fill=(150, 70, 56), outline=(96, 44, 38))
        d.text((tx - 20, ty - 26), name, font=load_font(FONT_TITLE, 44), fill=(70, 44, 30))
    # 虚线路线
    route = [(520, 880), (760, 800), (1080, 760), (1360, 800), (1620, 820), (1880, 720), (2120, 640)]
    for (x1, y1), (x2, y2) in zip(route, route[1:]):
        steps = 18
        for k in range(steps):
            if k % 2 == 0:
                a = k / steps
                b = (k + .7) / steps
                d.line([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a),
                        (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)],
                       fill=(168, 84, 60), width=8)
    # 标题
    d.text((BW // 2 - 190, 110), "江湖游历图", font=load_font(FONT_TITLE, 84), fill=(96, 60, 38))
    return im


def get_bg(key, blur=0):
    ck = (key, blur)
    if ck in BG_CACHE:
        return BG_CACHE[ck]
    if key == "map":
        im = make_map_bg()
    else:
        im = cover(Image.open(KF_DIR / KF_FILES[key]).convert("RGB"), BW, BH)
    if blur:
        im = im.filter(ImageFilter.GaussianBlur(blur))
    BG_CACHE[ck] = im
    return im


# ---------- 帧动画：22 个动作镜的 m2/m1/00/p1/p2 五帧 smoothstep 混合 ----------
ANIM_DIR = MV / "帧动画"
ANIM_ORDER = ["frame_m2.png", "frame_m1.png", "frame_00.png", "frame_p1.png", "frame_p2.png"]
KF_NAME2KEY = {v[:-4]: k for k, v in KF_FILES.items()}
ANIM_DIR2KEY = {}
if ANIM_DIR.exists():
    for d in ANIM_DIR.iterdir():
        if d.is_dir() and (d / "frame_m2.png").exists() and d.name in KF_NAME2KEY:
            ANIM_DIR2KEY[KF_NAME2KEY[d.name]] = d.name
ANIM_KEYS = set(ANIM_DIR2KEY)
ANIM_CACHE = OrderedDict()
ANIM_CACHE_MAX = 24


def _anim_frame(key, idx):
    ck = (key, idx)
    if ck in ANIM_CACHE:
        ANIM_CACHE.move_to_end(ck)
        return ANIM_CACHE[ck]
    fp = ANIM_DIR / ANIM_DIR2KEY[key] / ANIM_ORDER[idx]
    im = Image.open(fp).convert("RGB")
    if im.size != (BW, BH):
        im = im.resize((BW, BH), Image.BILINEAR)
    ANIM_CACHE[ck] = im
    if len(ANIM_CACHE) > ANIM_CACHE_MAX:
        ANIM_CACHE.popitem(last=False)
    return im


def _smooth(t):
    return t * t * (3 - 2 * t)


def get_anim_base(key, u):
    """u∈[0,1] 映射五帧节点（0/.25/.5/.75/1），相邻帧 smoothstep 交叉淡化，返回 BW×BH RGB。"""
    u = clamp(u)
    pos = u * 4.0
    i = min(3, int(pos))
    f = _smooth(pos - i)
    a = _anim_frame(key, i)
    if f <= 0.001:
        return a
    b = _anim_frame(key, i + 1)
    if f >= 0.999:
        return b
    return Image.blend(a, b, f)


def kenburns(base, shot, p):
    z = shot.get("z0", 1.06) + (shot.get("z1", 1.14) - shot.get("z0", 1.06)) * p
    cw, ch = BW / z, BH / z
    px = shot.get("px0", 0) + (shot.get("px1", 0) - shot.get("px0", 0)) * p
    py = shot.get("py0", 0) + (shot.get("py1", 0) - shot.get("py0", 0)) * p
    cx = BW / 2 + px * (BW - cw) / 2
    cy = BH / 2 + py * (BH - ch) / 2
    x0 = clamp(cx - cw / 2, 0, BW - cw)
    y0 = clamp(cy - ch / 2, 0, BH - ch)
    box = (round(x0), round(y0), round(x0 + cw), round(y0 + ch))
    return base.crop(box).resize((W, H), Image.BILINEAR).convert("RGBA")


# ---------- 色调 / 暗角 ----------
TINT_CACHE = {}
def tint_layer(tint):
    if tint is None:
        return None
    if tint not in TINT_CACHE:
        TINT_CACHE[tint] = Image.new("RGBA", (W, H), tint)
    return TINT_CACHE[tint]


def make_bottom_gradient():
    g = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    arr = np.zeros((H, W, 4), dtype=np.uint8)
    top = H - 250
    for y in range(top, H):
        a = int(85 * ((y - top) / 250) ** 1.4)
        arr[y, :, 3] = a
    return Image.fromarray(arr, "RGBA")


BOTTOM_GRAD = make_bottom_gradient()

# ---------- sprite 组 ----------
GROUP_CACHE = {}
SCALE_CACHE = {}

# 人物本体身高 / 组 union bbox 高度（伞、车、琴、刀等外伸道具会撑大 bbox）
BODY_RATIO = {
    "01_女主_待机": .95, "02_女主_行走": .98, "03_女主_奔跑": .95, "04_女主_双刀攻击": .92,
    "05_男主_待机": .97, "06_男主_行走": .97, "07_男主_抚琴": .92, "08_男主_撑伞": .80,
    "09_女主_回眸": .96, "10_女主_坐姿": .90, "11_女主_骑车": .77, "12_女主_表情差分": 1.0,
    "13_双人_拥抱": .95, "14_男主_挥袖": .95, "15_男主_骑车": .83, "16_男主_静坐": .85,
    "17_男主_表情差分": 1.0, "18_NPC路人": .96, "21_匪徒": .95,
}

SHADOW_CACHE = {}
def get_shadow(w: int):
    w = max(48, int(w))
    if w in SHADOW_CACHE:
        return SHADOW_CACHE[w]
    h = max(14, int(w * 0.18))
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.ellipse([3, 3, w - 3, h - 3], fill=(24, 14, 18, 82))
    layer = layer.filter(ImageFilter.GaussianBlur(3.2))
    SHADOW_CACHE[w] = layer
    return layer


def load_group(g):
    if g in GROUP_CACHE:
        return GROUP_CACHE[g]
    d = FRAME_DIR / g
    imgs = []
    for p in sorted(d.glob("frame_*.png")):
        # 特效组(19/20)保留黑底不透明，合成时用 screen 滤色混合，黑底天然消失
        im = Image.open(p).convert("RGBA")
        imgs.append(im)
    ub = None
    for im in imgs:
        b = im.getbbox()
        if b:
            ub = b if ub is None else (min(ub[0], b[0]), min(ub[1], b[1]),
                                       max(ub[2], b[2]), max(ub[3], b[3]))
    grp = {"imgs": imgs, "ub": ub, "w": imgs[0].width, "h": imgs[0].height}
    GROUP_CACHE[g] = grp
    return grp


def get_scaled(g, H, flip=False, alpha=1.0):
    key = (g, H, flip, round(alpha, 2))
    if key in SCALE_CACHE:
        return SCALE_CACHE[key]
    grp = load_group(g)
    x0, y0, x1, y1 = grp["ub"]
    body = BODY_RATIO.get(g, 1.0)
    s = H / ((y1 - y0) * body)
    cx = (x0 + x1) / 2
    if flip:
        cx = grp["w"] - cx
    bottom = y1 * s
    frames = []
    for im in grp["imgs"]:
        nw, nh = max(1, round(im.width * s)), max(1, round(im.height * s))
        z = im.resize((nw, nh), Image.BILINEAR)
        if flip:
            z = z.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
        if alpha < 0.999:
            aa = z.getchannel("A").point(lambda v: int(v * alpha))
            z.putalpha(aa)
        frames.append(z)
    res = (frames, cx * s, bottom, (x1 - x0) * s)
    SCALE_CACHE[key] = res
    return res


def frame_index(act, lt, t0):
    grp = load_group(act["g"])
    n = len(grp["imgs"])
    if act.get("frame"):
        return max(0, min(n - 1, act["frame"] - 1))
    fps = act.get("fps", 10)
    i = int((lt - t0) * fps + act.get("phase", 0))
    if act.get("once"):
        return min(i, n - 1)
    return i % n


def place_actor(canvas, act, lt, dur):
    t0 = act.get("t0", 0.0)
    t1 = act.get("t1", dur)
    if not (t0 <= lt < t1):
        return
    idx = frame_index(act, lt, t0)
    frames, cx_s, bottom_s, cw_s = get_scaled(act["g"], act["H"], act.get("flip", False),
                                              act.get("alpha", 1.0))
    im = frames[idx]
    p = clamp((lt - t0) / max(0.001, t1 - t0))
    ax = act["x"] * W
    ay = act["y"] * H
    if "move" in act:
        x0, x1 = act["move"]
        ax = (x0 + (x1 - x0) * p) * W
    if "move_y" in act:
        y0, y1 = act["move_y"]
        ay = (y0 + (y1 - y0) * p) * H
    # 落地阴影
    if act.get("shadow", True):
        sw = cw_s * act.get("shadow_w", 0.62)
        sh = get_shadow(sw)
        canvas.alpha_composite(sh, (round(ax - sh.width / 2), round(ay - sh.height * 0.55)))
    px = round(ax - cx_s)
    py = round(ay - bottom_s)
    canvas.alpha_composite(im, (px, py))


def place_fx(canvas, act, lt, dur):
    """黑底特效用 screen 滤色混合：黑色不改变背景，辉光/粒子自然叠加。
    注意：19/20 组每帧是一种独立特效类型，必须用 frame=N 指定，不做帧循环。"""
    t0 = act.get("t0", 0.0)
    t1 = act.get("t1", dur)
    if not (t0 <= lt < t1):
        return
    idx = (act["frame"] - 1) if act.get("frame") else 0
    frames, *_ = get_scaled(act["g"], act["H"], False, 1.0)
    im = frames[idx].convert("RGB")
    strength = act.get("alpha", 1.0)
    if strength < 0.999:
        im = Image.blend(Image.new("RGB", im.size, (0, 0, 0)), im, clamp(strength))
    ax, ay = act["x"] * W, act["y"] * H
    px, py = round(ax - im.width / 2), round(ay - im.height / 2)
    cx0, cy0 = max(0, px), max(0, py)
    cx1, cy1 = min(W, px + im.width), min(H, py + im.height)
    if cx1 <= cx0 or cy1 <= cy0:
        return
    fx_crop = im.crop((cx0 - px, cy0 - py, cx1 - px, cy1 - py))
    bg_crop = canvas.crop((cx0, cy0, cx1, cy1)).convert("RGB")
    screened = ImageChops.screen(bg_crop, fx_crop)
    canvas.paste(screened, (cx0, cy0))


# ---------- 文字 ----------
SUB_CACHE = {}
def subtitle_layer(text):
    if text in SUB_CACHE:
        return SUB_CACHE[text]
    font = load_font(FONT_SUB, 46)
    tmp = Image.new("RGBA", (10, 10))
    dd = ImageDraw.Draw(tmp)
    bbox = dd.textbbox((0, 0), text, font=font, stroke_width=4)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad = 18
    layer = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((pad - bbox[0], pad - bbox[1]), text, font=font,
           fill=(255, 255, 255, 255), stroke_width=4, stroke_fill=(42, 30, 34, 255))
    SUB_CACHE[text] = layer
    return layer


def draw_subtitle(canvas, t):
    cur = None
    for i, (st, text) in enumerate(LYRICS):
        if st <= t < lyric_end(i):
            cur = text
            break
    if cur:
        layer = subtitle_layer(cur)
        x = (W - layer.width) // 2
        canvas.alpha_composite(layer, (x, 982))


def text_layer(text, size, fill, stroke=0, stroke_fill=(42, 30, 34, 255), font_path=FONT_TITLE):
    font = load_font(font_path, size)
    tmp = Image.new("RGBA", (10, 10))
    dd = ImageDraw.Draw(tmp)
    bbox = dd.textbbox((0, 0), text, font=font, stroke_width=stroke)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    pad = stroke + 12
    layer = Image.new("RGBA", (tw + pad * 2, th + pad * 2), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.text((pad - bbox[0], pad - bbox[1]), text, font=font, fill=fill,
           stroke_width=stroke, stroke_fill=stroke_fill)
    return layer


def with_alpha(layer, k):
    if k >= 0.999:
        return layer
    z = layer.copy()
    z.putalpha(z.getchannel("A").point(lambda v: int(v * clamp(k))))
    return z


def draw_intro(canvas, t):
    # 主标题 1.0-8.0
    if 1.0 <= t < 8.0:
        k = min(clamp((t - 1.0) / 1.0), clamp((8.0 - t) / 1.0))
        title = with_alpha(text_layer("一笑倾城", 150, (244, 214, 140, 255), 8), k)
        canvas.alpha_composite(title, ((W - title.width) // 2, 280))
    if 4.33 <= t < 8.0:
        k = min(clamp((t - 4.33) / 0.8), clamp((8.0 - t) / 1.0))
        sub = with_alpha(text_layer("电视剧《微微一笑很倾城》片头曲", 38, (245, 240, 232, 255), 3,
                                   font_path=FONT_SUB), k)
        canvas.alpha_composite(sub, ((W - sub.width) // 2, 500))


def draw_credits(canvas, t):
    if 9.5 <= t < 20.6:
        k = min(clamp((t - 9.5) / 0.6), clamp((20.6 - t) / 0.6))
        line = "作词 Finale　·　作曲 汪苏泷　·　演唱 汪苏泷"
        layer = text_layer(line, 40, (255, 244, 224, int(255 * k)), 3, font_path=FONT_SUB)
        pw, ph = layer.width + 70, layer.height + 34
        panel = Image.new("RGBA", (pw, ph), (30, 20, 24, int(128 * k)))
        px, py = (W - pw) // 2, 88
        canvas.alpha_composite(panel, (px, py))
        canvas.alpha_composite(layer, (px + (pw - layer.width) // 2,
                                      py + (ph - layer.height) // 2))


def draw_endcard(canvas, t):
    if t >= 223.2:
        k = clamp((t - 223.2) / 1.4)
        title = with_alpha(text_layer("一笑倾城", 132, (244, 214, 140, 255), 8), k)
        canvas.alpha_composite(title, ((W - title.width) // 2, 196))


def draw_paper(canvas, shot, lt):
    if not shot.get("paper"):
        return
    # 宣纸完全不透明，遮住 KF05 自带人物；仅文字做淡入
    paper = Image.new("RGBA", (1060, 650), (246, 239, 222, 255))
    d = ImageDraw.Draw(paper)
    d.rectangle([0, 0, 1059, 649], outline=(150, 110, 70, 255), width=6)
    canvas.alpha_composite(paper, (430, 205))
    k = clamp(lt / 0.8)
    title = with_alpha(text_layer("一笑倾城", 120, (120, 40, 40, 255), 0), k)
    canvas.alpha_composite(title, ((W - title.width) // 2, 300))
    sub = with_alpha(text_layer("—— 余生篇章 ——", 40, (110, 80, 55, 255), 0,
                                font_path=FONT_SUB), k)
    canvas.alpha_composite(sub, ((W - sub.width) // 2, 470))


# ---------- 镜头查找 ----------
def shot_at(t):
    for i, s in enumerate(SHOTS):
        if s["t0"] <= t < s["t1"]:
            return i, s
    return len(SHOTS) - 1, SHOTS[-1]


# ---------- 场景层（不含全局文字，便于叠化） ----------
def render_scene(shot, lt, t):
    dur = shot["t1"] - shot["t0"]
    p = clamp(lt / dur)

    key = shot["bg"]
    if key in ANIM_KEYS:
        cycle = shot.get("anim_cycle")
        u = clamp(lt / cycle) if cycle else p
        base = get_anim_base(key, u)
    else:
        base = get_bg(key, shot.get("blur", 0))
    canvas = kenburns(base, shot, p)

    tint = tint_layer(shot.get("tint"))
    if tint is not None:
        canvas = Image.alpha_composite(canvas, tint)
    canvas.alpha_composite(BOTTOM_GRAD)

    for act in shot["actors"]:
        place_actor(canvas, act, lt, dur)
    for fx in shot["fx"]:
        place_fx(canvas, fx, lt, dur)

    draw_paper(canvas, shot, lt)

    # 镜头淡入淡出黑场
    fi, fo = shot.get("fade_in", 0), shot.get("fade_out", 0)
    if fi > 0 and lt < fi:
        canvas = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), canvas, clamp(lt / fi))
    if fo > 0 and lt > dur - fo:
        k = clamp((dur - lt) / fo)
        canvas = Image.blend(Image.new("RGBA", (W, H), (0, 0, 0, 255)), canvas, k)

    # 命中白闪（可指定触发时刻 flash_t0）
    fl = shot.get("flash", 0)
    fl0 = shot.get("flash_t0", 0.0)
    if fl and fl0 <= lt < fl0 + 0.30:
        k = (lt - fl0) / 0.30
        a = int(190 * (1 - k) * clamp(fl))
        canvas.alpha_composite(Image.new("RGBA", (W, H), (255, 246, 228, a)))

    return canvas


# ---------- 单帧 ----------
def render_frame(t):
    idx, shot = shot_at(t)
    dur = shot["t1"] - shot["t0"]
    lt = t - shot["t0"]
    canvas = render_scene(shot, lt, t)

    # 相邻镜头叠化：仅混合场景层，字幕/片头/片尾保持全局清晰
    xf = shot.get("xfade", 0)
    if xf > 0 and lt < xf and idx > 0:
        prev = SHOTS[idx - 1]
        pdur = prev["t1"] - prev["t0"]
        plt = pdur - xf + lt
        prev_canvas = render_scene(prev, plt, prev["t0"] + plt)
        canvas = Image.blend(prev_canvas, canvas, clamp(lt / xf))

    draw_subtitle(canvas, t)
    draw_intro(canvas, t)
    draw_credits(canvas, t)
    draw_endcard(canvas, t)

    return canvas.convert("RGB")


# ---------- 入口 ----------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stills", default="")
    ap.add_argument("--video", action="store_true")
    args = ap.parse_args()

    if args.stills:
        for token in args.stills.split(","):
            t = float(token)
            im = render_frame(t)
            fp = ENG / f"still_{t:07.2f}.png"
            im.save(fp)
            print("saved", fp.name)
        return

    if args.video:
        n_frames = int(round(DURATION * FPS))
        logf = open(ENG / "ffmpeg.log", "wb")
        cmd = [
            FFMPEG, "-y", "-loglevel", "warning",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-i", str(AUDIO),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k",
            "-t", f"{DURATION:.2f}", "-movflags", "+faststart",
            str(OUT),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stderr=logf)
        try:
            for i in range(n_frames):
                t = i / FPS
                frame = render_frame(t)
                proc.stdin.write(frame.tobytes())
                if i % 300 == 0:
                    print(f"frame {i}/{n_frames}  t={t:6.1f}s", flush=True)
        finally:
            proc.stdin.close()
            rc = proc.wait()
            logf.close()
        print("ffmpeg rc =", rc, "->", OUT)
        if rc != 0:
            print((ENG / "ffmpeg.log").read_text(encoding="utf-8", errors="ignore")[-3000:])
            sys.exit(1)


if __name__ == "__main__":
    main()
