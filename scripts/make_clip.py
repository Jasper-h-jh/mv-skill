# -*- coding: utf-8 -*-
"""通用：把一个 KF 目录下的 5 张关键帧合成 2.9s 帧过渡验收样片 + 五帧对比图。

目录约定（与 render_mv.py 的 ANIM_ORDER 一致）：
    frame_m2.png  frame_m1.png  frame_00.png  frame_p1.png  frame_p2.png

用法：
    python make_clip.py "C:\\path\\to\\帧动画\\KF24_长桥夜灯"
    python make_clip.py KF24_长桥夜灯 --root "C:\\path\\to\\帧动画"
    python make_clip.py "C:\\path\\to\\KF24_长桥夜灯" --outdir "D:\\review"

输出（默认写到 KF 目录，可用 --outdir 改）：
    <KF名>_帧过渡样片.mp4
    <KF名>_五帧对比.png
    ffmpeg_sample.log
"""
import argparse
import glob
import os
import shutil
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

ORDER = ["frame_m2.png", "frame_m1.png", "frame_00.png", "frame_p1.png", "frame_p2.png"]
LABELS = ["前二", "前一", "关键帧", "后一", "后二"]
W, H, FPS, HOLD, TRANS = 1920, 1080, 30, 7, 13


def find_ffmpeg():
    ff = shutil.which("ffmpeg")
    if ff:
        return ff
    # Windows WinGet 常见安装位置（版本号目录通配）
    user = os.path.expanduser("~")
    hits = glob.glob(os.path.join(
        user, "AppData", "Local", "Microsoft", "WinGet", "Packages",
        "Gyan.FFmpeg*", "**", "bin", "ffmpeg.exe"), recursive=True)
    if hits:
        return hits[0]
    return "ffmpeg"  # 交给 subprocess 报错


def load_font(size):
    for fp in (r"C:\Windows\Fonts\simhei.ttf",
               r"C:\Windows\Fonts\msyh.ttc",
               "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"):
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except OSError:
                pass
    return ImageFont.load_default()


def ease(t):
    return t * t * (3 - 2 * t)


def main():
    ap = argparse.ArgumentParser(description="五帧过渡样片 + 对比图")
    ap.add_argument("kf", help="KF 帧目录：绝对/相对路径，或配合 --root 的目录名")
    ap.add_argument("--root", default=os.getcwd(), help="当 kf 是目录名时的根目录，默认当前工作目录")
    ap.add_argument("--outdir", default="", help="输出目录，默认 KF 目录本身")
    args = ap.parse_args()

    base = args.kf if os.path.isdir(args.kf) else os.path.join(args.root, args.kf)
    base = os.path.abspath(base)
    if not os.path.isdir(base):
        sys.exit(f"找不到 KF 目录：{base}")

    missing = [n for n in ORDER if not os.path.exists(os.path.join(base, n))]
    if missing:
        sys.exit(f"目录缺少帧文件：{missing}\n目录：{base}")

    name = os.path.basename(base.rstrip(os.sep))
    outdir = os.path.abspath(args.outdir) if args.outdir else base
    os.makedirs(outdir, exist_ok=True)

    def load(n):
        im = Image.open(os.path.join(base, n)).convert("RGB")
        if im.size != (W, H):
            im = im.resize((W, H), Image.LANCZOS)
        return im

    keys = [load(n) for n in ORDER]

    frames = []
    for i, k in enumerate(keys):
        for _ in range(HOLD):
            frames.append(k)
        if i < len(keys) - 1:
            nxt = keys[i + 1]
            for j in range(1, TRANS + 1):
                frames.append(Image.blend(k, nxt, ease(j / TRANS)))

    ff = find_ffmpeg()
    out_mp4 = os.path.join(outdir, f"{name}_帧过渡样片.mp4")
    logp = os.path.join(outdir, "ffmpeg_sample.log")
    cmd = [ff, "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
           "-r", str(FPS), "-i", "-", "-an", "-c:v", "libx264", "-pix_fmt", "yuv420p",
           "-crf", "18", "-preset", "medium", "-movflags", "+faststart", out_mp4]
    with open(logp, "wb") as logf:
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=logf)
        for im in frames:
            p.stdin.write(im.tobytes())
        p.stdin.close()
        rc = p.wait()

    print("video rc", rc, "frames", len(frames), "dur", round(len(frames) / FPS, 2), "->", out_mp4)
    if rc != 0:
        with open(logp, "rb") as f:
            print(f.read()[-3000:].decode("utf-8", "ignore"))
        sys.exit(rc)

    tw, th, bar = 640, 360, 46
    sheet = Image.new("RGB", (tw * 5, th + bar), (245, 240, 235))
    d = ImageDraw.Draw(sheet)
    font = load_font(28)
    for i, k in enumerate(keys):
        x = i * tw
        sheet.paste(k.resize((tw, th), Image.LANCZOS), (x, bar))
        d.text((x + 14, 8), LABELS[i], font=font, fill=(60, 40, 45))
    out_png = os.path.join(outdir, f"{name}_五帧对比.png")
    sheet.save(out_png)
    print("sheet done ->", out_png)


if __name__ == "__main__":
    main()
