#!/usr/bin/python
# -*- coding: utf-8 -*-
"""
#########################################################
#                                                       #
#  Filmon Plugin                                        #
#  Created by Lululla                                   #
#  License: GPL-3.0-or-later                            #
#  https://www.gnu.org/licenses/gpl-3.0.html            #
#                                                       #
#  Features:                                            #
#    - Browse Filmon groups and live channels           #
#    - HLS playback with quality selection              #
#    - Token auto-refresh and automatic recovery        #
#    - Hybrid skin: HD / FHD / WQHD / UHD               #
#    - Non-blocking network I/O                         #
#                                                       #
#  Credits:                                             #
#    - Original development by Lululla                  #
#                                                       #
#  Usage of this code without proper attribution        #
#  is strictly prohibited.                              #
#  For modifications and redistribution,                #
#  please maintain this credit header.                  #
#########################################################
"""
from __future__ import absolute_import, print_function

import hashlib
import random
import threading
import time
from glob import glob
from json import dumps as json_dumps, loads as json_loads
from os import makedirs, remove
from os.path import exists, getsize, join
from re import DOTALL, IGNORECASE, compile as re_compile, search, sub

import six
from six.moves.urllib.error import HTTPError
from six.moves.urllib.request import Request, urlopen
from twisted.internet.threads import deferToThread

from enigma import (
    RT_HALIGN_LEFT,
    RT_VALIGN_CENTER,
    eListboxPythonMultiContent,
    ePicLoad,
    eServiceReference,
    eTimer,
    gFont,
    iPlayableService,
    loadPNG,
)

try:
    from Components.AVSwitch import AVSwitch
except ImportError:
    from Components.AVSwitch import eAVControl as AVSwitch
from Components.ActionMap import ActionMap
from Components.config import (
    ConfigInteger,
    ConfigSubsection,
    ConfigYesNo,
    config,
)
from Components.Label import Label
from Components.MenuList import MenuList
from Components.MultiContent import MultiContentEntryText
from Components.Pixmap import Pixmap
from Components.ScrollLabel import ScrollLabel
from Components.ServiceEventTracker import InfoBarBase, ServiceEventTracker

try:
    from Components.MultiContent import (
        MultiContentEntryPixmapAlphaBlend as MultiContentEntryPixmap,
    )
except ImportError:
    from Components.MultiContent import (
        MultiContentEntryPixmapAlphaTest as MultiContentEntryPixmap,
    )

from Screens.InfoBarGenerics import (
    InfoBarAudioSelection,
    InfoBarMenu,
    InfoBarNotifications,
    InfoBarSeek,
    InfoBarSubtitleSupport,
)
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Screens.Setup import Setup
from Tools.Directories import SCOPE_PLUGINS, resolveFilename

from . import _, __version__
from .updater import UpdateNotifier
from .google_translate import trans
from .lib import Utils
from .lib.html_conv import html_unescape
from .lib.skin_scaler import get_scaler

__author__ = "Lululla"

# ---------------------------------------------------------------------------
# constants
# ---------------------------------------------------------------------------
PLUGIN_PATH = resolveFilename(SCOPE_PLUGINS, "Extensions/Filmon")
SKIN_PATH = join(PLUGIN_PATH, "skin")
TEMPLATES = join(SKIN_PATH, "templates")
CACHE_DIR = "/tmp/filmon"
DEBUG_GROUPS = "/tmp/filmon_groups_debug.html"

TITLE_PLUG = "Filmon Player"
DESC_PLUGIN = "..:: Live Filmon by Lululla %s ::.." % __version__

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/134.0.0.0 Safari/537.36"
)
API_BASE = "https://eu-api.filmon.com/api"
API_TV = "https://api.filmon.com/tv/api"
APP_ID = "filmontv-plus"
APP_SECRET = "x2h0pgqq"
LOGO_URL = "https://static.filmon.com/assets/channels/%s/big_logo.png"
GROUPS_URL = "http://www.filmon.com/group"
INIT_URL = (
    "http://www.filmon.com/tv/api/init?app_android_device_model=GT-N7000"
    "&app_android_test=false&app_version=2.0.90"
    "&app_android_device_tablet=true"
    "&app_android_device_manufacturer=SAMSUNG&app_secret=wis9Ohmu7i"
    "&app_id=android-native&app_android_api_version=10%20HTTP/1.1"
    "&channelProvider=ipad&supported_streaming_protocol=livehttp"
)

SERVICE_TYPE = "4097"
LEVEL_GROUPS = "groups"
LEVEL_CHANNELS = "channels"

scaler = get_scaler()
aspect_manager = Utils.AspectManager()

# ---------------------------------------------------------------------------
# configuration
# ---------------------------------------------------------------------------
config.plugins.filmon = ConfigSubsection()
config.plugins.filmon.token_refresh = ConfigYesNo(default=True)
config.plugins.filmon.token_refresh_interval = ConfigInteger(
    default=45, limits=(30, 300))
config.plugins.filmon.translate_desc = ConfigYesNo(default=True)


# ---------------------------------------------------------------------------
# small helpers
# ---------------------------------------------------------------------------
def load_skin(template):
    """Return the hybrid template scaled to the current framebuffer."""
    return scaler.load(join(TEMPLATES, template), SKIN_PATH)


