#!/bin/bash
## Filmon - online installer
## wget -q --no-check-certificate https://raw.githubusercontent.com/OwnerPlugins/Filmon/main/installer.sh -O - | /bin/sh

version='2.7'
changelog='\nNew Filmon JSON API (site moved to /v2)\nHybrid skin HD / FHD / WQHD / UHD\nNon-blocking network, player fixes\n15 languages, settings inside the plugin'

REPO='OwnerPlugins/Filmon'
BRANCH='main'
TMPPATH=/tmp/Filmon-install
FILEPATH=/tmp/Filmon-main.tar.gz

echo "Starting Filmon $version installation..."

if [ -d /usr/lib64/enigma2 ]; then
    PLUGINPATH=/usr/lib64/enigma2/python/Plugins/Extensions/Filmon
else
    PLUGINPATH=/usr/lib/enigma2/python/Plugins/Extensions/Filmon
fi

cleanup() {
    [ -d "$TMPPATH" ] && rm -rf "$TMPPATH"
    [ -f "$FILEPATH" ] && rm -f "$FILEPATH"
    [ -d /tmp/Filmon-main ] && rm -rf /tmp/Filmon-main
}

detect_os() {
    if [ -f /var/lib/dpkg/status ]; then
        OSTYPE="DreamOs"
        STATUS="/var/lib/dpkg/status"
    elif [ -f /etc/opkg/opkg.conf ] || [ -f /var/lib/opkg/status ]; then
        OSTYPE="OE"
        STATUS="/var/lib/opkg/status"
    else
        OSTYPE="Unknown"
        STATUS=""
    fi
    echo "Detected OS type: $OSTYPE"
}

PKG_UPDATED=0
pkg_update() {
    [ "$PKG_UPDATED" = "1" ] && return
    case "$OSTYPE" in
        "DreamOs") apt-get update >/dev/null 2>&1 ;;
        "OE") opkg update >/dev/null 2>&1 ;;
    esac
    PKG_UPDATED=1
}

install_pkg() {
    pkg=$1
    if [ -n "$STATUS" ] && grep -qs "^Package: $pkg$" "$STATUS"; then
        echo "$pkg already installed"
        return 0
    fi
    echo "Installing $pkg..."
    pkg_update
    case "$OSTYPE" in
        "DreamOs") apt-get install -y "$pkg" >/dev/null 2>&1 ;;
        "OE") opkg install "$pkg" >/dev/null 2>&1 ;;
        *) false ;;
    esac || echo "Could not install $pkg, continuing anyway..."
}

detect_os
cleanup
mkdir -p "$TMPPATH"

## Python 3 is required (the plugin is Python 3 only)
if command -v python3 >/dev/null 2>&1; then
    PYBIN=python3
elif python --version 2>&1 | grep -q '^Python 3\.'; then
    PYBIN=python
else
    echo "ERROR: Filmon $version requires a Python 3 image."
    cleanup
    exit 1
fi
python_vers=$($PYBIN --version 2>&1)
echo "$python_vers detected"

if ! command -v wget >/dev/null 2>&1; then
    install_pkg wget
    command -v wget >/dev/null 2>&1 || { echo "wget is required"; cleanup; exit 1; }
fi

## runtime dependencies (six: plugin.py, requests: lib/Utils.py)
install_pkg python3-six
install_pkg python3-requests

if [ "$OSTYPE" = "OE" ]; then
    echo "Installing multimedia packages..."
    for pkg in ffmpeg gstplayer exteplayer3 enigma2-plugin-systemplugins-serviceapp; do
        install_pkg "$pkg"
    done
fi

echo "Downloading Filmon..."
if ! wget --no-check-certificate -q "https://github.com/$REPO/archive/refs/heads/$BRANCH.tar.gz" -O "$FILEPATH"; then
    echo "Failed to download Filmon package!"
    cleanup
    exit 1
fi

echo "Extracting package..."
if ! tar -xzf "$FILEPATH" -C "$TMPPATH"; then
    echo "Failed to extract Filmon package!"
    cleanup
    exit 1
fi

SRC=$(find "$TMPPATH" -type d -path "*/Plugins/Extensions/Filmon" | head -n 1)
if [ -z "$SRC" ] || [ ! -f "$SRC/plugin.py" ]; then
    echo "Could not find plugin files in the downloaded archive"
    find "$TMPPATH" -maxdepth 3 -type d | head -10
    cleanup
    exit 1
fi

## clean install: old skins, locales and compiled files would stay behind
echo "Removing previous version..."
rm -rf "$PLUGINPATH"
mkdir -p "$PLUGINPATH"

echo "Installing plugin files..."
if ! cp -r "$SRC"/. "$PLUGINPATH"/; then
    echo "Failed to copy plugin files!"
    cleanup
    exit 1
fi
find "$PLUGINPATH" -name "__pycache__" -type d -prune -exec rm -rf {} + 2>/dev/null
rm -rf /tmp/filmon /tmp/filmon_groups_debug.html 2>/dev/null
sync

echo "Verifying installation..."
for f in plugin.py __init__.py lib/skin_scaler.py skin/templates/main.xml; do
    if [ ! -f "$PLUGINPATH/$f" ]; then
        echo "Installation failed: missing $f"
        cleanup
        exit 1
    fi
done
echo "Plugin installed in $PLUGINPATH"

cleanup
sync

box_type=$(head -n 1 /etc/hostname 2>/dev/null || echo "Unknown")
distro_value="Unknown"
distro_version="Unknown"
if [ -r /etc/os-release ]; then
    distro_value=$(grep '^NAME=' /etc/os-release | cut -d'"' -f2)
    distro_version=$(grep '^VERSION_ID=' /etc/os-release | cut -d'"' -f2)
elif [ -r /etc/issue ]; then
    distro_value=$(head -n 1 /etc/issue | awk '{print $1}')
    distro_version=$(head -n 1 /etc/issue | awk '{print $2}')
elif [ -r /etc/vtiversion.info ]; then
    distro_value=$(head -n 1 /etc/vtiversion.info)
elif [ -r /etc/issue.net ]; then
    distro_value=$(head -n 1 /etc/issue.net | awk '{print $1}')
    distro_version=$(head -n 1 /etc/issue.net | awk '{print $2}')
fi
[ -z "$distro_value" ] && distro_value="Unknown"
[ -z "$distro_version" ] && distro_version="Unknown"

cat <<EOF

#########################################################
#          Filmon $version INSTALLED SUCCESSFULLY            #
#                developed by LULULLA                   #
#               https://corvoboys.org                   #
#########################################################
#        Enigma2 will RESTART in a few seconds          #
#########################################################
^^^^^^^^^^ Changes:$(printf "%b" "$changelog")
^^^^^^^^^^ Debug information:
BOX MODEL: $box_type
OS SYSTEM: $OSTYPE
PYTHON: $python_vers
IMAGE NAME: $distro_value
IMAGE VERSION: $distro_version
PLUGIN VERSION: $version
EOF

sleep 3
killall -9 enigma2 >/dev/null 2>&1
exit 0
