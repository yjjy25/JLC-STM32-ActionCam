"""Render the film from real EDA captures, CAD frame sequences and host results.
All input and output paths are local. Run from the repository on Windows.
"""

import argparse
import csv
import json
import math
import os
import re
import subprocess as sp
import tempfile
import time
from functools import lru_cache as cache
from pathlib import Path

import cv2
import numpy as np
from imageio_ffmpeg import get_ffmpeg_exe
from PIL import Image, ImageColor, ImageDraw, ImageFilter, ImageFont

P = Path(__file__).resolve().parent
MEDIA = P.parent
ROOT = MEDIA.parent
B = ROOT / "build/v4"
CAP = ROOT / "outputs/eda-capture-v4"
E = P / "evidence"
FF = get_ffmpeg_exe()
NAME = "TRAIL407-R1-camera-v4"
data = json.loads((P / "timeline.json").read_bytes())
measured = json.loads((CAP / "measurements.json").read_bytes())
S = {a["name"]: a for a in data["scenes"]}
FPS = data["rate"]
TOTAL = data["total"]
W, H = 1920, 1080
MINT = "#70F1D5"
MUTE = "#9EB7C5"
SUB = "#BCD2DC"
WHITE = "#F4F8FA"
AMBER = "#FFAE59"
GREY = "#617D8D"
INK = "#08141E"
LINE = "#314855"
PAPER = "#FCFAF6"
MONO = "consola.ttf"
BMONO = "consolab.ttf"
CN = "msyh.ttc"
BOLD = "msyhbd.ttc"
TITLE = "seguibl.ttf"
HEAD = "bahnschrift.ttf"
NUMBER = "bahnschrift.ttf"
fontdir = Path(os.getenv("WINDIR", "C:/Windows")) / "Fonts"
cv2.setNumThreads(2)


def clamp(x):
    return max(0, min(1, x))