def image(name):
    """Resolution specific bitmap: images/<name>_<hd|fhd|wqhd|uhd>.png"""
    return join(SKIN_PATH, "images", "%s_%s.png" % (name, scaler.tag))


def make_timer(callback):
    """eTimer that works on both OE-A (timeout.connect) and DreamOS."""
    timer = eTimer()
    try:
        timer._conn = timer.timeout.connect(callback)
    except AttributeError:
        timer.callback.append(callback)
    return timer


def ensure_cache():
    if not exists(CACHE_DIR):
        try:
            makedirs(CACHE_DIR)
        except OSError as e:
            print("[Filmon] cannot create cache dir:", e)


def clear_cache():
    """Delete only files created by this plugin."""
    for f in glob(join(CACHE_DIR, "*")):
        try:
            remove(f)
        except OSError:
            pass


def service_ref(url, name):
    if not url.startswith("http"):
        url = "http://" + url
    ref = "%s:0:1:0:0:0:0:0:0:0:%s" % (
        SERVICE_TYPE, url.replace(":", "%3a").replace(" ", "%20"))
    sref = eServiceReference(ref)
    sref.setName(name)
    return sref


def returnIMDB(session, text_clear):
    """Open TMDB / tmdb / IMDb if installed, otherwise a plain info box."""
    text = html_unescape(text_clear)
    for flag, module, opener in (
            (Utils.is_TMDB, Utils.TMDB,
             lambda m: session.open(m.tmdbScreen, text, 0)),
            (Utils.is_tmdb, Utils.tmdb,
             lambda m: session.open(m.tmdbScreen, text, 0)),
            (Utils.is_imdb, Utils.imdb,
             lambda m: m(session, text))):
        if flag and module:
            try:
                opener(module)
                return True
            except Exception as e:
                print("[Filmon] info plugin error:", e)
    session.open(MessageBox, text, MessageBox.TYPE_INFO)
    return True


