<h1 align="center">📺 Filmon (Albatros modded by Lululla)</h1>

<p align="center">
  <img src="https://img.shields.io/badge/version-2.7-blue" alt="Version">

  <a href="https://www.enigma2.net">
    <img src="https://img.shields.io/badge/Enigma2-Plugin-ff6600.svg" alt="Enigma2">
  </a>

  <img src="https://img.shields.io/badge/Python3-only-orange.svg" alt="Python">

  <img src="https://img.shields.io/badge/Skin-HD%20%7C%20FHD%20%7C%20WQHD%20%7C%20UHD-2795ff.svg" alt="Hybrid skin">

  <a href="https://www.gnu.org/licenses/gpl-3.0.html">
    <img src="https://img.shields.io/badge/License-GPLv3-blue.svg" alt="License">
  </a>

  <a href="https://github.com/OwnerPlugins/Filmon/actions/workflows/pylint.yml">
    <img src="https://github.com/OwnerPlugins/Filmon/actions/workflows/pylint.yml/badge.svg" alt="Python package">
  </a>
</p>

<p align="center">
  <a href="https://github.com/Belfagor2005">
    <img src="https://komarev.com/ghpvc/?username=Belfagor2005&label=Repository%20Views&color=blueviolet" alt="Visitors">
  </a>
</p>

<p align="center">
  <a href="https://ko-fi.com/lululla">
    <img src="https://img.shields.io/badge/_-Donate-red.svg?logo=githubsponsors&labelColor=555555&style=for-the-badge" alt="Ko-fi">
  </a>

  <a href="https://paypal.me/belfagor2005">
    <img src="https://img.shields.io/badge/_-Donate-green.svg?logo=githubsponsors&labelColor=555555&style=for-the-badge" alt="PayPal">
  </a>
</p>

<p align="center">
  <img src="usr/lib/enigma2/python/Plugins/Extensions/Filmon/plugin.png" height="120">
</p>

---

**Enigma2 project**

- Only Free Channels (no Pay TV)
- Filmon free link streams (no pay)

<p align="center">
  <img src="docs/screenshots/main_fhd.png" width="720">
</p>

---

## ✨ Features

- Browse Filmon **groups** and **live channels** (built from the current Filmon JSON API)
- Channel logo and description, translated into the box language (optional)
- **HLS playback** with stream-quality selection (High / Low)
- **CH+ / CH-** zapping inside the player, keeping the chosen quality
- **Token auto-refresh** and automatic recovery when the stream drops
- TMDB / IMDb info from the player (if one of those plugins is installed)
- **Hybrid skin**: one layout for HD, FHD, WQHD and UHD
- Non-blocking network: the GUI never freezes while loading
- **15 languages**: en, it, fr, de, es, pt, ru, zh, ja, ar, tr, ko, pl, uk, fa

---

## 📥 Installation

