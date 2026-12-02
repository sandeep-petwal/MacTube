#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=${1#v}
[[ "$version" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]]
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
arch=$(uname -m)
case "$arch" in
    arm64) deno_arch=aarch64 ;;
    x86_64) deno_arch=x86_64 ;;
    *) exit 1 ;;
esac
fetch() { curl --fail --location --retry 3 "$1" -o "$2"; }
python3 -m venv "$work/venv"
"$work/venv/bin/pip" install -r requirements.txt pyinstaller
"$work/venv/bin/pyinstaller" --windowed --noconfirm --name 'MacTube Pro' --collect-data qtawesome --distpath "$work/dist" --workpath "$work/build" --specpath "$work" mactube.py
app="$work/dist/MacTube Pro.app"
tools="$app/Contents/MacOS/tools"
mkdir -p "$tools"
fetch https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp_macos "$tools/yt-dlp"
fetch "https://github.com/denoland/deno/releases/download/v2.6.0/deno-$deno_arch-apple-darwin.zip" "$work/deno.zip"
unzip -q "$work/deno.zip" -d "$tools"
# Link LAME statically so MP3 export works without Homebrew on the user's Mac.
fetch https://deb.debian.org/debian/pool/main/l/lame/lame_3.100.orig.tar.gz "$work/lame.tar.gz"
tar xf "$work/lame.tar.gz" -C "$work"
(
    cd "$work/lame-3.100"
    ./configure --prefix="$work/lame" --disable-shared --enable-static --disable-frontend --disable-decoder --build="$(uname -m | sed 's/arm64/aarch64/')-apple-darwin"
    make -j"$(sysctl -n hw.ncpu)"
    make install
)
fetch https://ffmpeg.org/releases/ffmpeg-7.1.1.tar.xz "$work/ffmpeg.tar.xz"
tar xf "$work/ffmpeg.tar.xz" -C "$work"
(
    cd "$work/ffmpeg-7.1.1"
    ./configure --enable-libmp3lame --extra-cflags="-I$work/lame/include" --extra-ldflags="-L$work/lame/lib" --disable-autodetect --disable-doc --disable-debug --disable-ffplay --disable-x86asm
    make -j"$(sysctl -n hw.ncpu)" ffmpeg ffprobe
    cp ffmpeg ffprobe "$tools/"
)
chmod +x "$tools/"*
for tool in ffmpeg ffprobe; do "$tools/$tool" -version >/dev/null; done
"$tools/yt-dlp" --version
"$tools/deno" --version
/usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $version" "$app/Contents/Info.plist"
codesign --force --deep --sign - "$app"
codesign --verify --deep --strict "$app"
mkdir -p dist "$work/image"
mv "$app" "$work/image/"
ln -s /Applications "$work/image/Applications"
hdiutil create -quiet -ov -format UDZO -volname 'MacTube Pro' -srcfolder "$work/image" "dist/MacTube-Pro-$version-$arch.dmg"