# ---------------------------------------------------------------------------
# Filmon API (all methods are blocking: call them through deferToThread)
# ---------------------------------------------------------------------------
class FilmonAPI(object):
    """Filmon data access.

    Primary: the JSON API used by the current Filmon apps (and Streamlink):
    POST https://api.filmon.com/tv/api/{init,channels,channel/<id>}.
    The channel list already carries each channel's group, so the group
    menu is built from it - the old www.filmon.com/group page now
    redirects to /v2/group with a different layout.
    Fallbacks: legacy GET API on eu-api.filmon.com and the HTML page.
    All methods block: call them through deferToThread.
    """
    SESSION_TTL = 240     # seconds
    CHANNELS_TTL = 900    # seconds

    _group_re = re_compile(
        r'class="group-item".*?a href="(.*?)".*?logo" src="(.*?)"'
        r'.*?title="(.*?)"', DOTALL)
    _item_re = re_compile(
        r'class=["\'][^"\']*\bgroup-item\b[^"\']*["\'](.*?)'
        r'(?=class=["\'][^"\']*\bgroup-item\b|</ul>|$)', DOTALL)

    def __init__(self):
        self._session = None
        self._session_ts = 0
        self._lock = threading.Lock()
        self._channels = []
        self._channels_ts = 0
        self._by_group = {}

    # -- transport --------------------------------------------------------
    @staticmethod
    def fetch(url, timeout=15, ajax=True, data=None):
        """GET (or POST json when data is given). ajax=False makes the
        request look like a browser page load."""
        headers = {"User-Agent": USER_AGENT,
                   "Referer": "https://www.filmon.com/"}
        body = None
        if data is not None:
            body = six.ensure_binary(json_dumps(data))
            headers["Content-Type"] = "application/json"
            headers["Accept"] = "application/json"
        elif ajax:
            headers["X-Requested-With"] = "XMLHttpRequest"
        else:
            headers["Accept"] = ("text/html,application/xhtml+xml,"
                                 "application/xml;q=0.9,*/*;q=0.8")
            headers["Accept-Language"] = "en-US,en;q=0.8"
        req = Request(url, data=body, headers=headers)
        return urlopen(req, timeout=timeout).read()

    def get_json(self, url, timeout=15, data=None):
        return json_loads(six.ensure_str(
            self.fetch(url, timeout, data=data)))

    # -- session ----------------------------------------------------------
    def session_key(self, force=False):
        with self._lock:
            fresh = time.time() - self._session_ts < self.SESSION_TTL
            if self._session and fresh and not force:
                return self._session
            key = None
            try:
                key = self.get_json(API_TV + "/init", data={
                    "app_id": APP_ID, "app_secret": APP_SECRET,
                    "session_key": None}).get("session_key")
            except Exception as e:
                print("[Filmon] init (api.filmon.com) error:", e)
            if not key:
                try:
                    key = self.get_json(INIT_URL).get("session_key")
                except Exception as e:
                    print("[Filmon] init (legacy) error:", e)
            self._session = str(key) if key else None
            self._session_ts = time.time()
            print("[Filmon] new session:", self._session)
            return self._session

    def _call(self, path, legacy=None):
        """POST api.filmon.com/tv/api/<path>, then the legacy GET url
        (legacy is a template with %s for the session key). On 401/403
        the session is renewed once and everything is retried."""
        last = IOError("no Filmon session")
        for attempt in (0, 1):
            key = self.session_key(force=bool(attempt))
            if not key:
                break
            tries = [(API_TV + "/" + path, {"session_key": key})]
            if legacy:
                tries.append((legacy % key, None))
            for url, data in tries:
                try:
                    return self.get_json(url, data=data)
                except Exception as e:
                    print("[Filmon] %s -> %s" % (url.split("?")[0], e))
                    last = e
            if not (isinstance(last, HTTPError) and
                    last.code in (401, 403)):
                break
        raise last

    # -- catalogue --------------------------------------------------------
    @staticmethod
    def _channel_item(ch):
        cid = str(ch.get("id", ""))
        group = ch.get("group") or ""
        if isinstance(group, dict):
            group = group.get("title") or group.get("group") or ""
        img = (ch.get("big_logo") or ch.get("logo") or
               ch.get("extra_big_logo") or LOGO_URL % cid)
        return {
            "id": cid,
            "name": html_unescape(ch.get("title", "") or "").strip(),
            "img": img.replace("\\", ""),
            "desc": ch.get("description", "") or "",
            "group": html_unescape(str(group)).strip() or "Other",
        }

    def channels(self):
        if self._channels and \
                time.time() - self._channels_ts < self.CHANNELS_TTL:
            return self._channels
        data = self._call(
            "channels",
            legacy="http://www.filmon.com/tv/api/channels?session_key=%s")
        if isinstance(data, dict):
            data = data.get("channels") or data.get("data") or []
        out = [self._channel_item(c) for c in data or []
               if isinstance(c, dict) and c.get("id")]
        out = [c for c in out if c["name"]]
        if out:
            self._channels, self._channels_ts = out, time.time()
            by_group = {}
            for c in out:
                by_group.setdefault(c["group"], []).append(c)
            self._by_group = by_group
        print("[Filmon] channels from API:", len(out))
        return out

    def groups(self):
        """Groups built from the channel list; old page/API as fallback."""
        try:
            chans = self.channels()
        except Exception as e:
            print("[Filmon] channel list error:", e)
            chans = []
        if chans:
            order = []
            for c in chans:
                if c["group"] not in order:
                    order.append(c["group"])
            return [{"id": "g:" + g, "name": g,
                     "img": self._by_group[g][0]["img"],
                     "desc": _("Channels: %d") % len(self._by_group[g])}
                    for g in order]
        return self._legacy_groups()

    def _legacy_groups(self):
        html = ""
        try:
            html = six.ensure_str(self.fetch(GROUPS_URL, ajax=False),
                                  errors="ignore")
        except Exception as e:
            print("[Filmon] group page error:", e)
        out = self._parse_groups(html)
        if not out:
            print("[Filmon] no groups in HTML (%d bytes), dump: %s"
                  % (len(html), DEBUG_GROUPS))
            try:
                with open(DEBUG_GROUPS, "w") as f:
                    f.write(html)
            except Exception:
                pass
            out = self._api_groups()
        print("[Filmon] legacy groups found:", len(out))
        return out

    def _parse_groups(self, html):
        start = html.find('<ul class="group-channels"')
        end = html.find('<div id="footer">', max(start, 0))
        block = html[start:end] if start >= 0 and end > start else html
        out, seen = [], set()

        def add(url, img, name):
            img = (img or "").replace("\\", "")
            m = search(r"/groups/(\d+)/", img) or \
                search(r"/group/(\d+)", url or "")
            gid = m.group(1) if m else (url or "").rstrip("/").split("/")[-1]
            name = html_unescape(sub(r"<[^>]+>|\s+", " ", name or "")).strip()
            if gid and name and gid not in seen:
                seen.add(gid)
                out.append({"id": gid, "name": name, "img": img,
                            "desc": ""})

        # 1) the historical, strict pattern
        for url, img, name in self._group_re.findall(block):
            add(url, img, name)
        if out:
            return out
        # 2) tolerant: any element with a "group-item" class, any attr order
        for chunk in self._item_re.findall(html):
            href = search(r'href=["\']([^"\']+)', chunk)
            img = search(r'<img[^>]+?src=["\']([^"\']+)', chunk)
            title = (search(r'title=["\']([^"\']+)', chunk) or
                     search(r'alt=["\']([^"\']+)', chunk))
            add(href and href.group(1), img and img.group(1),
                title.group(1) if title else chunk.split(">", 1)[-1])
        return out

    def _api_groups(self):
        out = []
        for tpl in ("http://www.filmon.com/tv/api/groups?session_key=%s",
                    API_BASE + "/groups?session_key=%s"):
            try:
                data = self.get_json(tpl % self.session_key())
            except Exception as e:
                print("[Filmon] groups api error:", e)
                continue
            if isinstance(data, dict):
                data = data.get("groups") or data.get("data") or []
            for g in data or []:
                if not isinstance(g, dict):
                    continue
                gid = str(g.get("group_id") or g.get("id") or "")
                name = (g.get("group") or g.get("title") or
                        g.get("name") or "")
                img = (g.get("logo_148x148_uri") or g.get("big_logo") or
                       g.get("logo") or "")
                if gid and name:
                    out.append({"id": gid, "name": html_unescape(name),
                                "img": img.replace("\\", ""), "desc": ""})
            if out:
                break
        return out

    def _numeric_group_id(self, slug):
        html = six.ensure_str(
            self.fetch("http://www.filmon.com/group/%s" % slug),
            errors="ignore")
        m = search(r'<meta[^>]+property=["\']og:image["\'][^>]+'
                   r'content=["\']([^"\']+)["\']', html, IGNORECASE)
        if m:
            m = search(r"/groups/(\d+)/", m.group(1))
        return m.group(1) if m else None

    def group_channels(self, group_id):
        group_id = str(group_id)
        if group_id.startswith("g:"):
            name = group_id[2:]
            if name not in self._by_group:
                self.channels()
            return list(self._by_group.get(name, []))
        if not group_id.isdigit():
            group_id = self._numeric_group_id(group_id)
            if not group_id:
                raise IOError("cannot resolve group id")
        data = self._call("group/%s" % group_id,
                          legacy=API_BASE + "/group/" + group_id +
                          "?session_key=%s")
        return [self._channel_item(c) for c in data.get("channels", [])
                if isinstance(c, dict)]

    # -- streams ----------------------------------------------------------
    def hls_streams(self, channel_id):
        data = self._call("channel/%s" % channel_id,
                          legacy=API_BASE + "/channel/" + str(channel_id) +
                          "?session_key=%s")
        streams = data.get("streams", []) or []
        if isinstance(streams, dict):
            streams = list(streams.values())
        out = []
        for st in streams:
            if not isinstance(st, dict):
                continue
            url = (st.get("url") or "").replace("\\", "")
            if not url.startswith("http"):
                continue
            name, quality = st.get("name", ""), st.get("quality", "")
            label = "%s (%s)" % (name, quality) if name and quality \
                else (name or str(quality).capitalize() or "HLS")
            out.append({"url": url, "name": label,
                        "quality": (self.quality_of(url) or
                                    str(quality).lower()),
                        "hls": "m3u8" in url})
        hls = [st for st in out if st["hls"]]
        out = hls or out
        if not out:
            fb = self._fallback(channel_id, streams, "low")
            if fb:
                out.append({"url": fb, "name": "Fallback (low)",
                            "quality": "low", "hls": True})
        return out

    def stream_url(self, channel_id, quality="high"):
        """Fresh stream url for a channel, preferring the given quality."""
        streams = self.hls_streams(channel_id)
        for st in streams:
            if st["quality"] == quality:
                return st["url"]
        return streams[0]["url"] if streams else None

    @staticmethod
    def quality_of(url):
        m = search(r"\.(high|low)\.stream", url or "")
        return m.group(1) if m else None

    @staticmethod
    def _fallback(channel_id, streams, quality):
        for st in streams:
            url = st.get("url", "") or ""
            if "id=" in url:
                token = url.split("id=")[1].split("&")[0].split("/")[0]
                return ("http://edge%d.filmon.com/live/%s.%s.stream/"
                        "playlist.m3u8?id=%s" % (random.randint(1300, 1400),
                                                 channel_id, quality, token))
        return None

    # -- artwork ----------------------------------------------------------
    def download_image(self, url):
        ensure_cache()
        name = hashlib.md5(six.ensure_binary(url)).hexdigest()
        path = join(CACHE_DIR, name)
        if not (exists(path) and getsize(path) > 0):
            data = self.fetch(url, timeout=8)
            with open(path, "wb") as f:
                f.write(data)
        return path