**Online installer** (from the receiver's telnet / SSH console):

```sh
wget -q --no-check-certificate https://raw.githubusercontent.com/OwnerPlugins/Filmon/main/installer.sh -O - | /bin/sh
```

The installer removes the previous version, installs the dependencies
(`python3-six`, `python3-requests`, and on OE images `ffmpeg`, `gstplayer`,
`exteplayer3`, `serviceapp`), copies the plugin and restarts Enigma2.

**Package:** install `enigma2-plugin-extensions-filmon_2.7_all.ipk` from the
[Releases](https://github.com/OwnerPlugins/Filmon/releases) page, then restart Enigma2.

> Requires a **Python 3** image.

---

## 🎮 Usage

The plugin is in **Plugins** and in the **Extensions** menu (*Filmon Player*).

| Screen | Key | Action |
|---|---|---|
| List | OK | open group / play channel |
| List | EXIT | back to groups / close |
| List | RED | close the plugin |
| List | MENU | **settings** |
| List | INFO | info screen |
| Player | CH+ / CH- or ▲ / ▼ | next / previous channel |
| Player | PLAY / PAUSE | pause and resume |
| Player | INFO / EPG | TMDB / IMDb info |
| Player | OK | show key help |
| Player | STOP / EXIT | back to the list |

### ⚙️ Settings (MENU key)

| Option | Default | Description |
|---|---|---|
| Enable token auto-refresh | Yes | renews the stream token so playback does not stop |
| Token refresh interval | 45 s | 30 to 300 seconds |
| Translate channel descriptions | Yes | translates descriptions into the box language (needs internet) |

---

## 🎨 Hybrid skin

Every screen is designed **once** at 1920×1080 in `skin/templates/*.xml` and
scaled at runtime by `lib/skin_scaler.py` to the real framebuffer width
(HD 1280 · FHD 1920 · WQHD 2560 · UHD 3840). Bitmaps are pre-rendered for each
resolution (`skin/images/*_hd|fhd|wqhd|uhd.png`), so nothing gets upscaled.

<p align="center">
  <img src="docs/screenshots/info_fhd.png" width="355"> <img src="docs/screenshots/quality_fhd.png" width="355">
</p>

For skinners and developers:

- edit **only** the templates, using FHD coordinates; `@PATH@` and `@RES@` are filled in by the plugin
- regenerate the graphics: `pip install cairocffi && python3 tools/make_skin_assets.py`
- preview every resolution without a receiver: `python3 tools/preview_skin.py`

---

## 🌍 Translations

Translations live in `locale/<lang>/LC_MESSAGES/Filmon.po`. The
**Update Translations** workflow keeps the 15 languages listed in
`DEFAULT_KEEP_LANGS` (`update_translations.py`); to change the list set the
`KEEP_LANGS` environment variable, e.g. `KEEP_LANGS=en,it,de`.

---

## 🛠️ Troubleshooting

- **No groups:** check the internet connection, then look in the Enigma2 log for lines starting with `[Filmon]`.
  If the JSON API is unreachable the plugin falls back to the old web page and saves it to
  `/tmp/filmon_groups_debug.html` - attach that file to the issue.
- **Stream does not start:** send the `[Filmon] play ...` line and the GStreamer lines that follow it.
- **Old version still running after a manual copy:** delete `__pycache__` in the plugin folder and restart Enigma2.

---

## 📝 Changelog

**2.7**

- Filmon moved its website to `/v2`: groups and channels now come from the Filmon JSON API (`api.filmon.com`), with automatic fallback to the old endpoints
- New hybrid skin (HD / FHD / WQHD / UHD) and new graphics
- Network calls in background threads: no more GUI freezes
- Session reuse and automatic renewal on HTTP 403
- Player rewritten: single watchdog, working pause, quality kept while zapping
- Settings moved inside the plugin (MENU key)
- Info screen with two "buy me a coffee" QR codes (PayPal and Ko-fi)
- 15 languages
- Fixed: crash on network error, crash when closing the player, GStreamer error handler,
  plugin exit no longer deletes unrelated files in `/tmp`

---

## ☕ Support

Do you like Filmon? Buy me a coffee:
[PayPal](https://paypal.me/belfagor2005) · [Ko-fi](https://ko-fi.com/lululla)
(the QR codes are also on the plugin's Info screen).

---

## ⚖️ Legal Disclaimer

No video files are stored in this repository.
The repository contains **user-submitted links** to publicly available video stream URLs, which— to the best of our knowledge —have been intentionally made public by the copyright holders.

If any links infringe your rights as a copyright holder, they may be removed by:
- opening an **Issue**
- submitting a **Pull Request**

We have **no control** over the destination of external links.
Removing a link from a playlist **does not remove the content from the web**.

Linking does **not directly infringe copyright**, as no copy is made on this repository.
To remove content from the web, contact the **hosting provider** (not GitHub or repository maintainers).