def ease(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def out(x):
    return 1 - (1 - clamp(x)) ** 3


def rgb(color):
    return ImageColor.getrgb(color) if type(color) == str else color


def mix(a, b, t):
    return tuple(round(x + (y - x) * clamp(t)) for x, y in zip(rgb(a), rgb(b)))


@cache(110)
def face(size, name):
    return ImageFont.truetype(str(fontdir / name), size)


def tx(im, x, y, txt, sz=38, color=WHITE, font=CN, anc="lm", limit=None):
    d = ImageDraw.Draw(im)
    f = face(sz, font)
    if limit and d.textlength(txt, font=f) > limit:
        sz = int(sz * limit / d.textlength(txt, font=f))
        f = face(sz, font)
    d.text((int(x), int(y)), txt, fill=color, font=f, anchor=anc)


def bar(im, box, color):
    x0, y0, x1, y1 = map(round, box)
    if x1 > x0 and y1 > y0:
        ImageDraw.Draw(im).rectangle((x0, y0, x1, y1), fill=color)


def path(im, pts, color, width=2):
    ImageDraw.Draw(im).line(
        [(round(x), round(y)) for x, y in pts], fill=color, width=width, joint="curve"
    )


def line(im, x, y, x2, y2, color=LINE, w=2):
    path(im, [(x, y), (x2, y2)], color, w)


def dot(im, x, y, r, color, outline=0):
    b = (x - r, y - r, x + r, y + r)
    d = ImageDraw.Draw(im)
    if outline:
        d.ellipse(b, outline=color, width=outline)
    else:
        d.ellipse(b, fill=color)


def yes(im, x, y, r=15, c=MINT):
    path(
        im,
        [(x - r, y), (x - r * 0.26, y + r * 0.7), (x + r, y - r * 0.72)],
        c,
        max(3, round(r * 0.27)),
    )


def shutter(im, x, y, r=25):
    for i in range(6):
        a = i * math.pi / 3
        polar = lambda rr, theta, a=a: (
            round(x + r * rr * math.cos(a + theta)),
            round(y + r * rr * math.sin(a + theta)),
        )
        ImageDraw.Draw(im).polygon(
            [polar(1, 0.08), polar(1, 0.99), polar(0.48, 0.12), polar(0.48, -0.79)],
            fill=MINT if i else AMBER,
        )


def brackets(im, box, c, w=4, k=27):
    x, y, X, Y = box
    for px, s in [(x, 1), (X, -1)]:
        for py, t in [(y, 1), (Y, -1)]:
            path(im, [(px + s * k, py), (px, py), (px, py + t * k)], c, w)


def focus(im, rect, prog=1, col=AMBER, shade=0.105, size=24):
    x, y, X, Y = map(round, rect)
    if prog <= 0:
        return
    assert 0 <= x < X <= W and 0 <= y < Y <= H
    if shade:
        buf = im.crop((x, y, X, Y))
        im.paste(Image.blend(buf, Image.new("RGB", buf.size, col), shade * clamp(prog)), (x, y))
    off = round(11 * (1 - out(prog)))
    brackets(
        im,
        (x - off, y - off, X + off, Y + off),
        "#242C32",
        7,
        min(size, (X - x) // 3, (Y - y) // 3),
    )
    brackets(
        im, (x - off, y - off, X + off, Y + off), col, 4, min(size, (X - x) // 3, (Y - y) // 3)
    )


def rel(box, ratio):
    x, y, X, Y = box
    return tuple(
        round(c + f * a) for c, f, a in zip((x, y, x, y), (X - x, Y - y, X - x, Y - y), ratio)
    )


def focus_rel(im, box, ratio, progress=1, col=AMBER, shade=0.1, size=23):
    focus(im, rel(box, ratio), progress, col, shade, size)


@cache(5)
def backdrop(kind):
    yy, xx = np.mgrid[0:270, 0:480].astype("float32")
    center = (310, 95) if kind in ("hero", "tray") else (157, 110)
    d = np.exp(-(((xx - center[0]) / 171) ** 2) - ((yy - center[1]) / 136) ** 2)
    a = np.array([6, 14, 22], dtype="float32") + d[:, :, None] * np.array(
        [10, 23, 31] if kind != "hero" else [15, 32, 47], dtype="float32"
    )
    im = Image.fromarray(cv2.resize(a, (W, H), interpolation=cv2.INTER_CUBIC).astype("uint8"))
    if kind in ("hero", "tray"):
        draw = ImageDraw.Draw(im, "RGBA")
        for x in range(0, W, 66):
            draw.line((x, 0, x, H), fill=(130, 202, 215, 12), width=1)
        for y in range(0, H, 66):
            draw.line((0, y, W, y), fill=(130, 202, 215, 12), width=1)
        for x in range(0, W, 198):
            for y in range(0, H, 198):
                draw.ellipse((x - 2, y - 2, x + 2, y + 2), fill=(125, 192, 208, 33))
    return im


@cache(42)
def fit_asset(p, w, h, nearest=False):
    pic = Image.open(p)
    if pic.mode == "RGBA" or pic.mode == "P" and "transparency" in pic.info:
        pic = pic.convert("RGBA")
        bg = Image.new("RGB", pic.size, "black")
        bg.paste(pic, (0, 0), pic)
        pic = bg
    else:
        pic = pic.convert("RGB")
    scale = min(w / pic.width, h / pic.height)
    size = (round(pic.width * scale), round(pic.height * scale))
    return pic.resize(size, Image.Resampling.NEAREST if nearest else Image.Resampling.LANCZOS)


def place(im, p, box, back=None, nearest=False):
    x, y, X, Y = map(round, box)
    if back:
        bar(im, (x, y, X, Y), back)
    pic = fit_asset(p, X - x, Y - y, nearest)
    l = x + (X - x - pic.width) // 2
    t = y + (Y - y - pic.height) // 2
    im.paste(pic, (l, t))
    return (l, t, l + pic.width, t + pic.height)


def eda(im, name, box, back=None):
    return place(im, CAP / (name + ".png"), box, back)


@cache(1)
def frame_dirs():
    # Never fill gaps in a partial re-render with older frames. The original
    # production run kept the PCB-only retake in a separate directory.
    fresh = B / "frames"
    if any(fresh.glob("trail-*.png")):
        return fresh, fresh
    return B / "board-optix", B / "optix"


def fnum(n):
    board, assembly = frame_dirs()
    return (board if n <= 264 else assembly) / f"trail-{n:04d}.png"


def motion(im, n, cx, cy, width, shadow=True):
    pic = Image.open(fnum(n)).convert("RGBA")
    h = round(pic.height * width / pic.width)
    if width != pic.width:
        pic = pic.resize((width, h), Image.Resampling.BICUBIC)
    x = round(cx - width / 2)
    y = round(cy - h / 2)
    if shadow:
        a = pic.getchannel("A").resize((width // 8, h // 8), Image.Resampling.BILINEAR)
        a = a.filter(ImageFilter.GaussianBlur(4.5)).point(lambda p: p * 0.65).resize((width, h))
        im.paste((1, 6, 11), (x + 4, y + 41, x + 4 + width, y + 41 + h), a)
    im.paste(pic, (x, y), pic)


def strip(im, label, right="", idx=None):
    if idx:
        tx(im, 83, 62, idx, 26, MINT, BMONO)
    tx(im, 161 if idx else 83, 60, label, 31, WHITE, BOLD)
    tx(im, 1838, 62, right, 25, MUTE, MONO, "rm")
    line(im, 82, 103, 1838, 103, LINE, 1)


def foot(im, frame, chapter, tag):
    bar(im, (0, 962, W, H), "#061018")
    line(im, 0, 962, W, 962, "#223C48", 1)
    # Captions never cover an EDA window, the title block or the imagery.
    sub = next((c["text"] for c in data["subtitles"] if c["start"] <= frame < c["end"]), "")
    tx(im, 960, 1010, sub, 45, WHITE, BOLD, "mm", 1280)
    tx(im, 74, 1014, chapter, 26, MINT, BOLD, limit=244)
    tx(im, 1846, 1014, tag, 24, MUTE, BMONO, "rm", 245)
    bar(im, (0, 1073, W, 1079), "#1C3440")
    bar(im, (0, 1073, W * (frame + 1) / TOTAL, 1079), MINT)


def ruler(im, x, y, l, progress=1):
    line(im, x, y, x + l * progress, y, LINE, 2)
    for i in range(41):
        if i / 40 <= progress:
            line(im, x + l * i / 40, y, x + l * i / 40, y + (16 if i % 5 == 0 else 7), GREY, 2)


def row(im, x, y, prefix, desc, col=MINT, w=530):
    tx(im, x, y, prefix, 32, col, BMONO)
    tx(im, x + w, y, desc, 31, WHITE, BOLD, "rm", w - 151)


def mast(im, title, sub, x, y, w=860):
    tx(im, x, y, title, 52, WHITE, BOLD, limit=w)
    tx(im, x, y + 66, sub, 30, MUTE, CN, limit=w)


def window(im, src, focuses=()):
    box = eda(im, src + "-window", (70, 12, 1850, 950))
    assert box[1] >= 0 and box[3] < 960
    for coords, k, c in focuses:
        focus_rel(im, box, coords, k, c, 0.057)
    return box


def winrect(a, b, c, d):
    return (a / 1280, b / 723, c / 1280, d / 723)


def tick(im, x, y, txt, n, progress):
    color = MINT if progress > 0 else GREY
    dot(im, x, y, 10, color if progress > 0 else GREY, 0 if progress > 0 else 2)
    tx(im, x + 44, y, txt, 42, WHITE if progress > 0 else MUTE, BOLD)
    tx(im, x - 44, y, n, 26, color, BMONO, "rm")


def intro(im, name, t, q, frame):
    if name == "inspire":
        motion(im, round(1 + q * 149), 1270, 462, 1322)
        shutter(im, 120, 122, 33)
        tx(im, 180, 124, "嘉立创 EDA  ·  设计记录", 33, SUB, BOLD)
        shift = round(48 * (1 - out(t / 0.66)))
        tx(im, 85 - shift, 304, "TRAIL", 158, WHITE, TITLE)
        tx(im, 75 - shift, 507, "407", 239, AMBER, TITLE)
        tx(im, 99, 694, "自制骑行相机", 72, WHITE, BOLD)
        ruler(im, 101, 777, 515, out(t / 0.93))
        tx(im, 100, 846, "STM32F407  +  OV2640", 39, MINT, BMONO)
        tx(im, 1829, 894, "主板三维渲染", 26, MUTE, CN, "rm")
        return "设计构想", "TRAIL 407   R1"
    if t < 2.37:
        motion(im, 151 + min(113, round(113 * t / 2.37)), 1378, 470, 1188, False)
        bar(im, (0, 0, 786, 962), INK)
        tx(im, 88, 145, "在单片机上", 68, WHITE, BOLD)
        tx(im, 85, 252, "怎么录像？", 92, AMBER, BOLD)
        for i, (head, detail) in enumerate(
            [("OV2640", "输出 JPEG"), ("STM32F407", "封装为 AVI"), ("microSD", "分段写入")]
        ):
            k = out((t - 0.16 - i * 0.36) / 0.35)
            y = 432 + i * 160
            c = mix(GREY, MINT, k)
            if i < 2:
                line(im, 121, y + 21, 121, y + 137, LINE, 3)
            dot(im, 121, y, 10, c)
            tx(im, 163 + 25 * (1 - k), y, head, 46, mix(GREY, WHITE, k), HEAD)
            tx(im, 698, y, detail, 34, c, BOLD, "rm")
        return "主板局部渲染", "JPEG   /   AVI"
    window(im, "3D-quarter", [(winrect(24, 123, 242, 156), out((t - 2.68) / 0.2), AMBER)])
    return "嘉立创三维预览", "JLCEDA PRO   4.1"


def paper(im, name, t, q, frame):
    if name in ("tree", "mcu", "periph"):
        src, ch, tag = {
            "tree": ("P1", "P1   电源", "TYPE-C  /  3V3"),
            "mcu": ("P2", "P2   主控", "STM32F407VET6"),
            "periph": ("P3", "P3   影像与存储", "DCMI  /  SPI"),
        }[name]
        if name == "tree":
            boxes = [(winrect(24, 123, 242, 278), out((t - 0.15) / 0.33), AMBER)]
            if t > 1.78:
                boxes.append((winrect(292, 155, 496, 612), out((t - 1.78) / 0.23), AMBER))
        elif name == "mcu":
            boxes = [(winrect(291, 156, 514, 596), out((t - 0.7) / 0.26), AMBER)]
        else:
            options = [
                (1.12, winrect(291, 155, 501, 378)),
                (2.32, winrect(501, 155, 718, 378)),
                (3.22, winrect(719, 155, 956, 509)),
            ]
            boxes = [(rect, out((t - st) / 0.16), AMBER) for st, rect in options]
        window(im, src, boxes)
        return ch, tag
    if name == "input":
        strip(im, "电源入口", "J1  /  TYPE-C-31-M-16", "P1")
        a = eda(im, "P1-TypeC", (82, 138, 981, 853))
        b = eda(im, "3D-IO-canvas", (1010, 138, 1838, 853), "#000000")
        focus_rel(im, a, (0.15, 0.205, 0.86, 0.468), out((t - 0.38) / 0.25), AMBER)
        focus_rel(im, b, (0.39, 0.465, 0.76, 0.735), out((t - 1.15) / 0.21), MINT, 0.035)
        tx(im, 83, 901, "J1   /   VBUS", 33, SUB, BMONO)
        tx(im, 981, 901, "输入 5 V", 33, MINT, BOLD, "rm")
        tx(im, 1012, 901, "嘉立创三维预览", 31, SUB, BOLD)
        tx(im, 1838, 901, "USB Type-C", 34, MINT, HEAD, "rm")
        return "P1   供电局部", "5 V   INPUT"
    if name == "supply":
        strip(im, "从 USB 到 3.3 V", "VBUS   /   SYS   /   3V3", "P1")
        for i, (x, src, chip, label) in enumerate(
            [(83, "P1-charge", "BQ24074", "充电管理"), (980, "P1-regulator", "TPS63001", "升降压")]
        ):
            k = out((t - (1.29 if i else 0.04)) / 0.28)
            tx(im, x, 194, chip, 55, mix(MUTE, MINT, k), HEAD)
            tx(im, x + 851, 194, label, 39, WHITE, BOLD, "rm")
            a = eda(im, src, (x, 258, x + 855, 763))
            if i:
                focus_rel(im, a, (0.378, 0.334, 0.84, 0.725), k, AMBER)
            else:
                focus_rel(im, a, (0.398, 0.177, 0.62, 0.786), k, AMBER)
            p = out((t - (1.6 if i else 0.28)) / (1.4 if i else 0.92))
            line(im, x, 853, x + 851, 853, LINE, 4)
            line(im, x, 853, x + 851 * p, 853, MINT, 4)
            dot(im, x + 851 * p, 853, 9, MINT)
            tx(im, x, 900, "SYS" if i else "VBUS", 29, SUB, BMONO)
            tx(im, x + 851, 899, "3.3 V" if i else "SYS", 37, MINT, BMONO, "rm")
        return "P1   供电局部", "POWER PATH"
    if name == "open":
        strip(im, "电芯规格待确认", "R7  /  DNP", "P1")
        mast(im, "充电跳线留空", "先核实电芯允许的电压、电流和温度范围。", 82, 185)
        tx(im, 1838, 198, "禁止试充", 53, AMBER, BOLD, "rm")
        a = eda(im, "P1-R7", (81, 328, 948, 838))
        b = eda(im, "PCB-power", (974, 328, 1838, 838), "#000000")
        focus_rel(im, a, (0.185, 0.164, 0.484, 0.321), out((t - 0.5) / 0.3), AMBER)
        focus_rel(im, b, (0.53, 0.404, 0.704, 0.602), out((t - 1.5) / 0.29), MINT)
        tx(im, 82, 892, "原理图   /   CE_N", 30, SUB, BOLD)
        tx(im, 977, 892, "PCB 局部   /   R7 DNP", 30, SUB, BOLD)
        return "P1   充电保护", "R7   OPEN"
    if name == "pins":
        strip(im, "相邻两脚，分开收发", "U1   /   LQFP-100", "P2")
        a = eda(im, "P2-PA6", (80, 126, 1095, 932))
        first = t < 3.14
        k = out((t - (0.23 if first else 3.14)) / 0.26)
        ratio = (0.125, 0.366, 0.467, 0.414) if first else (0.125, 0.405, 0.467, 0.451)
        focus_rel(im, a, ratio, k, AMBER if first else "#28B698", 0.17, 13)
        x = 1165
        for i, (pin, signal, detail, num) in enumerate(
            [
                ("PA6", "DCMI_PIXCLK", "接收摄像头像素时钟", "31"),
                ("PA7", "SPI1_MOSI", "向取景屏发送数据", "32"),
            ]
        ):
            y = 226 + i * 294
            active = bool(i) != first
            fg = (AMBER if not i else MINT) if active else MUTE
            tx(im, x, y, pin, 74, fg, TITLE)
            tx(im, 1824, y, "PIN  " + num, 34, fg, BMONO, "rm")
            tx(im, x, y + 91, signal, 44, WHITE if active else MUTE, BMONO)
            tx(im, x, y + 155, detail, 39, WHITE if active else MUTE, BOLD)
            line(im, x, y + 218, 1826, y + 218, LINE, 2)
            if active:
                line(im, x, y + 218, x + 661 * k, y + 218, fg, 4)
        tx(im, x, 827, "SWD 调试口", 34, SUB, BOLD)
        tx(im, 1826, 827, "PA13 / PA14", 32, MINT, BMONO, "rm")
        tx(im, x, 890, "38 路引脚分配通过检查", 29, MUTE)
        return "P2   引脚局部", "U1   /   PINOUT"
    if name == "data":
        strip(im, "一帧图像的去向", "OV2640   /   JPEG", "P3")
        specs = [
            ("P3-OV2640", "J4", "摄像头", "DCMI", "8 位数据输入"),
            ("P3-LCD", "J5", "取景屏", "SPI1", "160 × 80 取景"),
            ("P3-SD", "J7", "存储卡", "SPI2", "照片和录像"),
        ]
        for i, (src, ref, title, kind, desc) in enumerate(specs):
            x = 82 + i * 594
            k = out((t - [0.08, 1.22, 2.5][i]) / 0.35)
            col = mix(GREY, MINT, k)
            tx(im, x, 203, ref, 51, col, BMONO)
            tx(im, x + 553, 199, title, 44, WHITE, BOLD, "rm")
            a = eda(im, src, (x, 264, x + 555, 710), "#FDFBF7")
            line(im, x, 710, x + 555 * k, 710, col, 6)
            tx(im, x, 779, kind, 42, col, HEAD)
            tx(
                im,
                x,
                859,
                desc
                if i != 2
                else ("640 × 480    JPG" if t < 3.86 else "320 × 240    MJPEG / AVI"),
                35,
                WHITE,
                BOLD,
                limit=550,
            )
            if i == 2 and t > 2.4:
                brackets(im, (x - 4, 263, x + 559, 712), AMBER, 6, 38)
        return "P3   接口局部", "JPG  /  MJPEG"
    if name == "keys":
        strip(im, "两个按键怎么用", "SW4  /  SW3", "P3")
        a = eda(im, "P3-keys", (83, 172, 990, 812), PAPER)
        b = eda(im, "3D-top-canvas", (1034, 141, 1837, 846), "black")
        one = t < 1.69
        progress = out((t - (0.08 if one else 1.68)) / 0.25)
        focus_rel(
            im,
            a,
            (0.2, 0.507, 0.708, 0.638) if one else (0.2, 0.283, 0.708, 0.423),
            progress,
            AMBER,
        )
        focus_rel(
            im,
            b,
            (0.742, 0.272, 0.911, 0.367) if one else (0.742, 0.144, 0.911, 0.241),
            progress,
            AMBER,
        )
        tx(im, 83, 886, "SW4    MODE", 39, MINT if one else MUTE, BMONO)
        tx(im, 930, 883, "切换模式", 36, WHITE if one else MUTE, BOLD, "rm")
        tx(im, 1034, 886, "SW3    REC", 39, AMBER if not one else MUTE, BMONO)
        tx(im, 1838, 883, "拍照或录制", 36, WHITE if not one else MUTE, BOLD, "rm")
        return "P3   按键局部", "MODE  /  REC"
    raise KeyError(name)


def board(im, name, t, q, frame):
    if name == "size":
        if t < 2.59:
            window(im, "PCB", [(winrect(317, 103, 950, 622), out((t - 0.32) / 0.3), MINT)])
            return "PCB   全板", "56 x 46 mm"
        window(
            im,
            "3D-top",
            [
                (winrect(578, 113, 767, 308), out((t - 2.63) / 0.23), AMBER),
                (winrect(757, 563, 877, 664), out((t - 3.36) / 0.22), AMBER),
            ],
        )
        return "三维预览   正面", "microSD  /  USB"
    if name in ("rats", "power", "routes"):
        timings = [
            S["rats"]["in"],
            S["power"]["in"],
            S["routes"]["in"],
            S["routes"]["in"] + 37,
            S["routes"]["in"] + 72,
            S["routes"]["in"] + 114,
        ]
        i = max(j for j, x in enumerate(timings) if frame >= x)
        allst = measured["stages"]
        st = allst[i]
        since = (frame - timings[i]) / FPS
        k = out(since / 0.31)
        # Full canvas in the same rectangle across the six authentic revisions.
        area = (65, 35, 1158, 936)
        box = eda(im, "stages/" + st["stage"], area)
        left = 1217
        tx(im, left, 88, f"{i + 1:02d} / 06", 33, MINT, BMONO)
        tx(im, 1835, 88, st["commit"], 31, MUTE, MONO, "rm")
        title = [
            "布局与安装孔",
            "电源与去耦",
            "摄像头总线",
            "存储卡信号",
            "按键与复位",
            "取景屏与调试口",
        ][i]
        tx(im, left, 186, title, 58, WHITE, BOLD)
        tx(im, left + 2, 282, "剩余飞线", 36, SUB, BOLD)
        tx(im, left - 5, 410, str(st["ratlines"]), 162, MINT if i == 5 else AMBER, TITLE)
        tx(
            im,
            left + round(face(162, TITLE).getlength(str(st["ratlines"]))) + 22,
            443,
            "条",
            36,
            SUB,
            BOLD,
        )
        for j, r in enumerate(allst):
            x = left + 8 + j * 117
            if j < 5:
                line(im, x, 551, x + 117, 551, MINT if j < i else LINE, 3)
            dot(im, x, 551, 10 if j == i else 7, MINT if j <= i else GREY)
            if j == i:
                dot(im, x, 551, round(16 + (1 - k) * 10), AMBER, 3)
            tx(
                im,
                x,
                597,
                str(r["ratlines"]) if j <= i else "·",
                26,
                WHITE if j == i else MUTE,
                BMONO,
                "mm",
            )
        line(im, left, 646, 1832, 646)
        if i == 0:
            for j, (k1, k2) in enumerate(
                [("J4", "摄像头母座"), ("J7", "microSD 卡座"), ("J1", "Type-C 电源口")]
            ):
                row(im, left, 705 + j * 85, k1, k2, MINT if j * 0.75 < since else GREY, 602)
                if j * 0.75 + 0.05 < since < (j + 1) * 0.75 + 0.4:
                    focus_rel(
                        im,
                        box,
                        [
                            (0.083, 0.186, 0.205, 0.72),
                            (0.417, 0.008, 0.647, 0.354),
                            (0.637, 0.802, 0.82, 0.918),
                        ][j],
                        out((since - j * 0.75) / 0.23),
                        AMBER,
                        0.04,
                    )
        elif i in (1, 2, 3):
            src = ["", "PCB-power", "PCB-camera", "PCB-storage"][i]
            label = ["", "电源", "DCMI", "SPI2"][i]
            eda(im, src, (1404, 675, 1836, 912), "#000000")
            tx(im, left, 741, label, 34, WHITE, BOLD)
            tx(im, left, 803, "终版走线", 27, MUTE, CN)
        else:
            row(
                im,
                left,
                726,
                "SW3 / SW4" if i == 4 else "J5",
                "录像键与模式键" if i == 4 else "SPI1 取景屏",
                MINT,
                615,
            )
            row(
                im,
                left,
                840,
                "SW2" if i == 4 else "J3",
                "复位" if i == 4 else "SWD 调试",
                MINT,
                615,
            )
        return "PCB   分步布线", "JLCEDA  /  PCB1"
    if name == "drc":
        r = measured["pcb"]
        assert (
            r["drc"]["state"] == "passed"
            and r["strict"]
            and r["ratlines"] == r["drc"]["failedItems"] == r["drc"]["totalCount"] == 0
        )
        window(
            im,
            "PCB-DRC",
            [
                (winrect(429, 99, 835, 445), out((t - 0.1) / 0.21), MINT),
                (winrect(7, 501, 208, 564), out((t - 1.14) / 0.22), AMBER),
            ],
        )
        return "PCB   规则检查", "DRC 0  /  PASS"
    if name == "faces":
        if t < 1.75:
            window(im, "3D-rear", [(winrect(309, 400, 372, 479), out((t - 0.51) / 0.2), AMBER)])
            return "三维预览   背面", "BAT-   /   BAT+"
        strip(im, "从两面核对 J2 的正负极", "3D   /   PCB1", "J2")
        a = eda(im, "3D-top-canvas", (74, 125, 951, 849), "black")
        b = eda(im, "3D-rear-canvas", (969, 125, 1846, 849), "black")
        focus_rel(im, a, (0.828, 0.514, 0.932, 0.638), out((t - 1.86) / 0.23), AMBER)
        focus_rel(im, b, (0.063, 0.502, 0.165, 0.649), out((t - 2.15) / 0.23), AMBER)
        tx(im, 80, 900, "正面", 35, WHITE, BOLD)
        tx(im, 866, 901, "BAT    +    −", 34, AMBER, BOLD, "rm")
        tx(im, 1038, 900, "背面", 35, WHITE, BOLD)
        tx(im, 1840, 901, "BAT    −    +", 34, AMBER, BOLD, "rm")
        return "三维预览   双面", "J2   /   POLARITY"
    raise KeyError(name)


def check_nets(name):
    # Project exports use different pin descriptions. Compare the actual
    # reference-pin IDs, not the descriptions or the ordering of the rows.
    raw = (ROOT / "outputs" / name).read_bytes().decode("utf-8-sig", errors="replace")
    nets = {}
    for s in re.findall(r"^\(\s*\n(.*?)^\)\s*$", raw, re.DOTALL | re.MULTILINE):
        ls = [v.strip() for v in s.splitlines() if v.strip()]
        if ls:
            nets[ls[0]] = sorted(v.split()[0] for v in ls[1:])
    return nets


SCH = check_nets("schematic.net")
PCB = check_nets("pcb.net")
assert SCH == PCB and len(PCB) == 69 and sum(map(len, SCH.values())) == 286, (len(SCH), len(PCB))
with (ROOT / "outputs/manufacturing/Placement.csv").open(encoding="utf-8-sig") as f:
    PNP = {r["Designator"]: r for r in csv.DictReader(f)}
FAB = json.loads((E / "fab.json").read_bytes())
assert FAB["state"] == "PASS" and len(PNP) == FAB["placement"]


@cache(4)
def copper(idx):
    f = ["outer", "gnd", "3v3", "bottom"][idx]
    img = np.array(Image.open(E / ("cu-" + f + ".png")).convert("RGB"))
    h, w = img.shape[:2]
    # A parallel projection of each actual Gerber layer. Vertical pitch is
    # expanded for readability and is not the stackup thickness.
    M = cv2.getPerspectiveTransform(
        np.float32([[0, 0], [w, 0], [w, h], [0, h]]),
        np.float32([[4, 123], [528, 10], [833, 121], [310, 241]]),
    )
    px = cv2.warpPerspective(img, M, (840, 247), flags=cv2.INTER_AREA)
    mask = cv2.warpPerspective(np.full((h, w), 255, np.uint8), M, (840, 247))
    cv2.polylines(
        px,
        [np.array([[4, 123], [528, 10], [833, 121], [310, 241]])],
        True,
        (82, 125, 149),
        2,
        cv2.LINE_AA,
    )
    pic = Image.fromarray(px)
    pic.putalpha(Image.fromarray(mask))
    return pic


def factory(im, name, t, q, frame):
    if name == "nets":
        strip(im, "两份网表逐脚比对", "python -m camcheck nets --pcb outputs/pcb.net", "01")
        for j, (v, label) in enumerate([("76", "器件位号"), ("69", "网络"), ("286", "连接端点")]):
            x = 86 + j * 594
            tx(im, x, 214, v, 101, MINT if j == 2 else WHITE, NUMBER)
            tx(im, x + (200 if j == 2 else 153), 225, label, 36, SUB, BOLD)
        line(im, 82, 318, 1838, 318)
        for x, label in [
            (88, "信号"),
            (434, "原理图   /   schematic.net"),
            (1080, "PCB   /   pcb.net"),
        ]:
            tx(im, x, 368, label, 31, MUTE, BOLD)
        for i, net in enumerate(["PCLK", "LCD_MOSI", "SD_MOSI", "SWDIO", "KEY_REC"]):
            y = 458 + 92 * i
            k = out((t - 0.18 - 0.46 * i) / 0.28)
            if 0 < k < 1 or i == 4 and k == 1:
                bar(im, (75, y - 38, 1840, y + 38), "#143440")
            tx(im, 88, y, net, 38, WHITE, BMONO)
            for x, d in [(434, SCH), (1080, PCB)]:
                tx(im, x, y, "   ".join(d[net]), 36, mix(GREY, SUB, k), MONO, limit=613)
            if k > 0:
                yes(im, 1768, y, round(18 * k), MINT)
            line(im, 82, y + 46, 1838, y + 46, LINE, 1)
        return "网表核验", "PROTEL 2.0"
    if name == "export":
        strip(im, "制造资料", "Gerber.zip    BOM.csv    Placement.csv", "02")
        for i in reversed(range(4)):
            k = ease((t - 0.05) / 0.82)
            y = 124 + round(i * (55 + 108 * k))
            pic = copper(i)
            im.paste(pic, (183, y), pic)
            tx(im, 75, y + 119, ["顶层", "地层", "电源层", "底层"][i], 30, WHITE, BOLD)
            tx(
                im,
                76,
                y + 159,
                ["GTL", "GND", "3V3", "GBL"][i],
                27,
                MINT if i in [0, 3] else AMBER,
                BMONO,
            )
        tx(im, 467, 921, "铜层间距已放大", 25, MUTE, CN)
        x = 1094
        for i, (label, unit, detail) in enumerate(
            [
                ("Gerber.zip", "四层板", f"{FAB['vias']} 个过孔"),
                ("BOM.csv", "物料表", f"{FAB['fitted']} 个装配位号"),
                ("Placement.csv", "贴片坐标", f"{FAB['placement']} 条坐标"),
            ]
        ):
            k = out((t - [0, 1.32, 2.15][i]) / 0.26)
            y = 181 + i * 153
            tx(im, x, y, label, 43, mix(MUTE, MINT, k), BMONO)
            tx(im, 1834, y, unit, 34, WHITE, BOLD, "rm")
            tx(im, x, y + 61, detail, 31, SUB, CN)
            line(im, x, y + 109, 1834, y + 109, LINE)
        for j, (cx, aa) in enumerate(
            [(x, "位号"), (1275, "中心 X"), (1490, "中心 Y"), (1730, "旋转")]
        ):
            tx(im, cx, 654, aa, 26, MUTE, BOLD)
        for i, k1 in enumerate(["U1", "J7", "J1"]):
            r = PNP[k1]
            y = 728 + 70 * i
            for cx, aa in [
                (x, k1),
                (1275, r["Mid X"]),
                (1490, r["Mid Y"]),
                (1730, r["Rotation"] + "°"),
            ]:
                tx(im, cx, y, aa, 30, WHITE if t < 2.25 or k1 != "J1" else AMBER, BMONO)
        return "制造文件", "4 LAYERS"
    if name == "fab":
        strip(im, "R7 的钢网开口", "GERBER   /   TOP PASTE   /   GTP", "03")
        tx(im, 82, 206, "原始导出", 49, WHITE, BOLD)
        tx(im, 884, 208, "2 个开口", 36, AMBER, BOLD, "rm")
        k = ease((t - 1.1) / 0.74)
        tx(im, 1027, 206, "处理后", 49, WHITE, BOLD)
        tx(im, 1836, 208, "0 个开口", 36, MINT, BOLD, "rm")
        a = place(im, E / "stencil-before.png", (82, 278, 940, 794))
        b = place(im, E / "stencil-after.png", (978, 278, 1836, 794))
        for pic, x in [(a, 0.33), (a, 0.541), (b, 0.33), (b, 0.541)]:
            v = out((t - (0.3 if pic == a else 1.36)) / 0.25)
            focus_rel(
                im, pic, (x - 0.019, 0.37, x + 0.14, 0.63), v, AMBER if pic == a else MINT, 0.02, 19
            )
        line(im, 82, 825, 1837, 825, LINE)
        tx(im, 82, 886, "青色区域对应锡膏开口", 32, SUB, BOLD)
        tx(im, 1837, 886, "去掉开口，保留铜焊盘和阻焊开窗", 34, mix(MUTE, MINT, k), BOLD, "rm")
        return "制造文件   局部", "R7   DNP"
    raise KeyError(name)


@cache(1)
def chart_frames():
    # Includes every source frame. Playback in the film is accelerated.
    import os

    video = cv2.VideoCapture(os.path.relpath(E / "SYNTH.AVI"))
    lcd = np.load(E / "rgb565.npz")["frames"]
    outframes = []
    assert video.isOpened() and len(lcd) == 75
    for l in lcd:
        ok, v = video.read()
        assert ok
        outframes.append(
            (
                Image.fromarray(
                    cv2.resize(v[:, :, ::-1], (744, 558), interpolation=cv2.INTER_CUBIC)
                ),
                Image.fromarray(l).resize((880, 440), Image.Resampling.NEAREST),
            )
        )
    assert not video.read()[0]
    video.release()
    return outframes


@cache(1)
def compile_data():
    logs = (E / "build-host.txt").read_text("utf-8")
    rows = re.findall(r"PASS (\S+): SP=(\w+), Reset=(\w+), HEX=BIN (\d+) bytes", logs)
    assert len(rows) == 4
    raw = (ROOT / "outputs/firmware/trail407.hex").read_text().splitlines()[1:4]
    for v in raw:
        assert sum(bytes.fromhex(v[1:])) % 256 == 0
    return rows, raw


FAT = json.loads((E / "readback.json").read_bytes())


def host(im, name, t, q, frame):
    if name == "firmware":
        rows, raw = compile_data()
        strip(im, "交叉编译与字节校验", "Arm GNU Toolchain   /   15.2.1", "01")
        tx(im, 83, 183, "python firmware/build.py", 44, MINT, BMONO)
        tx(im, 1837, 182, "离线构建，未烧录", 32, MUTE, BOLD, "rm")
        for x, val in [
            (86, "构建目标"),
            (670, "复位向量"),
            (1192, "Flash 字节"),
            (1539, "HEX 与 BIN"),
        ]:
            tx(im, x, 293, val, 33, MUTE, BOLD)
        line(im, 82, 344, 1837, 344)
        for i, (label, sptr, reset, n) in enumerate(rows):
            y = 406 + i * 93
            k = out((t - 0.16 - i * 0.42) / 0.22)
            if i == 3 and t > 1.5:
                bar(im, (74, y - 43, 1845, y + 43), "#12303B")
            tx(im, 86, y, label, 45, WHITE, BMONO)
            tx(im, 671, y, reset, 39, SUB, MONO)
            tx(im, 1426, y, f"{int(n):,}", 42, WHITE, BMONO, "rm")
            if k > 0:
                yes(im, 1560, y, round(k * 16), MINT)
                tx(im, 1614, y, "一致", 36, mix(INK, MINT, k), BOLD)
            line(im, 82, y + 45, 1837, y + 45, LINE, 1)
        tx(im, 86, 835, "trail407.hex", 37, AMBER, BMONO)
        tx(im, 86, 891, "固件节选", 26, MUTE, CN)
        for i, r in enumerate(raw):
            tx(
                im,
                615,
                798 + 45 * i,
                r,
                30,
                MINT if i == int(3 * clamp((t - 1.9) / 2.05)) else MUTE,
                MONO,
            )
        return "固件   离线构建", "HEX  =  BIN"
    if name == "chart":
        strip(im, "同一帧在电脑和取景屏上是什么样？", "SYNTH.AVI    /    RGB565", "02")
        z = min(74, round(q * 74))
        a, b = chart_frames()[z]
        tx(im, 83, 187, "AVI 回放", 46, WHITE, BOLD)
        tx(im, 825, 190, "320 × 240", 36, MINT, BMONO, "rm")
        tx(im, 957, 187, "取景画面 · 软件缓冲", 46, WHITE, BOLD)
        tx(im, 1836, 190, "160 × 80", 36, MINT, BMONO, "rm")
        im.paste(a, (83, 254))
        im.paste(b, (957, 313))
        # Indicate the four corners on both images, leaving the pixels visible.
        if t > 3.0:
            k = out((t - 3.0) / 0.41)
            brackets(im, (73, 244, 836, 821), AMBER, 5, round(42 * k))
            brackets(im, (955, 310, 1540, 756), AMBER, 5, round(42 * k))
        tx(im, 957, 810, "图像 104 × 78", 30, SUB, BOLD)
        tx(im, 1835, 810, "右侧为状态栏", 30, SUB, CN, "rm")
        tx(im, 84, 896, f"{z + 1:02d} / 75", 39, MINT, BMONO)
        for i in range(75):
            x = 330 + i * 20
            bar(im, (x, 883, x + 13, 909), MINT if i <= z else LINE)
        return "合成图卡   加速回放", "SOFTWARE TEST"
    if name == "card":
        strip(im, "写满 600 帧，下一帧存在哪？", "FAT16   /   8 MiB   /   SIMULATION", "03")
        # 603 real AVI entries in two files on the simulated card, displayed
        # in accelerated order. No capture rate is implied.
        v = round(600 * clamp(t / 3.30))
        if t >= 4.07:
            v += min(3, 1 + int((t - 4.07) / 0.36))
        tx(im, 81, 252, f"{v:03d}", 148, MINT, TITLE)
        tx(im, 420, 272, "/ 603 帧", 50, WHITE, BOLD)
        tx(im, 1834, 236, "虚拟卡目录", 44, WHITE, BOLD, "rm")
        tx(im, 1834, 303, "使用同一张合成图卡重复写入", 31, SUB, CN, "rm")
        for i in range(600):
            x = 84 + (i % 100) * 13
            y = 435 + int(i / 100) * 28
            bar(im, (x, y, x + 8, y + 19), MINT if i < v else LINE)
        for i in range(3):
            x = 1522 + i * 108
            bar(im, (x, 435, x + 76, 594), AMBER if i + 600 < v else LINE)
            tx(im, x + 38, 515, str(i + 601), 28, INK if i + 600 < v else MUTE, BMONO, "mm")
        line(im, 1443, 397, 1443, 627, LINE)
        tx(im, 86, 384, "第一段   /   600 帧", 33, WHITE, BOLD)
        tx(im, 1517, 384, "第二段   /   3 帧", 33, WHITE, BOLD)
        line(im, 80, 661, 1837, 661)
        for i, fn in enumerate(["TC000001.AVI", "TC000002.AVI"]):
            r = FAT["files"][fn]
            y = 743 + i * 113
            h = 600 if i == 0 else 603
            fg = MINT if not i else AMBER
            tx(im, 85, y, fn, 43, fg, BMONO)
            tx(im, 907, y, f"{r['bytes']:,} B", 38, WHITE, MONO, "rm")
            tx(im, 1072, y, "索引和解码", 34, SUB, BOLD)
            if v >= h:
                tx(im, 1760, y, f"{r['decoded']} / {r['indexed']}", 41, fg, BMONO, "rm")
                yes(im, 1817, y, 17, fg)
            else:
                tx(im, 1832, y, "等待回读", 33, MUTE, CN, "rm")
        return "虚拟卡   加速演示", "FAT16  /  AVI"
    if name == "fault":
        strip(im, "写入中断时的四种提示", "app.c  /  view.c  /  TEST", "04")
        low = t < 2.74
        rows = [
            ("LOW-SYS", "低压", "尝试封尾，等待手动恢复"),
            ("CARD-REMOVED", "拔卡", "停写，末段可能不完整"),
            ("CARD-FULL", "卡满", "保留已有索引"),
            ("SENSOR", "相机超时", "连续三次失败后停止"),
        ]
        for i, (fn, head, detail) in enumerate(rows):
            x = 87 + (i % 2) * 896
            y = 165 + (i // 2) * 391
            act = (i == 0 and low) or (i == 1 and not low)
            col = (AMBER if i == 0 else MINT) if act else MUTE
            place(im, E / ("notice-" + fn + ".png"), (x, y, x + 480, y + 240), nearest=True)
            if act:
                brackets(im, (x - 5, y - 5, x + 484, y + 245), col, 4, 27)
            tx(im, x + 516, y + 67, head, 43, col, BOLD)
            tx(
                im,
                x + 516,
                y + 149,
                ["SYS ≤ 3.30 V", "写入增量 0 次", "剩余空间不足", "3 次超时"][i],
                32,
                WHITE,
                BOLD,
                limit=329,
            )
            tx(im, x, y + 299, detail, 34, WHITE if act else MUTE, BOLD)
            if i < 2:
                line(im, x, y + 351, x + 846, y + 351, LINE)
        return "异常模拟   软件缓冲", "HOST TEST"
    raise KeyError(name)


def assembly(im, name, t, q, frame):
    total = S["end"]["out"] - S["tray"]["in"]
    phase = (frame - S["tray"]["in"]) / (total - 1)
    n = round(265 + 395 * phase)
    if name == "tray":
        # The orange solid is the dimensional test gauge, never a battery.
        motion(im, n, 1212 + round(75 * ease(q)), 475, 1190 - round(16 * ease(q)))
        shutter(im, 111, 110, 28)
        tx(im, 164, 110, "803040  /  托架试装", 35, MINT, BOLD)
        tx(im, 82, 249, "先用量规试装", 67, WHITE, BOLD)
        tx(im, 84, 362, "42 × 31.5 × 9.3 mm", 49, AMBER, HEAD)
        tx(im, 84, 435, "橙色块是尺寸量规", 36, SUB, BOLD)
        ruler(im, 85, 505, 554, out(t / 0.78))
        for i, (label, v) in enumerate(
            [("绝缘隔板", "1.4 mm"), ("焊脚到隔板", "约 1.62 mm"), ("保护板和出线", "待实测")]
        ):
            y = 613 + i * 106
            tx(im, 84, y, label, 35, SUB, BOLD)
            tx(im, 649, y, v, 39, MINT if i < 2 else AMBER, BOLD, "rm")
        tx(im, 1833, 907, "CAD 装配演示", 27, MUTE, CN, "rm")
        return "电池托架   三维渲染", "FIT CHECK"
    motion(im, n, 1287, 475, 1174)
    shutter(im, 112, 115, 29)
    tx(im, 165, 116, "TRAIL 407   /   R1", 40, MINT, HEAD)
    tx(im, 80, 275, "等待首板", 98, WHITE, BOLD)
    tx(im, 85, 399, "尚未打样、烧录或实拍", 40, AMBER, BOLD)
    line(im, 160, 550, 160, 828, LINE, 3)
    for j, (label, start) in enumerate(
        [("断开电池", 1.72), ("限流上电", 4.11), ("自检通过后试拍", 5.12)]
    ):
        tick(im, 160, 554 + 130 * j, label, f"0{j + 1}", t - start)
    tx(im, 1831, 909, "主板与量规装配渲染", 26, MUTE, CN, "rm")
    return "下一步   样机验证", "TRAIL 407   R1"


def paint(frame):
    s = next(i for i in data["scenes"] if i["in"] <= frame < i["out"])
    name = s["name"]
    t = (frame - s["in"]) / FPS
    q = (frame - s["in"]) / max(1, s["out"] - s["in"] - 1)
    im = backdrop(
        "hero" if name in ("inspire", "idea") else "tray" if name in ("tray", "end") else "dark"
    ).copy()
    fn = (
        intro
        if frame < S["tree"]["in"]
        else paper
        if frame < S["size"]["in"]
        else board
        if frame < S["nets"]["in"]
        else factory
        if frame < S["firmware"]["in"]
        else host
        if frame < S["tray"]["in"]
        else assembly
    )
    chapter, tag = fn(im, name, t, q, frame)
    foot(im, frame, chapter, tag)
    return im


def chapter_file():
    cuts = [
        ("inspire", "自制骑行相机"),
        ("tree", "P1 供电与充电保护"),
        ("mcu", "P2 主控引脚"),
        ("periph", "P3 影像与存储"),
        ("size", "PCB 布局与布线"),
        ("drc", "设计规则与正反面"),
        ("nets", "网表和制造资料"),
        ("firmware", "固件构建与取景回放"),
        ("card", "虚拟卡分段和故障模拟"),
        ("tray", "托架试装与样机计划"),
    ]
    lines = [
        ";FFMETADATA1",
        "title=TRAIL 407 | 自制骑行相机",
        "comment=嘉立创 EDA 专业版工程和离线验证，未打样",
    ]
    for i, (k, title) in enumerate(cuts):
        b = S[cuts[i + 1][0]]["in"] if i + 1 < len(cuts) else TOTAL
        lines.extend(
            ["[CHAPTER]", f"TIMEBASE=1/{FPS}", f"START={S[k]['in']}", f"END={b}", f"title={title}"]
        )
    p = B / "chapters.ffmeta"
    p.write_text("\n".join(lines) + "\n", encoding="utf8")
    return p


def render(path, crf=15):
    """Use the same two passes as the delivered MP4, even on a fresh checkout."""
    path = Path(path).resolve()
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="trail407-", dir=path.parent) as folder:
        raw = Path(folder) / "encode.mp4"
        ready = Path(folder) / "publish.mp4"
        encode(raw, crf)
        # Remux without transcoding. This preserves the AAC encoder trim and
        # writes chapter timings and BT.709 tags consistently on FFmpeg 9.
        sp.run(
            [
                FF,
                "-v",
                "error",
                "-i",
                str(raw),
                "-map",
                "0:v:0",
                "-map",
                "0:a:0",
                "-map_chapters",
                "0",
                "-c",
                "copy",
                "-bsf:v",
                "h264_metadata=colour_primaries=1:transfer_characteristics=1:matrix_coefficients=1",
                "-color_primaries",
                "bt709",
                "-color_trc",
                "bt709",
                "-colorspace",
                "bt709",
                "-movflags",
                "+faststart+write_colr",
                str(ready),
            ],
            check=True,
        )
        ready.replace(path)
    print("Saved", path, path.stat().st_size, "bytes")


def encode(path, crf):
    # All long shots are contain-fitted, never resized with "cover".
    if not __debug__:
        raise SystemExit("Run without -O to keep data validation active.")
    if not (B / "mix.wav").is_file():
        raise SystemExit("Run python media/v4/soundtrack.py first.")
    missing = [n for n in range(1, 661) if not fnum(n).is_file()]
    if missing:
        raise SystemExit(f"Missing {len(missing)} 3D frames. See media/v4/README.md.")
    chapter_file()
    cmd = [
        FF,
        "-hide_banner",
        "-v",
        "warning",
        "-y",
        "-f",
        "rawvideo",
        "-pix_fmt",
        "rgb24",
        "-video_size",
        f"{W}x{H}",
        "-framerate",
        str(FPS),
        "-i",
        "pipe:0",
        "-i",
        str(B / "mix.wav"),
        "-f",
        "ffmetadata",
        "-i",
        str(B / "chapters.ffmeta"),
        "-map",
        "0:v:0",
        "-map",
        "1:a:0",
        "-map_metadata",
        "2",
        "-map_chapters",
        "2",
        "-vf",
        "scale=in_range=full:out_range=tv:out_color_matrix=bt709:flags=lanczos+accurate_rnd+full_chroma_int,format=yuv420p",
        "-colorspace",
        "bt709",
        "-color_trc",
        "bt709",
        "-color_primaries",
        "bt709",
        "-color_range",
        "tv",
        "-c:v",
        "libx264",
        "-crf",
        str(crf),
        "-preset",
        "medium",
        "-threads",
        "7",
        "-profile:v",
        "high",
        "-level:v",
        "4.1",
        "-g",
        "60",
        "-keyint_min",
        "10",
        "-maxrate",
        "30M",
        "-bufsize",
        "40M",
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-ar",
        "48000",
        "-b:a",
        "192k",
        "-ac",
        "2",
        "-metadata:s:a:0",
        "language=zho",
        "-metadata:s:v:0",
        "language=zho",
        "-movflags",
        "+faststart",
        str(path),
    ]
    st = time.monotonic()
    with sp.Popen(cmd, stdin=sp.PIPE) as enc:
        try:
            for f in range(TOTAL):
                if f % 90 == 0:
                    print(f"{f}/{TOTAL} frames  {time.monotonic() - st:.2f} s", flush=True)
                buf = paint(f)
                enc.stdin.write(buf.tobytes())
        finally:
            enc.stdin.close()
        if enc.wait():
            raise SystemExit(enc.returncode)
    print("Finished", path, path.stat().st_size, round(time.monotonic() - st, 1), "seconds")


if __name__ == "__main__":
    os.chdir(ROOT)
    B.mkdir(parents=True, exist_ok=True)
    a = argparse.ArgumentParser()
    a.add_argument("--out", type=Path, default=B / "candidate.mp4")
    a.add_argument("--crf", type=int, default=15)
    a.add_argument("--frame", type=int)
    opts = a.parse_args()
    if opts.frame is not None:
        paint(opts.frame).save(B / f"preview-{opts.frame}.png")
    else:
        render(opts.out, opts.crf)