API = FilmonAPI()


# ---------------------------------------------------------------------------
# list widget
# ---------------------------------------------------------------------------
class FilmonList(MenuList):
    ITEM_H = 60

    def __init__(self, width_fhd=1110):
        MenuList.__init__(self, [], True, eListboxPythonMultiContent)
        self.width_fhd = width_fhd
        self.l.setItemHeight(scaler.px(self.ITEM_H))
        self.l.setFont(0, gFont("Regular", scaler.font(32)))
        self._icons = {}

    def icon(self, kind):
        if kind not in self._icons:
            self._icons[kind] = loadPNG(image("ico_" + kind))
        return self._icons[kind]

    def build(self, item, kind):
        h = scaler.px(self.ITEM_H)
        ico = scaler.px(40)
        text_x = scaler.px(76)
        return [
            item,
            MultiContentEntryPixmap(
                pos=(scaler.px(18), (h - ico) // 2), size=(ico, ico),
                png=self.icon(kind)),
            MultiContentEntryText(
                pos=(text_x, 0),
                size=(scaler.px(self.width_fhd) - text_x - scaler.px(20), h),
                font=0, text=item["name"], color=0xE6ECF5,
                color_sel=0xFFFFFF, flags=RT_HALIGN_LEFT | RT_VALIGN_CENTER),
        ]

    def set_items(self, items, kind, index=0):
        self.l.setList([self.build(i, kind) for i in items])
        if items:
            self.moveToIndex(min(index, len(items) - 1))

    def current_item(self):
        cur = self.getCurrent()
        return cur[0] if cur else None


# ---------------------------------------------------------------------------
# screens
# ---------------------------------------------------------------------------
class FilmonSettings(Setup):
    def __init__(self, session, parent=None):
        Setup.__init__(self, session, setup="FilmonSettings",
                       plugin="Extensions/Filmon")
        self.parent = parent


class FilmonMain(Screen):
    # NOTE: Screen is a dict - never shadow dict methods (items, keys,
    # values, get, ...) with attributes, enigma2 calls them on close.

    def __init__(self, session):
        self.skin = load_skin("main.xml")
        Screen.__init__(self, session)
        self.setTitle(TITLE_PLUG)

        self["title"] = Label(TITLE_PLUG)
        self["name"] = Label(_("Loading data... Please wait"))
        self["status"] = Label("")
        self["text"] = Label("")
        self["poster"] = Pixmap()
        self["menulist"] = FilmonList()
        self["key_red"] = Label(_("Exit"))
        self["key_menu"] = Label(_("Settings"))
        self["key_info"] = Label(_("Info"))
        self["version"] = Label("v%s  ·  by Lululla" % __version__)

        self.level = LEVEL_GROUPS
        self.groups = []
        self.entries = []
        self.group_index = 0
        self.current_group = ""
        self.busy = False
        self._poster_token = None
        self._picload = ePicLoad()
        self._side_timer = make_timer(self.update_side_panel)

        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions",
             "ChannelSelectEPGActions", "EPGSelectActions", "MenuActions"],
            {
                "up": lambda: self.move("up"),
                "down": lambda: self.move("down"),
                "left": lambda: self.move("pageUp"),
                "right": lambda: self.move("pageDown"),
                "ok": self.ok,
                "cancel": self.back,
                "red": self.exit,
                "info": lambda: self.session.open(FilmonInfo),
                "menu": lambda: self.session.open(FilmonSettings),
            }, -1)

        self.onLayoutFinish.append(self.load_groups)
        self.onLayoutFinish.append(UpdateNotifier(self).start)
        self.onClose.append(self.stop_timers)

    # -- helpers ----------------------------------------------------------
    def stop_timers(self):
        self._side_timer.stop()

    def run(self, label, func, callback, *args):
        """Run blocking func(*args) in a thread, callback on the GUI loop."""
        if self.busy:
            return
        self.busy = True
        self["status"].setText(label)

        def done(result):
            self.busy = False
            callback(result)

        def failed(failure):
            self.busy = False
            print("[Filmon] error:", failure.getErrorMessage())
            self["status"].setText(_("Network error, try again later"))

        deferToThread(func, *args).addCallbacks(done, failed)

    def show_list(self, items, kind, index=0):
        self.entries = items
        self["menulist"].set_items(items, kind, index)
        self.on_selection()

    # -- loading ----------------------------------------------------------
    def load_groups(self):
        if self.groups:
            self.level = LEVEL_GROUPS
            self.show_list(self.groups, "group", self.group_index)
            return
        self.run(_("Loading groups..."), API.groups, self._groups_loaded)

    def _groups_loaded(self, groups):
        self.groups = groups
        self.level = LEVEL_GROUPS
        if not groups:
            self["name"].setText(_("No groups found"))
            self["status"].setText(_("Try again later ..."))
            return
        self.show_list(groups, "group")

    def load_channels(self, group):
        self.group_index = self["menulist"].getSelectedIndex()
        self.current_group = group["name"]
        self.run(_("Loading channels..."), API.group_channels,
                 self._channels_loaded, group["id"])

    def _channels_loaded(self, channels):
        if not channels:
            self["status"].setText(_("No channels found"))
            return
        self.level = LEVEL_CHANNELS
        self.show_list(channels, "channel")

    # -- navigation -------------------------------------------------------
    def move(self, direction):
        getattr(self["menulist"], direction)()
        self.on_selection()

    def on_selection(self):
        item = self["menulist"].current_item()
        if not item:
            return
        idx = self["menulist"].getSelectedIndex() + 1
        if self.level == LEVEL_CHANNELS:
            self["name"].setText("%s  ›  %s" % (
                self.current_group, item["name"]))
            self["status"].setText(
                _("Channel %d / %d") % (idx, len(self.entries)))
        else:
            self["name"].setText(item["name"])
            self["status"].setText(
                _("Group %d / %d") % (idx, len(self.entries)))
        self["text"].setText("")
        # debounce: poster + translation only once the cursor rests
        self._side_timer.start(250, True)

    def ok(self):
        item = self["menulist"].current_item()
        if not item or self.busy:
            return
        if self.level == LEVEL_GROUPS:
            self.load_channels(item)
        else:
            self.run(_("Opening stream..."), API.hls_streams,
                     lambda s: self._streams_loaded(item, s), item["id"])

    def _streams_loaded(self, item, streams):
        self.on_selection()
        if not streams:
            self.session.open(MessageBox, _("No playable stream found"),
                              MessageBox.TYPE_INFO, timeout=5)
        elif len(streams) == 1:
            self.play(streams[0])
        else:
            self.session.openWithCallback(
                lambda st: st and self.play(st), FilmonQuality, streams)

    def play(self, stream):
        self.session.open(
            FilmonPlayer, self.entries, self["menulist"].getSelectedIndex(),
            stream["url"], stream.get("quality") or "high")

    def back(self):
        if self.level == LEVEL_CHANNELS:
            self.load_groups()
        else:
            self.exit()

    def exit(self):
        clear_cache()
        self.close()

    # -- side panel -------------------------------------------------------
    def update_side_panel(self):
        item = self["menulist"].current_item()
        if not item:
            return
        token = object()
        self._poster_token = token
        desc = item.get("desc", "")
        if desc and self.level == LEVEL_CHANNELS and \
                config.plugins.filmon.translate_desc.value:
            deferToThread(trans, desc).addCallbacks(
                lambda t: self._poster_token is token and
                self["text"].setText(t or desc),
                lambda f: self["text"].setText(desc))
        else:
            self["text"].setText(desc)

        url = item.get("img", "")
        if url.startswith("http"):
            deferToThread(API.download_image, url).addCallbacks(
                lambda p: self._poster_token is token and self.show_poster(p),
                lambda f: self.show_poster(image("noposter")))
        else:
            self.show_poster(image("noposter"))

    def show_poster(self, path):
        widget = self["poster"]
        if not widget.instance or not exists(path):
            return
        size = widget.instance.size()
        try:
            fb = AVSwitch().getFramebufferScale()
        except Exception:
            fb = (1, 1)
        self._picload.setPara([size.width(), size.height(), fb[0], fb[1],
                               0, 1, "#00000000"])
        try:
            if exists("/var/lib/dpkg/status"):  # DreamOS
                self._picload.startDecode(path, False)
            else:
                self._picload.startDecode(path, 0, 0, False)
            ptr = self._picload.getData()
        except Exception as e:
            print("[Filmon] poster decode:", e)
            ptr = None
        if ptr is not None:
            widget.instance.setPixmap(ptr)
            widget.show()
        elif path != image("noposter"):
            self.show_poster(image("noposter"))


