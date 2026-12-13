#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Filmon - skin asset generator (dev tool, NOT shipped in the ipk).

Draws every bitmap of the hybrid skin for each supported resolution so that
nothing is upscaled/blurred on the box:

    hd   1280x720   (x 2/3)
    fhd  1920x1080  (x 1, design base)
    wqhd 2560x1440  (x 4/3)
    uhd  3840x2160  (x 2)

Usage:  pip install cairocffi && python3 tools/make_skin_assets.py
The layout numbers below MUST match skin/templates/*.xml (FHD base).
"""
import math
import os
import sys

import cairocffi as cairo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(
    ROOT, "usr/lib/enigma2/python/Plugins/Extensions/Filmon/skin/images")

RESOLUTIONS = {"hd": 2.0 / 3.0, "fhd": 1.0, "wqhd": 4.0 / 3.0, "uhd": 2.0}

# palette (RGB 0..1)
BG_TOP = (0.039, 0.063, 0.110)      # #0a101c
BG_BOTTOM = (0.020, 0.027, 0.047)   # #05070c
ACCENT = (0.153, 0.584, 1.000)      # #2795ff
ACCENT_2 = (0.000, 0.851, 0.745)    # #00d9be
PANEL = (1, 1, 1, 0.045)
PANEL_BORDER = (1, 1, 1, 0.09)
TEXT_DIM = (0.62, 0.68, 0.78)
KEY_RED = (0.898, 0.224, 0.208)

# FHD layout (keep in sync with templates)
LIST_PANEL = (50, 185, 1140, 775)
SIDE_PANEL = (1220, 185, 650, 775)
POSTER_BOX = (1250, 215, 590, 443)
SIDE_DIVIDER_Y = 680
HEADER_H = 100
FOOTER_Y = 990
SEL_SIZE = (1110, 60)
ICON = 40
INFO_PANEL = (50, 185, 1140, 775)
INFO_SIDE = (1220, 185, 650, 775)


def rounded(ctx, x, y, w, h, r):
    r = min(r, w / 2.0, h / 2.0)
    ctx.new_sub_path()
    ctx.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    ctx.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    ctx.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    ctx.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    ctx.close_path()


def surface(w, h):
    s = cairo.ImageSurface(cairo.FORMAT_ARGB32, int(round(w)), int(round(h)))
    ctx = cairo.Context(s)
    ctx.set_antialias(cairo.ANTIALIAS_BEST)
    return s, ctx


def panel(ctx, rect, radius=18):
    x, y, w, h = rect
    rounded(ctx, x, y, w, h, radius)
    ctx.set_source_rgba(*PANEL)
    ctx.fill_preserve()
    ctx.set_source_rgba(*PANEL_BORDER)
    ctx.set_line_width(1.5)
    ctx.stroke()


def chip(ctx, x, y, label, color=None, width=None):
    """Remote-control key hint: coloured pill or outlined text chip."""
    h = 40
    ctx.select_font_face("DejaVu Sans", cairo.FONT_SLANT_NORMAL,
                         cairo.FONT_WEIGHT_BOLD)
    ctx.set_font_size(19)
    # text_extents -> (x_bearing, y_bearing, width, height, x_adv, y_adv)
    xb, yb, tw, th, xa, _ya = ctx.text_extents(label) if label else (0,) * 6
    w = width or (xa + 30)
    rounded(ctx, x, y, w, h, 10)
    if color:
        ctx.set_source_rgb(*color)
        ctx.fill()
    else:
        ctx.set_source_rgba(1, 1, 1, 0.10)
        ctx.fill_preserve()
        ctx.set_source_rgba(1, 1, 1, 0.35)
        ctx.set_line_width(1.5)
        ctx.stroke()
    if label:
        ctx.set_source_rgb(1, 1, 1)
        ctx.move_to(x + (w - xa) / 2.0, y + h / 2.0 - yb - th / 2.0)
        ctx.show_text(label)
    return w


def draw_background(ctx, kind):
    W, H = 1920, 1080
    # base vertical gradient
    g = cairo.LinearGradient(0, 0, 0, H)
    g.add_color_stop_rgb(0, *BG_TOP)
    g.add_color_stop_rgb(1, *BG_BOTTOM)
    ctx.set_source(g)
    ctx.paint()
    # two soft colour glows
    for cx, cy, rad, col, a in ((1650, 80, 900, ACCENT, 0.20),
                                (120, 1080, 800, ACCENT_2, 0.09)):
        rg = cairo.RadialGradient(cx, cy, 0, cx, cy, rad)
        rg.add_color_stop_rgba(0, col[0], col[1], col[2], a)
        rg.add_color_stop_rgba(1, col[0], col[1], col[2], 0)
        ctx.set_source(rg)
        ctx.paint()
    # header strip + accent line
    ctx.rectangle(0, 0, W, HEADER_H)
    ctx.set_source_rgba(0, 0, 0, 0.30)
    ctx.fill()
    lg = cairo.LinearGradient(0, 0, W, 0)
    lg.add_color_stop_rgba(0, ACCENT[0], ACCENT[1], ACCENT[2], 0.0)
    lg.add_color_stop_rgba(0.15, ACCENT[0], ACCENT[1], ACCENT[2], 1.0)
    lg.add_color_stop_rgba(0.85, ACCENT_2[0], ACCENT_2[1], ACCENT_2[2], 1.0)
    lg.add_color_stop_rgba(1, ACCENT_2[0], ACCENT_2[1], ACCENT_2[2], 0.0)
    ctx.rectangle(0, HEADER_H - 3, W, 3)
    ctx.set_source(lg)
    ctx.fill()
    # header logo mark: play triangle in a rounded square
    rounded(ctx, 50, 26, 48, 48, 12)
    sq = cairo.LinearGradient(50, 26, 98, 74)
    sq.add_color_stop_rgb(0, *ACCENT)
    sq.add_color_stop_rgb(1, *ACCENT_2)
    ctx.set_source(sq)
    ctx.fill()
    ctx.move_to(67, 38)
    ctx.line_to(85, 50)
    ctx.line_to(67, 62)
    ctx.close_path()
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill()

    if kind == "main":
        panel(ctx, LIST_PANEL)
        panel(ctx, SIDE_PANEL)
        # poster frame
        x, y, w, h = POSTER_BOX
        rounded(ctx, x - 6, y - 6, w + 12, h + 12, 14)
        ctx.set_source_rgba(0, 0, 0, 0.35)
        ctx.fill()
        ctx.rectangle(SIDE_PANEL[0] + 30, SIDE_DIVIDER_Y,
                      SIDE_PANEL[2] - 60, 1.5)
        ctx.set_source_rgba(1, 1, 1, 0.12)
        ctx.fill()
    else:  # info
        panel(ctx, INFO_PANEL)
        panel(ctx, INFO_SIDE)

    # footer
    ctx.rectangle(0, FOOTER_Y - 15, W, 1.5)
    ctx.set_source_rgba(1, 1, 1, 0.08)
    ctx.fill()
    if kind == "main":
        chip(ctx, 60, 1002, "", KEY_RED, width=40)
        chip(ctx, 330, 1002, "MENU")
        chip(ctx, 620, 1002, "INFO")
    else:
        chip(ctx, 60, 1002, "OK")
        chip(ctx, 300, 1002, "▲ ▼")


def draw_selection(ctx):
    w, h = SEL_SIZE
    rounded(ctx, 1, 2, w - 2, h - 4, 12)
    g = cairo.LinearGradient(0, 0, w, 0)
    g.add_color_stop_rgba(0, ACCENT[0], ACCENT[1], ACCENT[2], 0.95)
    g.add_color_stop_rgba(1, ACCENT_2[0], ACCENT_2[1], ACCENT_2[2], 0.55)
    ctx.set_source(g)
    ctx.fill()
    # left marker
    rounded(ctx, 1, 2, 6, h - 4, 3)
    ctx.set_source_rgb(1, 1, 1)
    ctx.fill()


def draw_icon(ctx, kind):
    """Small list glyph: tv (channel) or folder-ish stack (group)."""
    s = ICON
    ctx.set_line_width(3)
    ctx.set_line_join(cairo.LINE_JOIN_ROUND)
    ctx.set_line_cap(cairo.LINE_CAP_ROUND)
    if kind == "channel":
        rounded(ctx, 3, 6, s - 6, s - 16, 5)
        ctx.set_source_rgba(1, 1, 1, 0.9)
        ctx.stroke()
        ctx.move_to(s * 0.35, s - 4)
        ctx.line_to(s * 0.65, s - 4)
        ctx.stroke()
        ctx.move_to(s * 0.43, s * 0.32)
        ctx.line_to(s * 0.62, s * 0.45)
        ctx.line_to(s * 0.43, s * 0.58)
        ctx.close_path()
        ctx.set_source_rgb(*ACCENT_2)
        ctx.fill()
    else:
        for i, a in enumerate((0.35, 0.6, 0.95)):
            off = (2 - i) * 6
            rounded(ctx, 3 + off, 3 + (i * 7), s - 6 - off * 2, s - 22, 5)
            ctx.set_source_rgba(1, 1, 1, a)
            if i == 2:
                ctx.fill()
            else:
                ctx.stroke()
        ctx.move_to(s * 0.44, s * 0.55)
        ctx.line_to(s * 0.60, s * 0.66)
        ctx.line_to(s * 0.44, s * 0.77)
        ctx.close_path()
        ctx.set_source_rgb(*BG_TOP)
        ctx.fill()


def draw_noposter(ctx):
    w, h = POSTER_BOX[2], POSTER_BOX[3]
    rounded(ctx, 0, 0, w, h, 12)
    g = cairo.LinearGradient(0, 0, w, h)
    g.add_color_stop_rgb(0, 0.09, 0.13, 0.22)
    g.add_color_stop_rgb(1, 0.05, 0.07, 0.12)
    ctx.set_source(g)
    ctx.fill()
    cx, cy = w / 2.0, h / 2.0
    ctx.arc(cx, cy, 70, 0, 2 * math.pi)
    ctx.set_source_rgba(1, 1, 1, 0.08)
    ctx.fill()
    ctx.move_to(cx - 22, cy - 34)
    ctx.line_to(cx + 36, cy)
    ctx.line_to(cx - 22, cy + 34)
    ctx.close_path()
    ctx.set_source_rgba(1, 1, 1, 0.45)
    ctx.fill()


def render(path, w, h, scale, painter, *args):
    s, ctx = surface(w * scale, h * scale)
    ctx.scale(scale, scale)
    painter(ctx, *args)
    s.write_to_png(path)


def main():
    os.makedirs(OUT, exist_ok=True)
    for tag, k in RESOLUTIONS.items():
        render(os.path.join(OUT, "bg_main_%s.png" % tag), 1920, 1080, k,
               draw_background, "main")
        render(os.path.join(OUT, "bg_info_%s.png" % tag), 1920, 1080, k,
               draw_background, "info")
        render(os.path.join(OUT, "sel_%s.png" % tag), SEL_SIZE[0],
               SEL_SIZE[1], k, draw_selection)
        render(os.path.join(OUT, "ico_channel_%s.png" % tag), ICON, ICON, k,
               draw_icon, "channel")
        render(os.path.join(OUT, "ico_group_%s.png" % tag), ICON, ICON, k,
               draw_icon, "group")
        render(os.path.join(OUT, "noposter_%s.png" % tag), POSTER_BOX[2],
               POSTER_BOX[3], k, draw_noposter)
    print("assets written to", OUT)
    return 0


if __name__ == "__main__":
    sys.exit(main())
