#!/usr/bin/env bash
# Install Transia for the current user (Wayland) on Fedora / RHEL / Rocky / AlmaLinux and on Debian / Ubuntu.
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)"
APP="$HOME/.local/share/transia"
BIN="$HOME/.local/bin"
DESKTOP="$HOME/.local/share/applications/io.github.farjadshp.Transia.desktop"

[ "$(id -u)" -ne 0 ] || { echo "Run as your normal user, not with sudo (the script asks for sudo itself)."; exit 1; }
if command -v dnf >/dev/null; then FAMILY=fedora
elif command -v apt-get >/dev/null; then FAMILY=debian
else echo "Neither dnf nor apt-get found: this installer is for Fedora/Red Hat and Debian/Ubuntu systems."; exit 1; fi

echo "== 1/4 system packages (needs your password) =="
if [ "$FAMILY" = fedora ]; then
    sudo dnf install -y python3 python3-gobject gstreamer1 gstreamer1-plugins-base pipewire-gstreamer pulseaudio-utils \
        xdg-desktop-portal xorg-x11-server-Xwayland xcb-util-cursor xcb-util-wm xcb-util-image xcb-util-keysyms \
        xcb-util-renderutil libxkbcommon-x11 mesa-libGL mesa-libEGL fontconfig
    for pkg in python3.12 espeak-ng gnome-keyring tesseract tesseract-langpack-fas; do      # optional / not in every release
        sudo dnf install -y "$pkg" || echo "note: package '$pkg' was not installed"
    done
else
    sudo apt-get update
    sudo apt-get install -y python3 python3-venv python3-gi gir1.2-gstreamer-1.0 gstreamer1.0-plugins-base gstreamer1.0-pipewire \
        pulseaudio-utils xdg-desktop-portal xwayland libx11-6 libxcb-cursor0 libxcb-icccm4 libxcb-image0 libxcb-keysyms1 \
        libxcb-render-util0 libxkbcommon-x11-0 libgl1 libegl1 libfontconfig1 libdbus-1-3
    for pkg in python3.12 python3.12-venv espeak-ng gnome-keyring tesseract-ocr tesseract-ocr-fas; do
        sudo apt-get install -y "$pkg" || echo "note: package '$pkg' was not installed"
    done
fi

echo "== 2/4 copying Transia =="
mkdir -p "$APP" "$BIN" "$(dirname "$DESKTOP")"
rm -rf "$APP/transia" "$APP/.venv" "$APP/.uv"
cp -r "$SRC/transia" "$SRC/requirements.txt" "$SRC/requirements-tts.txt" "$APP/"

echo "== 3/4 Python 3.12 environment =="
if command -v python3.12 >/dev/null && python3.12 -m venv "$APP/.venv"; then
    :
else
    # no usable Python 3.12 on this system (the OCR library does not support newer ones): let uv fetch one
    rm -rf "$APP/.venv"
    if command -v uv >/dev/null; then
        UV=uv
    else
        python3 -m venv "$APP/.uv"
        "$APP/.uv/bin/python" -m pip install uv
        UV="$APP/.uv/bin/uv"
    fi
    "$UV" venv --seed -p 3.12 "$APP/.venv"
fi
PY="$APP/.venv/bin/python"
"$PY" -m pip install --upgrade pip
"$PY" -m pip install -r "$APP/requirements.txt"
"$PY" -m pip install --no-deps rapidocr_onnxruntime==1.4.4
"$PY" -m pip install edge-tts || echo "note: Edge TTS (optional online voice) was not installed"

echo "== 4/4 launcher and menu entry =="
cat > "$BIN/transia" <<LAUNCH
#!/usr/bin/env bash
export PYTHONPATH="$APP"
exec "$PY" -m transia "\$@"
LAUNCH
chmod +x "$BIN/transia"
cat > "$DESKTOP" <<ENTRY
[Desktop Entry]
Type=Application
Name=Transia
Comment=Live on-screen translation
Exec="$BIN/transia"
Icon=$APP/transia/assets/logo.png
Categories=Utility;
StartupWMClass=transia
ENTRY
update-desktop-database "$(dirname "$DESKTOP")" 2>/dev/null || true
echo
echo "Done. Start Transia from the applications menu or run: $BIN/transia"