# keep the old class name importable for third-party callers
filmon = FilmonMain


class FilmonQuality(Screen):
    """Choose between the HLS variants Filmon offers for a channel."""

    def __init__(self, session, streams, title=None):
        self.skin = load_skin("quality.xml")
        Screen.__init__(self, session)
        self.setTitle(title or _("Select stream quality"))
        self["title"] = Label(title or _("Select stream quality"))
        self["key_red"] = Label(_("Cancel"))
        self["key_green"] = Label(_("Play"))
        self["config"] = FilmonList(width_fhd=840)
        self.streams = streams
        # enigma2 exec()s onLayoutFinish entries that are not bound
        # methods: never append a lambda here
        self.onLayoutFinish.append(self.fill_list)
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions"],
            {"ok": self.ok, "green": self.ok,
             "cancel": self.cancel, "red": self.cancel}, -2)

    def fill_list(self):
        self["config"].set_items(self.streams, "channel")

    def ok(self):
        self.close(self["config"].current_item())

    def cancel(self):
        self.close(None)


class FilmonInfo(Screen):

    def __init__(self, session):
        self.skin = load_skin("info.xml")
        Screen.__init__(self, session)
        self.setTitle(_("Filmon Info"))
        self["title"] = Label(_("WELCOME TO FILMON PLUGIN BY LULULLA"))
        self["text"] = ScrollLabel("")
        self["poster"] = Pixmap()
        self["qr_paypal"] = Pixmap()
        self["qr_kofi"] = Pixmap()
        self["lbl_paypal"] = Label("PayPal")
        self["lbl_kofi"] = Label("Ko-fi")
        self["coffee"] = Label(
            u"\u2615  " + _("Do you like Filmon? Buy me a coffee"))
        self["key_ok"] = Label(_("Close"))
        self["key_scroll"] = Label(_("Scroll"))
        self["actions"] = ActionMap(
            ["OkCancelActions", "DirectionActions"],
            {"ok": self.close, "cancel": self.close,
             "up": self["text"].pageUp, "down": self["text"].pageDown,
             "left": self["text"].pageUp, "right": self["text"].pageDown},
            -2)
        self.onLayoutFinish.append(self.fill)

    def fill(self):
        for widget, png in (("poster", "FilmOn-Icon.png"),
                            ("qr_paypal", "qr_paypal.png"),
                            ("qr_kofi", "qr_kofi.png")):
            if self[widget].instance:
                self[widget].instance.setPixmap(
                    loadPNG(join(SKIN_PATH, "info", png)))
        text = "\n".join([
            "Filmon Plugin  v" + __version__,
            "Created by: Lululla",
            "License: GPL-3.0-or-later",
            "",
            "Features:",
            " • Browse Filmon groups and live channels",
            " • HLS playback with quality selection",
            " • Token auto-refresh and automatic recovery",
            " • Hybrid skin for HD / FHD / WQHD / UHD",
            "",
            "Keys in the browser:",
            " OK = open group / play channel",
            " EXIT = back   RED = quit",
            " MENU = settings (token refresh, translations)",
            "",
            "Keys in the player:",
            " CH+/CH- or ▲/▼ = next/previous channel",
            " PLAY/PAUSE = toggle   INFO/EPG = TMDB/IMDb",
            " OK = show help   STOP/EXIT = back",
            "",
            "Enjoy Filmon streaming!",
        ])
        self["text"].setText(text)
        if config.plugins.filmon.translate_desc.value:
            deferToThread(trans, text).addCallback(
                lambda t: t and self["text"].setText(t))


