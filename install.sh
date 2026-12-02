#!/usr/bin/env bash
# DummyWar Linux ModKit - installer.
# Installs BepInEx 5.4.23.6 x64 and the dwmod manager into the game folder.
# Original loader files are backed up to dwkit/backup/ and restored by the dwmp profile.
set -euo pipefail

KIT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
GAME=""
INSTALL_BEPINEX=1
QUIET="${DW_INSTALL_QUIET:-0}"

usage() {
  cat <<EOF
Usage: $0 /path/to/DummyWar [--no-bepinex]

  /path/to/DummyWar   folder containing DummyWar.exe
  --no-bepinex        do not install BepInEx (manager and launchers only)

Environment:
  BEPINEX_SRC         folder that contains BepInEx/ (default: this kit)
EOF
}

while [ $# -gt 0 ]; do
  case "$1" in
    -h|--help) usage; exit 0 ;;
    --no-bepinex) INSTALL_BEPINEX=0 ;;
    -*) echo "Unknown option: $1" >&2; usage >&2; exit 2 ;;
    *)
      if [ -z "$GAME" ]; then GAME="$1"; else echo "Extra argument: $1" >&2; exit 2; fi ;;
  esac
  shift
done

[ -n "$GAME" ] || { usage >&2; exit 2; }
GAME="$(cd -- "$GAME" && pwd)" || { echo "Folder not found: $GAME" >&2; exit 1; }
SRC="${BEPINEX_SRC:-$KIT_DIR}"

[ -f "$GAME/DummyWar.exe" ] || { echo "No DummyWar.exe in: $GAME" >&2; exit 1; }
[ -d "$GAME/DummyWar_Data" ] || { echo "No DummyWar_Data in: $GAME (is this the game folder?)" >&2; exit 1; }
[ -w "$GAME" ] || { echo "No write permission in: $GAME" >&2; exit 1; }

echo "DummyWar Linux ModKit"
echo "  kit:  $KIT_DIR"
echo "  game: $GAME"
echo

mkdir -p "$GAME/dwkit/backup" "$GAME/dwkit/cache"

# --- back up the original loader once ---
for f in winhttp.dll doorstop_config.ini .doorstop_version; do
  if [ -f "$GAME/$f" ] && [ ! -f "$GAME/dwkit/backup/$f.orig" ]; then
    cp -p "$GAME/$f" "$GAME/dwkit/backup/$f.orig"
    echo "  backed up: $f"
  fi
done

# --- BepInEx ---
if [ "$INSTALL_BEPINEX" = "1" ]; then
  if [ ! -d "$SRC/BepInEx/core" ]; then
    echo "BepInEx files not found in: $SRC/BepInEx/core" >&2
    echo "Run setup.sh (it downloads BepInEx) or set BEPINEX_SRC." >&2
    exit 1
  fi
  mkdir -p "$GAME/BepInEx/plugins" "$GAME/BepInEx/config"
  rm -rf "$GAME/BepInEx/core"
  cp -a "$SRC/BepInEx/core" "$GAME/BepInEx/core"
  if [ -d "$SRC/BepInEx/plugins" ]; then
    cp -a "$SRC/BepInEx/plugins/." "$GAME/BepInEx/plugins/" 2>/dev/null || true
  fi
  cp -f "$SRC/winhttp.dll"        "$GAME/winhttp.dll"
  cp -f "$SRC/doorstop_config.ini" "$GAME/doorstop_config.ini"
  cp -f "$SRC/.doorstop_version"   "$GAME/.doorstop_version"
  echo "  installed BepInEx 5.4.23.6 x64"
else
  echo "  BepInEx skipped (--no-bepinex)"
fi

# --- manager and launchers ---
cp -f "$KIT_DIR/dwmod.py" "$GAME/dwmod.py"
cat > "$GAME/dwmod" <<'EOF'
#!/usr/bin/env bash
exec python3 "$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)/dwmod.py" "$@"
EOF
chmod +x "$GAME/dwmod"

# keep a BepInEx copy for reinstall / profile switching
if [ "$INSTALL_BEPINEX" = "1" ]; then
  mkdir -p "$GAME/dwkit/bepinex"
  rm -rf "$GAME/dwkit/bepinex/BepInEx"
  cp -a "$SRC/BepInEx" "$GAME/dwkit/bepinex/BepInEx"
  cp -f "$SRC/winhttp.dll" "$SRC/doorstop_config.ini" "$SRC/.doorstop_version" "$GAME/dwkit/bepinex/"
fi

cp -f "$KIT_DIR/run.sh" "$GAME/DummyWar-Mods.sh"
cat > "$GAME/DummyWar-Vanilla.sh" <<'EOF'
#!/usr/bin/env bash
# Launch with the original loader (DWMP/vanilla). BepInEx mods are not loaded.
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
DW_FORCE_PROFILE=dwmp exec "$here/DummyWar-Mods.sh" "$@"
EOF
chmod +x "$GAME/DummyWar-Mods.sh" "$GAME/DummyWar-Vanilla.sh"

# --- config ---
if command -v python3 >/dev/null 2>&1; then
  python3 - "$GAME" <<'PY'
import json, os, sys
game = sys.argv[1]
p = os.path.join(game, "dwkit", "config.json")
try:
    data = json.load(open(p, encoding="utf-8"))
except Exception:
    data = {}
data.update({"game_dir": game, "kit_version": "1.0.0"})
with open(p, "w", encoding="utf-8") as f:
    json.dump(data, f, ensure_ascii=False, indent=2)
PY
else
  printf '{"game_dir": "%s", "kit_version": "1.0.0"}\n' "$GAME" > "$GAME/dwkit/config.json"
fi

echo bepinex > "$GAME/dwkit/profile.txt"

if [ -f "$KIT_DIR/README.md" ]; then
  cp -f "$KIT_DIR/README.md" "$GAME/dwkit/README.md"
fi

if [ "$QUIET" = "1" ]; then
  echo "Done."
  exit 0
fi

echo
echo "Done."
echo
echo "Next:"
echo "  cd \"$GAME\""
echo "  ./dwmod list                 # mod catalogue"
echo "  ./dwmod install 1            # install a mod by number"
echo "  ./DummyWar-Mods.sh           # launch with mods"
echo
echo "If Wine fails, use Proton or install DXVK."
echo "Diagnostics: ./dwmod doctor"
