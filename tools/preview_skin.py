#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Offline preview of the Filmon hybrid skins (dev tool, NOT shipped).

Scales each template with the real lib/skin_scaler.py and paints an
approximation with Pillow, so layout can be checked for every resolution
without a receiver:

    python3 tools/preview_skin.py            -> previews/<screen>_<res>.png
"""
import importlib.util
import os
import re
import xml.etree.ElementTree as ET

from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PLUG = os.path.join(ROOT, "usr/lib/enigma2/python/Plugins/Extensions/Filmon")
SKIN = os.path.join(PLUG, "skin")
OUT = os.path.join(ROOT, "previews")
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"

spec = importlib.util.spec_from_file_location(
    "skin_scaler", os.path.join(PLUG, "lib", "skin_scaler.py"))
skin_scaler = importlib.util.module_from_spec(spec)
spec.loader.exec_module(skin_scaler)

WIDTHS = {"hd": 1280, "fhd": 1920, "wqhd": 2560, "uhd": 3840}

SAMPLE = {
    "main": {
        "title": "Filmon Player",
        "name": "News  ›  Euronews",
        "status": "Channel 3 / 24",
        "text": "Euronews is a pan-European news channel covering world "
                "news, business, sport and culture 24 hours a day.",
        "key_red": "Exit", "key_menu": "Settings", "key_info": "Info",
        "version": "v2.7  ·  by Lululla",
        "rows": ["BBC World News", "CNN International", "Euronews",
                 "France 24", "Al Jazeera English", "Sky News",
                 "DW English", "NHK World", "Bloomberg TV", "RT News",
                 "CGTN", "TRT World"],
        "sel": 2, "icon": "channel",
    },
    "info": {
        "title": "WELCOME TO FILMON PLUGIN BY LULULLA",
        "text": "Filmon Plugin  v2.7\nCreated by: Lululla\n"
                "License: GPL-3.0-or-later\n\nFeatures:\n"
                " • Browse Filmon groups and live channels\n"
                " • HLS playback with quality selection\n"
                " • Token auto-refresh and automatic recovery\n"
                " • Hybrid skin for HD / FHD / WQHD / UHD\n\n"
                "Keys in the browser:\n OK = open group / play channel\n"
                " EXIT = back   RED = quit   MENU = settings",
        "key_ok": "Close", "key_scroll": "Scroll",
    },
    "quality": {
        "title": "Select stream quality",
        "rows": ["SD (low)", "HD (high)", "Fallback (low)"], "sel": 1,
        "icon": "channel", "key_red": "Cancel", "key_green": "Play",
    },
}


def color(value, default=(255, 255, 255, 255)):
    if not value or not value.startswith("#"):
        named = {"red": (229, 57, 53, 255), "white": (255, 255, 255, 255)}
        return named.get(value, default)
    v = value[1:].rjust(8, "0")
    a, r, g, b = (int(v[i:i + 2], 16) for i in (0, 2, 4, 6))
    return (r, g, b, 255 - a)


def pair(value, parent=None, size=None):
    out = []
    for i, tok in enumerate(value.split(",")):
        tok = tok.strip()
        if tok == "center" and parent and size:
            out.append((parent[i] - size[i]) // 2)
        else:
            out.append(int(re.sub(r"[^\d-]", "", tok) or 0))
    return tuple(out)


def font(spec_):
    size = int(spec_.split(";")[1]) if spec_ and ";" in spec_ else 20
    return ImageFont.truetype(FONT, size)


def wrap(draw, text, fnt, width):
    lines = []
    for para in text.split("\n"):
        line = ""
        for word in para.split(" "):
            test = (line + " " + word).strip()
            if draw.textlength(test, font=fnt) <= width:
                line = test
            else:
                lines.append(line)
                line = word
        lines.append(line)
    return lines


def text_box(draw, el, text, pos, size):
    fnt = font(el.get("font"))
    col = color(el.get("foregroundColor"))
    lines = wrap(draw, text, fnt, size[0])
    lh = int(fnt.size * 1.25)
    if el.get("valign") == "center":
        y = pos[1] + (size[1] - lh * len(lines)) // 2
    else:
        y = pos[1]
    for ln in lines:
        if y + lh > pos[1] + size[1] + lh * 0.3:
            break
        w = draw.textlength(ln, font=fnt)
        x = pos[0]
        if el.get("halign") == "right":
            x = pos[0] + size[0] - w
        elif el.get("halign") == "center":
            x = pos[0] + (size[0] - w) / 2
        draw.text((x, y + (lh - fnt.size) // 2 - 2), ln, font=fnt, fill=col)
        y += lh


def render(screen, tag):
    sc = skin_scaler.SkinScaler(WIDTHS[tag])
    xml = sc.load(os.path.join(SKIN, "templates", screen + ".xml"), SKIN)
    root = ET.fromstring(xml)
    W, H = WIDTHS[tag], WIDTHS[tag] * 9 // 16
    canvas = Image.new("RGBA", (W, H), (30, 30, 30, 255))
    ssize = pair(root.get("size"))
    spos = pair(root.get("position"), (W, H), ssize)
    scr = Image.new("RGBA", ssize, color(root.get("backgroundColor")))
    d = ImageDraw.Draw(scr)
    data = SAMPLE[screen]

    for el in sorted(root, key=lambda e: int(e.get("zPosition", 0))):
        pos, size = pair(el.get("position")), pair(el.get("size"))
        if el.tag == "ePixmap":
            im = Image.open(el.get("pixmap")).convert("RGBA").resize(size)
            scr.alpha_composite(im, pos)
        elif el.tag == "eLabel":
            d.rectangle([pos, (pos[0] + size[0] - 1, pos[1] + size[1] - 1)],
                        fill=color(el.get("backgroundColor")))
        elif el.get("source") == "global.CurrentTime":
            conv = el.find("convert").text
            text_box(d, el, "21:45" if conv == "Default"
                     else "Sunday 13 December 2026", pos, size)
        elif el.get("name") in ("menulist", "config"):
            ih = int(el.get("itemHeight"))
            sel = Image.open(el.get("selectionPixmap")).convert("RGBA")
            ico = Image.open(os.path.join(
                SKIN, "images", "ico_%s_%s.png" % (data["icon"], tag)))
            fnt = ImageFont.truetype(FONT, max(10, sc.px(32)))
            for i, row in enumerate(data["rows"]):
                y = pos[1] + i * ih
                if y + ih > pos[1] + size[1]:
                    break
                if i == data["sel"]:
                    scr.alpha_composite(
                        sel.crop((0, 0, min(sel.width, size[0]), sel.height)), (pos[0], y))
                scr.alpha_composite(ico.convert(
                    "RGBA"), (pos[0] + sc.px(18), y + (ih - ico.height) // 2))
                d.text((pos[0] + sc.px(76), y + (ih - fnt.size) // 2 - 2), row,
                       font=fnt, fill=(255, 255, 255, 255) if i == data["sel"]
                       else (230, 236, 245, 255))
        elif el.get("name") == "poster":
            p = os.path.join(
                SKIN,
                "images",
                "noposter_%s.png" %
                tag) if screen == "main" else os.path.join(
                SKIN,
                "info",
                "FilmOn-Icon.png")
            im = Image.open(p).convert("RGBA")
            im.thumbnail(size)
            scr.alpha_composite(im, (pos[0] + (size[0] - im.width) // 2,
                                     pos[1] + (size[1] - im.height) // 2))
        elif el.get("name") in data:
            text_box(d, el, data[el.get("name")], pos, size)

    canvas.alpha_composite(scr, spos)
    os.makedirs(OUT, exist_ok=True)
    out = os.path.join(OUT, "%s_%s.png" % (screen, tag))
    canvas.convert("RGB").save(out)
    return out


if __name__ == "__main__":
    for s in SAMPLE:
        for t in WIDTHS:
            print(render(s, t))