# ---------------------------------------------------------------------------
# player
# ---------------------------------------------------------------------------
class TvInfoBarShowHide(object):
    """Infobar show/hide with an on-screen key-help strip."""
    STATE_HIDDEN = 0
    STATE_SHOWN = 1
    HELP = _("OK = Info  |  CH+/CH- = Channel  |  PLAY/PAUSE  |  "
             "STOP/EXIT = Back")
    skipToggleShow = False

    def __init__(self):
        self["ShowHideActions"] = ActionMap(
            ["InfobarShowHideActions"],
            {"toggleShow": self.OkPressed, "hide": self.hide}, 0)
        self.__state = self.STATE_SHOWN
        self.__locked = 0

        overlay = Label("")
        overlay.skinAttributes = [
            ("position", "0,0"),
            ("size", "%d,%d" % (scaler.width, scaler.px(56))),
            ("font", "Regular;%d" % scaler.font(28)),
            ("halign", "center"), ("valign", "center"),
            ("foregroundColor", "#00ffffff"),
            ("backgroundColor", "#200a101c"),
            ("zPosition", "100"),
        ]
        self["helpOverlay"] = overlay
        self["helpOverlay"].hide()

        self.hideTimer = make_timer(self.doTimerHide)
        self.helpTimer = make_timer(self["helpOverlay"].hide)
        self.hideTimer.start(3000, True)
        self.onShow.append(self.__onShow)
        self.onHide.append(self.__onHide)

    def show_help_overlay(self):
        self["helpOverlay"].setText(self.HELP)
        self["helpOverlay"].show()
        self.helpTimer.start(5000, True)

    def OkPressed(self):
        if self["helpOverlay"].visible:
            self.helpTimer.stop()
            self["helpOverlay"].hide()
        else:
            self.show_help_overlay()
        self.toggleShow()

    def __onShow(self):
        self.__state = self.STATE_SHOWN
        self.startHideTimer()

    def __onHide(self):
        self.__state = self.STATE_HIDDEN

    def startHideTimer(self):
        if self.__state == self.STATE_SHOWN and not self.__locked:
            self.hideTimer.start(3000, True)

    def doShow(self):
        self.hideTimer.stop()
        self.show()
        self.startHideTimer()

    def doTimerHide(self):
        if self.__state == self.STATE_SHOWN:
            self.hide()

    def toggleShow(self):
        if self.skipToggleShow:
            self.skipToggleShow = False
            return
        if self.__state == self.STATE_HIDDEN:
            self.doShow()
        else:
            self.hide()

    def lockShow(self):
        self.__locked += 1
        if self.execing:
            self.show()
            self.hideTimer.stop()

    def unlockShow(self):
        self.__locked = max(0, self.__locked - 1)
        if self.execing:
            self.startHideTimer()


