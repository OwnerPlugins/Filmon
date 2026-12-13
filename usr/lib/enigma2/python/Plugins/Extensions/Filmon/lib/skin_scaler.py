# -*- coding: utf-8 -*-
"""
Hybrid skin engine for Filmon.

Every screen is designed ONCE at 1920x1080 (FHD) in skin/templates/*.xml.
At runtime the template is scaled to the real framebuffer width, so one
file serves HD (1280), FHD (1920), WQHD (2560) and UHD (3840) - and any
odd width in between - without keeping 3-4 hand-made copies in sync.

Template placeholders:
    @PATH@  -> plugin skin folder  (.../Extensions/Filmon/skin)
    @RES@   -> hd | fhd | wqhd | uhd   (picks resolution-specific bitmaps)

Scaled attributes: position, size, font/Font, itemHeight, borderWidth,
cornerRadius, scrollbarWidth, scrollbar*BorderWidth, textOffset, itemSpacing,
shadowOffset, fontSize.  Keywords such as "center", "fill" or "e-20"/"c+10"
are preserved (the numeric offset is scaled).
"""
from __future__ import absolute_import, division

import re

try:
    from enigma import getDesktop
except ImportError:  # unit tests / preview tool outside the box
    getDesktop = None

BASE_WIDTH = 1920.0

_PAIR_ATTRS = ("position", "size", "textOffset", "itemSpacing",
               "shadowOffset")
_INT_ATTRS = ("itemHeight", "borderWidth", "cornerRadius", "scrollbarWidth",
              "scrollbarBorderWidth", "scrollbarSliderBorderWidth",
              "fontSize", "itemWidth")
_FONT_ATTRS = ("font", "Font", "valueFont", "secondfont")

_ATTR_RE = re.compile(r'(\b[A-Za-z]+)="([^"]*)"')
_TOKEN_RE = re.compile(r"^([a-zA-Z]*)([+-]?)(\d+(?:\.\d+)?)$")


def desktop_width():
    if getDesktop is None:
        return int(BASE_WIDTH)
    try:
        return getDesktop(0).size().width()
    except Exception:
        return int(BASE_WIDTH)


def resolution_tag(width):
    if width >= 3840:
        return "uhd"
    if width >= 2560:
        return "wqhd"
    if width >= 1920:
        return "fhd"
    return "hd"


class SkinScaler(object):

    def __init__(self, width=None):
        self.width = width or desktop_width()
        self.factor = self.width / BASE_WIDTH
        self.tag = resolution_tag(self.width)

    # numbers -----------------------------------------------------------
    def px(self, value):
        """Scale one FHD pixel value; never collapse a non-zero to 0."""
        scaled = int(round(float(value) * self.factor))
        if value and not scaled:
            return 1 if value > 0 else -1
        return scaled

    def pos(self, x, y):
        return (self.px(x), self.px(y))

    def font(self, size):
        return max(10, self.px(size))

    # attribute helpers ---------------------------------------------------
    def _token(self, tok):
        tok = tok.strip()
        m = _TOKEN_RE.match(tok)
        if not m:
            return tok  # center, fill, bottom ...
        prefix, sign, num = m.groups()
        val = self.px(float(num))
        return "%s%s%d" % (prefix, sign, val)

    def _pair(self, value):
        return ",".join(self._token(t) for t in value.split(","))

    def _font(self, value):
        if ";" not in value:
            return value
        name, size = value.split(";", 1)
        try:
            return "%s;%d" % (name.strip(), self.font(float(size)))
        except ValueError:
            return value

    def _attr(self, match):
        key, value = match.group(1), match.group(2)
        if key in _PAIR_ATTRS:
            value = self._pair(value)
        elif key in _INT_ATTRS:
            try:
                value = str(self.px(float(value)))
            except ValueError:
                pass
        elif key in _FONT_ATTRS:
            value = self._font(value)
        return '%s="%s"' % (key, value)

    # public --------------------------------------------------------------
    def scale_xml(self, xml, skin_path=""):
        xml = xml.replace("@PATH@", skin_path).replace("@RES@", self.tag)
        if self.factor == 1.0:
            return xml
        return _ATTR_RE.sub(self._attr, xml)

    def load(self, template_file, skin_path):
        import io
        with io.open(template_file, "r", encoding="utf-8") as f:
            return self.scale_xml(f.read(), skin_path)


# module-level singleton, created on first use
_scaler = None


def get_scaler():
    global _scaler
    if _scaler is None:
        _scaler = SkinScaler()
    return _scaler
