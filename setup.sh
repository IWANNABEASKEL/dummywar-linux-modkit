#!/usr/bin/env bash
# One-command installer: finds DummyWar, downloads BepInEx, installs the mod kit.
#
# Usage:
#   ./setup.sh                     detect the game folder and install
#   ./setup.sh /path/to/DummyWar   explicit game folder
#   ./setup.sh --yes               no prompts
#   ./setup.sh --no-bepinex        only the mod manager and launchers
#   ./setup.sh --desktop           also add a menu shortcut (Linux)
set -uo pipefail

KIT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
BEPINEX_VERSION="5.4.23.6"
BEPINEX_ZIP_SHA256="6c57a714a892efb4e9e1fef63d608a3391f30ec984031c465404e4ee381a0755"
BEPINEX_URL="https://github.com/BepInEx/BepInEx/releases/download/v${BEPINEX_VERSION}/BepInEx_win_x64_${BEPINEX_VERSION}.zip"
CACHE="$KIT_DIR/.cache"

GAME=""
ASSUME_YES=0
WITH_BEPINEX=1
WITH_DESKTOP=0
for arg in "$@"; do
  case "$arg" in
    --yes|-y) ASSUME_YES=1 ;;
    --no-bepinex) WITH_BEPINEX=0 ;;
    --desktop) WITH_DESKTOP=1 ;;
    -h|--help) sed -n '2,10p' "${BASH_SOURCE[0]}"; exit 0 ;;
    -*) echo "Unknown option: $arg" >&2; exit 2 ;;
    *) [ -z "$GAME" ] && GAME="$arg" || { echo "Extra argument: $arg" >&2; exit 2; } ;;
  esac
done

say()  { printf '%s\n' "$*"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

need_cmd() {
  command -v "$1" >/dev/null 2>&1 || fail "required command not found: $1"
}

# ---------------------------------------------------------------- find game
find_game_dirs() {
  local roots=(
    "$HOME/Games" "$HOME/games" "$HOME/Downloads" "$HOME/Desktop"
    "$HOME/.local/share/Steam/steamapps/common"
    "$HOME/.steam/steam/steamapps/common"
    "/run/media/$USER" "/media/$USER" "/mnt"
  )
  local r
  for r in "${roots[@]}"; do
    [ -d "$r" ] || continue
    find "$r" -maxdepth 4 -type f -iname "DummyWar.exe" 2>/dev/null | while read -r exe; do
      dirname "$exe"
    done
  done
}

if [ -z "$GAME" ]; then
  say "Looking for DummyWar..."
  mapfile -t FOUND < <(find_game_dirs | sort -u)
  if [ "${#FOUND[@]}" -eq 1 ]; then
    GAME="${FOUND[0]}"
    say "Found: $GAME"
  elif [ "${#FOUND[@]}" -gt 1 ]; then
    say "Several installations found:"
    for i in "${!FOUND[@]}"; do printf '  %d) %s\n' "$((i+1))" "${FOUND[$i]}"; done
    if [ "$ASSUME_YES" = "1" ]; then
      GAME="${FOUND[0]}"
      say "Using: $GAME"
    else
      read -r -p "Choose [1-${#FOUND[@]}]: " pick
      GAME="${FOUND[$((pick-1))]:-}"
    fi
  fi
  if [ -z "$GAME" ]; then
    if [ "$ASSUME_YES" = "1" ]; then
      fail "game folder not found; pass it as an argument"
    fi
    read -r -p "Path to the DummyWar folder (where DummyWar.exe is): " GAME
  fi
fi

GAME="${GAME%/}"
[ -f "$GAME/DummyWar.exe" ] || fail "DummyWar.exe not found in: $GAME"
[ -d "$GAME/DummyWar_Data" ] || fail "DummyWar_Data not found in: $GAME"
GAME="$(cd -- "$GAME" && pwd)"
[ -w "$GAME" ] || fail "no write permission in: $GAME"

say ""
say "DummyWar Linux ModKit setup"
say "  kit:  $KIT_DIR"
say "  game: $GAME"
say ""

# ---------------------------------------------------------------- BepInEx
BEPINEX_SRC=""
if [ "$WITH_BEPINEX" = "1" ]; then
  if [ -f "$KIT_DIR/BepInEx/core/BepInEx.Preloader.dll" ]; then
    BEPINEX_SRC="$KIT_DIR"
    say "Using the bundled BepInEx."
  else
    need_cmd curl
    need_cmd sha256sum
    need_cmd unzip
    mkdir -p "$CACHE"
    zip="$CACHE/BepInEx_win_x64_${BEPINEX_VERSION}.zip"
    if [ ! -f "$zip" ] || [ "$(sha256sum "$zip" | cut -d' ' -f1)" != "$BEPINEX_ZIP_SHA256" ]; then
      say "Downloading BepInEx ${BEPINEX_VERSION}..."
      curl -fsSL --retry 3 --connect-timeout 20 -o "$zip.part" "$BEPINEX_URL" \
        || fail "download failed: $BEPINEX_URL"
      mv -f "$zip.part" "$zip"
    fi
    got="$(sha256sum "$zip" | cut -d' ' -f1)"
    [ "$got" = "$BEPINEX_ZIP_SHA256" ] || fail "BepInEx checksum mismatch (expected $BEPINEX_ZIP_SHA256, got $got)"
    rm -rf "$CACHE/bepinex"
    mkdir -p "$CACHE/bepinex"
    unzip -q "$zip" -d "$CACHE/bepinex" || fail "cannot unpack BepInEx"
    [ -f "$CACHE/bepinex/BepInEx/core/BepInEx.Preloader.dll" ] || fail "unexpected BepInEx archive layout"
    BEPINEX_SRC="$CACHE/bepinex"
    say "BepInEx ${BEPINEX_VERSION} verified."
  fi
fi

# ---------------------------------------------------------------- install
if [ -n "$BEPINEX_SRC" ]; then
  DW_INSTALL_QUIET=1 BEPINEX_SRC="$BEPINEX_SRC" bash "$KIT_DIR/install.sh" "$GAME"
else
  DW_INSTALL_QUIET=1 bash "$KIT_DIR/install.sh" "$GAME" --no-bepinex
fi

# ---------------------------------------------------------------- shortcut
if [ "$WITH_DESKTOP" = "1" ]; then
  apps="$HOME/.local/share/applications"
  mkdir -p "$apps"
  cat > "$apps/dummywar-modkit.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=DummyWar (mods)
Comment=Launch DummyWar with BepInEx mods via Wine/Proton
Exec="$GAME/DummyWar-Mods.sh"
Path=$GAME
Icon=applications-games
Terminal=false
Categories=Game;
EOF
  say "Menu shortcut added: $apps/dummywar-modkit.desktop"
fi

say ""
say "Next:"
say "  cd \"$GAME\""
say "  ./dwmod list          # browse mods"
say "  ./dwmod install 1     # install one"
say "  ./DummyWar-Mods.sh    # play"
say "  ./DummyWar-Mods.sh --check   # verify that BepInEx injects"
say ""
say "Requirements: Steam Proton or Wine 9+, a working Vulkan driver."