class FilmonPlayer(
        Screen,
        InfoBarMenu,
        InfoBarBase,
        InfoBarSeek,
        InfoBarNotifications,
        InfoBarAudioSelection,
        TvInfoBarShowHide,
        InfoBarSubtitleSupport):

    ENABLE_RESUME_SUPPORT = False
    ALLOW_SUSPEND = True
    MAX_RETRIES = 3
    WATCHDOG_MS = 10000

    def __init__(self, session, items, index, url, quality="high"):
        Screen.__init__(self, session)
        self.skinName = "MoviePlayer"
        self.entries = items
        self.index = index
        self.url = url
        self.quality = FilmonAPI.quality_of(url) or quality or "high"
        self.retries = 0
        self.paused = False
        self.closing = False
        self.generation = 0  # invalidates stale thread results on zap

        for base in (InfoBarMenu, InfoBarNotifications, InfoBarBase,
                     TvInfoBarShowHide, InfoBarAudioSelection,
                     InfoBarSubtitleSupport):
            base.__init__(self)
        InfoBarSeek.__init__(self, actionmap="InfobarSeekActions")

        evmap = {
            iPlayableService.evStart: self.__evStart,
            iPlayableService.evEOF: self.__evEOF,
        }
        if hasattr(iPlayableService, "evUser"):
            # gstreamer error is reported as evUser + 12 (no arguments!)
            evmap[iPlayableService.evUser + 12] = self.__evGstError
        self.__tracker = ServiceEventTracker(screen=self, eventmap=evmap)

        self.refresh_enabled = config.plugins.filmon.token_refresh.value
        self.refresh_ms = (
            config.plugins.filmon.token_refresh_interval.value * 1000)
        self.refreshTimer = make_timer(self.token_refresh)
        self.watchdogTimer = make_timer(self.watchdog)
        self.gstTimer = make_timer(self.watchdog)

        self["actions"] = ActionMap(
            ["WizardActions", "MoviePlayerActions", "MovieSelectionActions",
             "MediaPlayerActions", "EPGSelectActions",
             "MediaPlayerSeekActions", "ColorActions",
             "InfobarShowHideActions", "InfobarActions",
             "InfobarSeekActions"],
            {
                "epg": self.showIMDB,
                "info": self.showIMDB,
                "stop": self.leavePlayer,
                "leavePlayer": self.leavePlayer,
                "cancel": self.leavePlayer,
                "back": self.leavePlayer,
                "prevBouquet": self.prev_channel,
                "nextBouquet": self.next_channel,
                "channelDown": self.prev_channel,
                "channelUp": self.next_channel,
                "down": self.prev_channel,
                "up": self.next_channel,
                "playpauseService": self.playpauseService,
            }, -1)

        self.srefInit = self.session.nav.getCurrentlyPlayingServiceReference()
        self.onClose.append(self.__cleanup)
        self.onFirstExecBegin.append(self.first_start)

    # -- properties -------------------------------------------------------
    @property
    def channel(self):
        return self.entries[self.index]

    @property
    def name(self):
        return self.channel["name"]

    # -- playback ---------------------------------------------------------
    def first_start(self):
        self.start(self.url)

    def start(self, url):
        self.url = url
        self.paused = False
        print("[Filmon] play %s -> %s" % (self.name, url))
        self.session.nav.stopService()
        self.session.nav.playService(service_ref(url, self.name))
        self.watchdogTimer.start(self.WATCHDOG_MS, True)
        if self.refresh_enabled:
            self.refreshTimer.start(self.refresh_ms, True)

    def resolve(self, on_url, on_fail=None):
        """Fetch a fresh URL for the current channel in a worker thread."""
        gen = self.generation
        chid = self.channel["id"]

        def ok(url):
            if self.closing or gen != self.generation:
                return
            if url:
                on_url(url)
            elif on_fail:
                on_fail()

        def ko(failure):
            print("[Filmon] resolve error:", failure.getErrorMessage())
            if not self.closing and gen == self.generation and on_fail:
                on_fail()

        deferToThread(API.stream_url, chid, self.quality).addCallbacks(ok, ko)

    def token_refresh(self):
        if self.paused or self.closing:
            return
        self.resolve(self.start,
                     lambda: self.refreshTimer.start(15000, True))

    def recover(self):
        if self.closing:
            return
        self.refreshTimer.stop()
        self.watchdogTimer.stop()
        if self.retries >= self.MAX_RETRIES:
            self.session.openWithCallback(
                self.leavePlayer, MessageBox,
                _("Cannot restore stream connection"),
                MessageBox.TYPE_ERROR, timeout=8)
            return
        self.retries += 1
        print("[Filmon] recovery %d/%d" % (self.retries, self.MAX_RETRIES))
        self.resolve(self.start, self.recover)

    def watchdog(self):
        if self.closing or self.paused:
            return
        ref = self.session.nav.getCurrentlyPlayingServiceReference()
        if self.session.nav.getCurrentService() is None or \
                not ref or not ref.valid():
            self.recover()
        else:
            self.watchdogTimer.start(self.WATCHDOG_MS, True)

    def __evStart(self):
        self.retries = 0

    def __evEOF(self):
        print("[Filmon] EOF")
        self.recover()

    def __evGstError(self):
        print("[Filmon] gstreamer error, checking in 2s")
        self.gstTimer.start(2000, True)

    def doEofInternal(self, playing):
        if playing:
            self.recover()
        else:
            self.leavePlayer()

    # -- zapping ----------------------------------------------------------
    def zap(self, step):
        if not self.entries:
            return
        self.generation += 1
        self.retries = 0
        self.index = (self.index + step) % len(self.entries)
        self.doShow()
        self.resolve(self.start, lambda: self.session.open(
            MessageBox, _("Channel not available"),
            MessageBox.TYPE_INFO, timeout=4))

    def next_channel(self):
        self.zap(1)

    def prev_channel(self):
        self.zap(-1)

    # -- keys ---------------------------------------------------------------
    def playpauseService(self):
        service = self.session.nav.getCurrentService()
        pauseable = service and service.pause()
        if pauseable is not None:
            try:
                if self.paused:
                    pauseable.unpause()
                else:
                    pauseable.pause()
                self.paused = not self.paused
                return
            except Exception as e:
                print("[Filmon] pause error:", e)
        # live HLS often is not pauseable: stop / restart with fresh token
        if self.paused:
            self.paused = False
            self.resolve(self.start)
        else:
            self.paused = True
            self.refreshTimer.stop()
            self.session.nav.stopService()
        self.doShow()

    def showIMDB(self):
        returnIMDB(self.session, self.name)

    def showAfterSeek(self):
        self.doShow()

    def leavePlayer(self, *args):
        if not self.closing:
            self.close()

    # backwards compatible name
    cancel = leavePlayer

    def __cleanup(self):
        self.closing = True
        for t in (self.refreshTimer, self.watchdogTimer, self.gstTimer,
                  self.hideTimer, self.helpTimer):
            t.stop()
        self.session.nav.stopService()
        if self.srefInit:
            self.session.nav.playService(self.srefInit)
        aspect_manager.restore_aspect()


# keep the old class name importable
Playstream2 = FilmonPlayer


# ---------------------------------------------------------------------------
# plugin entry points
# ---------------------------------------------------------------------------
def main(session, **kwargs):
    try:
        session.open(FilmonMain)
    except Exception:
        import traceback
        traceback.print_exc()


def setup(session, **kwargs):
    session.open(FilmonSettings)


def Plugins(**kwargs):
    from Plugins.Plugin import PluginDescriptor
    icon = "plugin.png"
    return [
        PluginDescriptor(name=TITLE_PLUG, description=DESC_PLUGIN,
                         where=PluginDescriptor.WHERE_PLUGINMENU,
                         icon=icon, fnc=main),
        PluginDescriptor(name=TITLE_PLUG, description=DESC_PLUGIN,
                         where=PluginDescriptor.WHERE_EXTENSIONSMENU,
                         icon=icon, fnc=main),
    ]
