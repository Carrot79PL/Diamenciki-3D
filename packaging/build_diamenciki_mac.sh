#!/bin/bash
# Buduje aplikacje "Diamenciki 3D.app" dla macOS i pakuje ja do ZIP-a.
# Wymaga: python3 z pakietami pygame-ce, numpy, pyinstaller, pillow, av (PyAV - film intro)
#   python3 -m pip install pygame-ce numpy pyinstaller pillow av
set -euo pipefail
cd "$(dirname "$0")"
ROOT="$(cd .. && pwd)"
APP="Diamenciki 3D"
# Budujemy poza folderem projektu: Biurko/Dokumenty synchronizowane z iCloud
# dopisuja plikom atrybuty, przez ktore codesign odmawia podpisu.
WORK="${TMPDIR:-/tmp}/diamenciki-build"
rm -rf "$WORK"
mkdir -p "$WORK/assets"
cp -R "$ROOT/assets/gems" "$ROOT/assets/bg" "$ROOT/assets/voice" "$ROOT/assets/logo" "$ROOT/assets/intro" "$WORK/assets/"

# ikona: brylant w zlotej ramie (packaging/make_icon_diamenciki.py)
python3 "$ROOT/packaging/make_icon_diamenciki.py" "$ROOT" "$WORK/icon.png"

python3 -m PyInstaller --noconfirm --clean --windowed \
    --name "$APP" \
    --icon "$WORK/icon.png" \
    --osx-bundle-identifier pl.marchewka.diamenciki \
    --hidden-import av --collect-all av \
    --add-data "$WORK/assets:assets" \
    --distpath "$WORK/dist" --workpath "$WORK/build" --specpath "$WORK" \
    "$ROOT/diamenciki.py"

BUNDLE="$WORK/dist/$APP.app"
PLIST="$BUNDLE/Contents/Info.plist"
plutil -replace CFBundleShortVersionString -string "$(grep -m1 "^VERSION = " "$ROOT/diamenciki.py" | cut -d\" -f2)" "$PLIST"
plutil -replace NSHumanReadableCopyright -string "© 2026 Tomasz Marchewka" "$PLIST"
plutil -replace NSHighResolutionCapable -bool true "$PLIST"
# po zmianie Info.plist podpisujemy aplikacje ponownie (podpis lokalny)
xattr -cr "$BUNDLE"
codesign --force --deep --sign - "$BUNDLE"
codesign --verify --deep --strict "$BUNDLE"

mkdir -p "$ROOT/dist"
rm -rf "$ROOT/dist/$APP.app" "$ROOT/dist/Diamenciki-3D-mac.zip"
ditto -c -k --keepParent "$BUNDLE" "$ROOT/dist/Diamenciki-3D-mac.zip"
ditto "$BUNDLE" "$ROOT/dist/$APP.app"
echo "Gotowe: $ROOT/dist/$APP.app oraz $ROOT/dist/Diamenciki-3D-mac.zip"
