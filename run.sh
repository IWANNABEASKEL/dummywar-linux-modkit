#!/usr/bin/env bash
# DummyWar on Linux via Wine or Steam Proton.
#
# Usage:
#   ./DummyWar-Mods.sh                  auto: Proton if found, otherwise Wine
#   ./DummyWar-Mods.sh --wine           force Wine
#   ./DummyWar-Mods.sh --proton         force Proton
#   ./DummyWar-Mods.sh --proton-path /path/to/proton
#   ./DummyWar-Mods.sh --check          launch for ~60 s and verify BepInEx injection
#   ./DummyWar-Mods.sh -- -screen-fullscreen 0 -screen-width 1600 -screen-height 900
#
# Environment:
#   DW_GAME     game directory (defaults to this script's directory)
#   DW_WINE     path to wine
#   DW_PROTON   path to the proton script
#   DW_PREFIX   prefix directory (default: ~/.local/share/dummywar-linux)
set -uo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
GAME="${DW_GAME:-$SCRIPT_DIR}"
PROFILE="${DW_FORCE_PROFILE:-}"
RUNNER="auto"
PROTON_BIN="${DW_PROTON:-}"
CHECK=0
EXTRA=()

usage() { sed -n '2,20p' "${BASH_SOURCE[0]}"; }

while [ $# -gt 0 ]; do
  case "$1" in
    --wine) RUNNER="wine" ;;
    --proton) RUNNER="proton" ;;
    --proton-path) PROTON_BIN="${2:-}"; RUNNER="proton"; shift ;;
    --game) GAME="${2:-}"; shift ;;
    --check) CHECK=1 ;;
    -h|--help) usage; exit 0 ;;
    --) shift; EXTRA+=("$@"); break ;;
    *) EXTRA+=("$1") ;;
  esac
  shift
done

if [ ! -f "$GAME/DummyWar.exe" ]; then
  echo "DummyWar.exe not found in: $GAME" >&2
  echo "Set the game folder: DW_GAME=/path/to/game $0" >&2
  exit 1
fi

[ -z "$PROFILE" ] && PROFILE="$(cat "$GAME/dwkit/profile.txt" 2>/dev/null || echo bepinex)"
[ "$PROFILE" = "dwmp" ] && EXTRA+=("--doorstop-enabled" "true")

BASE="${XDG_DATA_HOME:-$HOME/.local/share}/dummywar-linux"
mkdir -p "$BASE" "$GAME/dwkit"
LOG="$GAME/dwkit/last-run.log"
BEPLOG="$GAME/BepInEx/LogOutput.log"

find_proton() {
  [ -n "${PROTON_BIN:-}" ] && [ -x "$PROTON_BIN" ] && { echo "$PROTON_BIN"; return 0; }
  local roots=(
    "$HOME/.steam/steam/steamapps/common"
    "$HOME/.local/share/Steam/steamapps/common"
    "$HOME/.steam/root/steamapps/common"
    "/run/media/$USER"/*/SteamLibrary/steamapps/common
    "/media/$USER"/*/SteamLibrary/steamapps/common
  )
  local best="" r p
  for r in "${roots[@]}"; do
    [ -d "$r" ] || continue
    for p in "$r"/Proton*/proton; do
      [ -x "$p" ] && best="$p"
    done
  done
  [ -n "$best" ] && echo "$best"
}

if [ "$RUNNER" = "auto" ]; then
  P="$(find_proton || true)"
  if [ -n "$P" ]; then RUNNER="proton"; else RUNNER="wine"; fi
fi

echo "DummyWar Linux ModKit"
echo "  game:    $GAME"
echo "  profile: $PROFILE"
echo "  runner:  $RUNNER"
echo "  log:     $LOG"
echo

cd "$GAME" || exit 1
[ "$CHECK" = "1" ] && [ -f "$BEPLOG" ] && mv -f "$BEPLOG" "$BEPLOG.prev" 2>/dev/null

run_game() { # $@ = command
  if [ "$CHECK" = "1" ]; then
    if command -v timeout >/dev/null 2>&1; then
      timeout 75 "$@"
    else
      "$@" &
      local pid=$!
      sleep 75
      kill "$pid" 2>/dev/null
      wait "$pid" 2>/dev/null
    fi
  else
    "$@"
  fi
}

if [ "$RUNNER" = "proton" ]; then
  [ -z "$PROTON_BIN" ] && PROTON_BIN="$(find_proton || true)"
  if [ -z "$PROTON_BIN" ] || [ ! -x "$PROTON_BIN" ]; then
    echo "Proton not found. Pass --proton-path /path/to/proton or install Steam + Proton." >&2
    exit 1
  fi
  export STEAM_COMPAT_CLIENT_INSTALL_PATH="${STEAM_COMPAT_CLIENT_INSTALL_PATH:-$HOME/.steam/steam}"
  export STEAM_COMPAT_DATA_PATH="${DW_PREFIX:-$BASE/proton-prefix}"
  mkdir -p "$STEAM_COMPAT_DATA_PATH"
  export WINEDLLOVERRIDES="winhttp=n,b"
  export WINEDEBUG="${WINEDEBUG:--all}"
  run_game "$PROTON_BIN" run "$GAME/DummyWar.exe" "${EXTRA[@]}" 2>&1 | tee "$LOG"
  rc=${PIPESTATUS[0]}
else
  WINE_BIN="${DW_WINE:-}"
  [ -z "$WINE_BIN" ] && WINE_BIN="$(command -v wine || command -v wine64 || true)"
  if [ -z "$WINE_BIN" ]; then
    echo "Wine not found. Install it:  sudo apt install wine64   (or use Proton)" >&2
    exit 1
  fi
  export WINEPREFIX="${DW_PREFIX:-$BASE/wine-prefix}"
  mkdir -p "$WINEPREFIX"
  export WINEDLLOVERRIDES="winhttp=n,b"
  export WINEDEBUG="${WINEDEBUG:--all}"
  if [ ! -f "$WINEPREFIX/drive_c/windows/system32/d3d11.dll" ]; then
    echo "Warning: DXVK does not look installed in this prefix."
    echo "  sudo apt install winetricks && winetricks dxvk"
    echo "  or use Proton: $0 --proton"
    echo
  fi
  run_game "$WINE_BIN" "$GAME/DummyWar.exe" "${EXTRA[@]}" 2>&1 | tee "$LOG"
  rc=${PIPESTATUS[0]}
fi

if [ "$CHECK" = "1" ]; then
  echo
  if [ -f "$BEPLOG" ] && grep -qi "BepInEx" "$BEPLOG"; then
    echo "CHECK: OK - BepInEx injected."
    grep -m1 -i "BepInEx.*5\." "$BEPLOG" 2>/dev/null || true
    plugins="$(find "$GAME/BepInEx/plugins" -name '*.dll' 2>/dev/null | wc -l)"
    echo "CHECK: plugin DLLs found: $plugins"
    echo "If the game window did not appear, it is a graphics/DXVK problem, not a loader problem."
  else
    echo "CHECK: FAILED - no BepInEx log. Most likely the loader did not inject."
    echo "  1) doorstop_config.ini must contain: enabled = true and BepInEx\\core\\BepInEx.Preloader.dll"
    echo "  2) WINEDLLOVERRIDES must contain winhttp=n,b (the launcher sets it)"
    echo "  3) try Proton: $0 --proton --check"
    echo "  Log tail:"
    [ -f "$LOG" ] && tail -20 "$LOG"
  fi
fi

exit "${rc:-0}"
