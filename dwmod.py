#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
dwmod - DummyWar mod manager for the Linux edition (Wine/Proton + BepInEx 5).

Catalogue source: https://www.dummywar.dev/api/community
It never runs mods: it only downloads archives and unpacks them into BepInEx/plugins.

Commands:
  list [--page N] [--sort newest|liked|popular|updated] [--tag TAG] [--version VER]
  search <text> [--page N]
  info <id|index|title>
  install <id|index|title> [--yes] [--keep-archive]
  installed
  remove <id|index|title>
  update [--yes]
  bepinex                 install/reinstall BepInEx from the kit
  profile [bepinex|dwmp]  switch the loader
  doctor                  diagnostics
  log [lines]             tail BepInEx/LogOutput.log
  config [--game DIR]     show/set the game folder

Requires Python 3.8+ and internet access. Standard library only.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
import zipfile

API = "https://www.dummywar.dev/api/community"
SITE = "https://www.dummywar.dev"
UA = "DummyWar-Linux-ModKit/1.0 (+https://www.dummywar.dev/mods)"
KIT_VERSION = "1.0.0"

CONFIG_DIR = os.path.join(os.path.expanduser("~"), ".config", "dummywar-linux")
CONFIG_FILE = os.path.join(CONFIG_DIR, "config.json")


# ---------------------------------------------------------------- helpers

def eprint(*a):
    print(*a, file=sys.stderr)


def human(n):
    try:
        n = int(n)
    except Exception:
        return str(n)
    for unit in ("", "K", "M", "G"):
        if n < 1000 or unit == "G":
            return f"{n:.0f}{unit}" if unit == "" else f"{n:.1f}{unit}"
        n /= 1000.0
    return str(n)


def ago(ms):
    try:
        d = max(0, int(time.time() - ms / 1000))
    except Exception:
        return "?"
    for name, sec in (("d", 86400), ("h", 3600), ("m", 60)):
        if d >= sec:
            return f"{d // sec}{name} ago"
    return "just now"


def die(msg, code=1):
    eprint("Error: " + msg)
    sys.exit(code)


def http_json(url, timeout=30):
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as ex:
        die(f"HTTP {ex.code} while requesting {url}")
    except urllib.error.URLError as ex:
        die(f"cannot reach dummywar.dev: {ex.reason}")
    except json.JSONDecodeError:
        die("server did not return JSON - the site may have changed")


def http_download(url, dest, timeout=120):
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r, open(dest, "wb") as f:
            final = r.geturl()
            total = r.headers.get("Content-Length")
            total = int(total) if total and total.isdigit() else 0
            done = 0
            while True:
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                done += len(chunk)
                if total and sys.stdout.isatty():
                    pct = done * 100 // total
                    sys.stdout.write(f"\r  {pct:3d}%  {human(done)} / {human(total)}")
                    sys.stdout.flush()
            if total and sys.stdout.isatty():
                sys.stdout.write("\n")
            return final
    except urllib.error.HTTPError as ex:
        die(f"HTTP {ex.code} while downloading {url}")
    except urllib.error.URLError as ex:
        die(f"download failed: {ex.reason}")


# ---------------------------------------------------------------- config

def load_config():
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}


def save_config(cfg):
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False, indent=2)


def kit_dir():
    return os.path.dirname(os.path.abspath(__file__))


def bepinex_src(game):
    """Where to take BepInEx files from: the dwkit/bepinex backup or a clean kit next to the script."""
    alt = os.path.join(game, "dwkit", "bepinex")
    if os.path.isfile(os.path.join(alt, "BepInEx", "core", "BepInEx.Preloader.dll")):
        return alt
    if os.path.isfile(os.path.join(kit_dir(), "BepInEx", "core", "BepInEx.Preloader.dll")):
        return kit_dir()
    die("BepInEx files not found: reinstall the kit via install.sh")


def copy_loader_files(src_root, game):
    """Copies winhttp/doorstop/.doorstop_version, skipping copies of a file onto itself."""
    for f in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
        s = os.path.join(src_root, f)
        d = os.path.join(game, f)
        if not os.path.isfile(s):
            continue
        try:
            if os.path.samefile(s, d):
                continue
        except OSError:
            pass
        shutil.copy2(s, d)


def find_game(args_game=None, required=True):
    candidates = []
    if args_game:
        candidates.append(args_game)
    env = os.environ.get("DW_GAME")
    if env:
        candidates.append(env)
    cfg = load_config()
    if cfg.get("game_dir"):
        candidates.append(cfg["game_dir"])
    # the script may live directly in the game folder
    candidates.append(kit_dir())
    candidates.append(os.getcwd())
    for c in candidates:
        c = os.path.abspath(os.path.expanduser(c))
        if os.path.isfile(os.path.join(c, "DummyWar.exe")):
            return c
    if required:
        die("game folder with DummyWar.exe not found.\n"
            "Specify it:  dwmod --game /path/to/DummyWar config --game /path/to/DummyWar\n"
            "or set the DW_GAME environment variable.")
    return None


def ledger_path(game):
    return os.path.join(game, "dwkit", "installed.json")


def load_ledger(game):
    try:
        with open(ledger_path(game), "r", encoding="utf-8") as f:
            data = json.load(f)
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return {"mods": {}}


def save_ledger(game, data):
    p = ledger_path(game)
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, p)


# ---------------------------------------------------------------- API

def api_mods(page=0, limit=25, q=None, tag=None, version=None, sort=None):
    params = {"limit": str(limit), "offset": str(page * limit)}
    if q:
        params["q"] = q
    if tag:
        params["tag"] = tag
    if version:
        params["version"] = version
    if sort:
        params["sort"] = sort
    return http_json(API + "/mods?" + urllib.parse.urlencode(params))


def api_mod(mod_id):
    return http_json(API + "/mods/" + urllib.parse.quote(mod_id))


def print_mods(data, offset_nums=True):
    items = data.get("items", [])
    if not items:
        print("Nothing found.")
        return
    for i, m in enumerate(items, 1):
        num = f"{i:2d}. " if offset_nums else "    "
        name = m.get("title", "?")
        print(f"{num}{name}")
        print(f"    id={m.get('id')}")
        print(f"    {m.get('summary','')[:150]}")
        print(f"    game version: {m.get('version','?')} · author: {m.get('author',{}).get('username','?')} "
              f"· ↓{human(m.get('downloads',0))} · ♥{human(m.get('likes',0))} · updated {ago(m.get('updatedAt',0))}")
        print()


def resolve_mod(ref, game=None):
    """Accepts a UUID, its prefix, a number from the last list, or part of the title."""
    ref = str(ref).strip()
    # exact id
    if re.fullmatch(r"[0-9a-fA-F-]{36}", ref):
        try:
            return api_mod(ref)
        except SystemExit:
            pass
    # id prefix
    if re.fullmatch(r"[0-9a-fA-F-]{6,35}", ref):
        page = api_mods(limit=100)
        for m in page.get("items", []):
            if m["id"].lower().startswith(ref.lower()):
                return api_mod(m["id"])
    # index from the last list
    if ref.isdigit():
        idx = int(ref)
        last = os.path.join(CONFIG_DIR, "last_list.json")
        if os.path.exists(last):
            try:
                with open(last, "r", encoding="utf-8") as f:
                    items = json.load(f).get("items", [])
                if 1 <= idx <= len(items):
                    return api_mod(items[idx - 1]["id"])
            except Exception:
                pass
    # title search
    data = api_mods(q=ref, limit=25)
    exact = [m for m in data.get("items", []) if ref.lower() in m.get("title", "").lower()]
    if len(exact) == 1:
        return api_mod(exact[0]["id"])
    if exact:
        print("Several mods found, please narrow down (id or number):\n")
        print_mods({"items": exact})
        sys.exit(2)
    die(f"mod {ref} not found")


# ---------------------------------------------------------------- archive installation

def safe_names(zf):
    for info in zf.infolist():
        name = info.filename.replace("\\", "/")
        while name.startswith("./"):
            name = name[2:]
        if not name or name.endswith("/"):
            continue
        if name.startswith("__MACOSX/") or "/__MACOSX/" in name or name.endswith(".DS_Store"):
            continue
        parts = [p for p in name.split("/") if p and p != "."]
        if ".." in parts:
            raise ValueError("archive contains an unsafe path: " + name)
        yield info, "/".join(parts)


def common_root(paths):
    roots = {p.split("/")[0] for p in paths}
    return paths[0].split("/")[0] if len(roots) == 1 and all("/" in p for p in paths) else None


def is_bundle_of_files(paths):
    top = {p.split("/")[0].lower() for p in paths}
    markers = {"bepinex", "dummywar_data", "monobleedingedge", "dummywar.exe"}
    return bool(top & markers)


def extract_to(zf, target, strip_root=None):
    os.makedirs(target, exist_ok=True)
    n = 0
    for info, name in safe_names(zf):
        if strip_root:
            if not name.startswith(strip_root + "/"):
                continue
            name = name[len(strip_root) + 1:]
        if not name:
            continue
        dest = os.path.abspath(os.path.join(target, *name.split("/")))
        if os.path.commonpath([dest, os.path.abspath(target)]) != os.path.abspath(target):
            raise ValueError("path escapes the target folder: " + name)
        if info.is_dir():
            os.makedirs(dest, exist_ok=True)
            continue
        os.makedirs(os.path.dirname(dest), exist_ok=True)
        with zf.open(info, "r") as src, open(dest, "wb") as out:
            shutil.copyfileobj(src, out, 1024 * 1024)
        n += 1
    return n


def sanitize(name):
    name = re.sub(r"[^\w\- .()\[\]]+", "", name, flags=re.UNICODE).strip(" .")
    return name[:80] or "mod"


ARCHIVE_EXT = {".zip", ".rar", ".7z"}


def extract_any(archive, dest):
    """Extracts zip/rar/7z into dest using every available tool."""
    ext = os.path.splitext(archive)[1].lower()
    if ext == ".zip" and zipfile.is_zipfile(archive):
        try:
            with zipfile.ZipFile(archive) as zf:
                return extract_to(zf, dest) > 0
        except Exception:
            return False
    cmds = []
    if ext in (".rar", ".7z"):
        for tool, args in (
            ("7z", ["x", "-y", "-o" + dest, archive]),
            ("7zz", ["x", "-y", "-o" + dest, archive]),
            ("7za", ["x", "-y", "-o" + dest, archive]),
            ("unrar", ["x", "-o+", "-y", archive, dest + os.sep]),
            ("bsdtar", ["-xf", archive, "-C", dest]),
        ):
            exe = shutil.which(tool)
            if exe:
                cmds.append([exe] + args)
    for cmd in cmds:
        try:
            r = subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if r.returncode == 0 and os.listdir(dest):
                return True
        except Exception:
            continue
    return False


def move_contents(src, dst, skip=()):
    moved = 0
    for name in os.listdir(src):
        if name in skip:
            continue
        s = os.path.join(src, name)
        d = os.path.join(dst, name)
        if os.path.isdir(s) and os.path.isdir(d):
            for n2 in os.listdir(s):
                s2, d2 = os.path.join(s, n2), os.path.join(d, n2)
                if os.path.isdir(s2) and os.path.isdir(d2):
                    shutil.rmtree(d2)
                elif os.path.isfile(d2):
                    os.unlink(d2)
                shutil.move(s2, d2)
                moved += 1
        else:
            if os.path.isdir(d):
                shutil.rmtree(d)
            elif os.path.isfile(d):
                os.unlink(d)
            shutil.move(s, d)
            moved += 1
    return moved


def expand_nested_archives(root, depth=2):
    """Expands nested zip/rar/7z archives that mods sometimes contain."""
    left = []
    for _ in range(depth):
        arcs = []
        for dp, _dn, fn in os.walk(root):
            for f in fn:
                if os.path.splitext(f)[1].lower() in ARCHIVE_EXT:
                    arcs.append(os.path.join(dp, f))
        if not arcs:
            return []
        progress = False
        for arc in arcs:
            dest_dir = os.path.dirname(arc)
            tmp = tempfile.mkdtemp(prefix="dwmod_", dir=dest_dir)
            if extract_any(arc, tmp):
                # a single top-level folder: lift its contents up
                entries = os.listdir(tmp)
                if len(entries) == 1 and os.path.isdir(os.path.join(tmp, entries[0])):
                    inner = os.path.join(tmp, entries[0])
                    move_contents(inner, dest_dir, skip={os.path.basename(arc)})
                else:
                    move_contents(tmp, dest_dir, skip={os.path.basename(arc)})
                shutil.rmtree(tmp, ignore_errors=True)
                try:
                    os.unlink(arc)
                except OSError:
                    pass
                print(f"  expanded nested archive: {os.path.basename(arc)}")
                progress = True
            else:
                shutil.rmtree(tmp, ignore_errors=True)
                left.append(arc)
        if not progress:
            break
    return left


def install_mod(mod, game, assume_yes=False, keep_archive=False):
    title = mod.get("title", "mod")
    mid = mod.get("id", "")
    print(f"\n=== {title}")
    print(f"    game version: {mod.get('version','?')} · {human(mod.get('downloads',0))} downloads")

    deps = (mod.get("dependencies") or "").strip()
    if deps and deps.lower() not in ("none", "нет", "нету", "-", "no"):
        print("\nDependencies (according to the author):")
        for line in deps.splitlines():
            if line.strip():
                print("   * " + line.strip())

    if mod.get("external"):
        url = mod.get("downloadUrl") or f"{SITE}/mods/view/{mid}"
        print("\nThis mod is not hosted on dummywar.dev. The author provides:")
        print("   " + url)
        print("Download it manually (it is often an exe launcher, not a BepInEx plugin).")
        return False

    cache = os.path.join(game, "dwkit", "cache")
    os.makedirs(cache, exist_ok=True)
    zpath = os.path.join(cache, sanitize(title) + ".zip")

    print("\nDownloading...")
    url = f"{SITE}/community-download/{mid}"
    http_download(url, zpath)

    if not zipfile.is_zipfile(zpath):
        os.unlink(zpath)
        die("downloaded file is not a ZIP - it may be an exe launcher or a stub page")

    plugins = os.path.join(game, "BepInEx", "plugins")
    os.makedirs(plugins, exist_ok=True)

    with zipfile.ZipFile(zpath) as zf:
        paths = [n for _, n in safe_names(zf)]
        if not paths:
            die("the archive is empty")

        top_level = sorted({p.split("/")[0] for p in paths})
        print("\nArchive contents (top level):")
        for t in top_level[:12]:
            print("   " + t)
        if len(top_level) > 12:
            print(f"   ... and {len(top_level)-12} more")

        if is_bundle_of_files(paths):
            target = game
            strip = None
            if "dummywar.exe" in {t.lower() for t in top_level}:
                target = game
            print("\nMode: mod files go into the game root (the archive contains a game/BepInEx layout).")
        else:
            root = common_root(paths)
            strip = root if root and len(paths) > 1 else None
            target = os.path.join(plugins, sanitize(title))
            print(f"\nMode: BepInEx plugin -> {os.path.relpath(target, game)}")

        if os.path.isdir(target) and target != game:
            shutil.rmtree(target)

        print("Extracting...")
        count = extract_to(zf, target, strip_root=strip)
        if count == 0:
            die("no files found in the archive (folders only?)")

    left = expand_nested_archives(target)
    if left:
        print("\n  Warning: could not extract nested archive:")
        for p in left:
            print("   " + os.path.relpath(p, game))
        print("  Install p7zip-full/unrar and run install again,")
        print("  or unpack it manually into the plugin folder.")

    ledger = load_ledger(game)
    ledger["mods"][mid] = {
        "title": title,
        "version": mod.get("version", ""),
        "updatedAt": mod.get("updatedAt", 0),
        "target": os.path.relpath(target, game).replace(os.sep, "/"),
        "installed_at": int(time.time()),
    }
    save_ledger(game, ledger)

    if not keep_archive:
        try:
            os.unlink(zpath)
        except OSError:
            pass

    print(f"\nDone: {title} - {count} file(s).")
    print("Launch the game:  ./DummyWar-Mods.sh")
    return True


# ---------------------------------------------------------------- commands

def cmd_list(args):
    data = api_mods(page=args.page, limit=args.limit, q=args.q, tag=args.tag,
                    version=args.version, sort=args.sort)
    total = data.get("total", 0)
    print(f"DummyWar mods - total {total}, page {args.page + 1}\n")
    print_mods(data)
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, "last_list.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)
    if (args.page + 1) * args.limit < total:
        print(f"Next page: dwmod list --page {args.page + 1}")


def cmd_search(args):
    data = api_mods(q=args.query, limit=args.limit)
    print(f"Search: \"{args.query}\" - found {data.get('total',0)}\n")
    print_mods(data)
    os.makedirs(CONFIG_DIR, exist_ok=True)
    with open(os.path.join(CONFIG_DIR, "last_list.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False)


def cmd_info(args):
    mod = resolve_mod(args.ref)
    print(f"\n{mod.get('title')}\n" + "=" * min(60, len(mod.get('title', ''))))
    print(mod.get("summary", ""))
    print(f"\nAuthor: {mod.get('author',{}).get('username','?')}")
    print(f"Game version: {mod.get('version','?')}")
    print(f"Downloads: {human(mod.get('downloads',0))} · likes: {human(mod.get('likes',0))}")
    print(f"Updated: {ago(mod.get('updatedAt',0))}")
    print(f"Page: {SITE}/mods/view/{mod.get('id')}")
    if mod.get("dependencies"):
        print("\nDependencies:\n" + str(mod["dependencies"]).strip())
    body = (mod.get("body") or "").strip()
    if body:
        print("\nDescription:\n" + body[:3000])
        if len(body) > 3000:
            print(f"... ({len(body)-3000} more characters on the mod page)")


def cmd_install(args):
    game = find_game(args.game)
    mod = resolve_mod(args.ref, game)
    if not args.yes:
        ans = input(f"\nInstall {mod.get('title')}? [y/N] ").strip().lower()
        if ans not in ("y", "yes", "д", "да"):
            print("Cancelled.")
            return
    install_mod(mod, game, assume_yes=args.yes, keep_archive=args.keep_archive)


def cmd_installed(args):
    game = find_game(args.game)
    ledger = load_ledger(game)
    mods = ledger.get("mods", {})
    if not mods:
        print("Nothing has been installed via dwmod yet.")
        return
    print("Installed via dwmod:\n")
    for mid, m in sorted(mods.items(), key=lambda kv: kv[1].get("installed_at", 0), reverse=True):
        print(f"  {m.get('title')}  (game {m.get('version','?')})")
        print(f"    id={mid}  →  {m.get('target')}  ·  {ago(int(m.get('installed_at',0))*1000)}")


def cmd_remove(args):
    game = find_game(args.game)
    ledger = load_ledger(game)
    mods = ledger.get("mods", {})
    if not mods:
        print("The list is empty.")
        return
    ref = str(args.ref).lower()
    match = None
    for mid, m in mods.items():
        if mid.lower().startswith(ref) or ref in (m.get("title", "").lower()):
            if match:
                die("several mods match - specify the id")
            match = (mid, m)
    if not match:
        die("not found among installed mods")
    mid, m = match
    target = os.path.join(game, *str(m.get("target", "")).split("/"))
    if m.get("target") not in ("", "."):
        if os.path.isdir(target):
            shutil.rmtree(target)
        elif os.path.isfile(target):
            os.unlink(target)
    del mods[mid]
    save_ledger(game, ledger)
    print(f"Removed: {m.get('title')}")


def cmd_update(args):
    game = find_game(args.game)
    ledger = load_ledger(game)
    mods = ledger.get("mods", {})
    if not mods:
        print("Nothing to update.")
        return
    for mid, m in list(mods.items()):
        try:
            cur = api_mod(mid)
        except SystemExit:
            print(f"  {m.get('title')}: could not fetch data, skipping")
            continue
        old = int(m.get("updatedAt", 0))
        new = int(cur.get("updatedAt", 0))
        if new > old:
            print(f"\nUpdate: {cur.get('title')} ({m.get('version')} -> {cur.get('version')})")
            if args.yes or input("  Install? [y/N] ").strip().lower() in ("y", "yes", "д", "да"):
                install_mod(cur, game, assume_yes=True)
        else:
            print(f"  {m.get('title')}: up to date")


def cmd_bepinex(args):
    game = find_game(args.game)
    src = bepinex_src(game)
    backup = os.path.join(game, "dwkit", "backup")
    os.makedirs(backup, exist_ok=True)
    for f in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
        cur = os.path.join(game, f)
        if os.path.isfile(cur):
            bak = os.path.join(backup, f + ".orig")
            if not os.path.exists(bak):
                shutil.copy2(cur, bak)
    core_dst = os.path.join(game, "BepInEx", "core")
    core_src = os.path.join(src, "BepInEx", "core")
    if os.path.isdir(core_dst):
        shutil.rmtree(core_dst)
    shutil.copytree(core_src, core_dst)
    os.makedirs(os.path.join(game, "BepInEx", "plugins"), exist_ok=True)
    copy_loader_files(src, game)
    print("BepInEx 5.4.23.6 x64 installed into " + game)
    print("Original loader files saved to dwkit/backup/")


def cmd_profile(args):
    game = find_game(args.game)
    if not args.name:
        cfg = os.path.join(game, "dwkit", "profile.txt")
        cur = open(cfg).read().strip() if os.path.exists(cfg) else "bepinex"
        print("Current profile:", cur)
        return
    name = args.name.lower()
    if name not in ("bepinex", "dwmp"):
        die("profile must be bepinex or dwmp")
    kit = bepinex_src(game)
    if name == "bepinex":
        copy_loader_files(kit, game)
        print("BepInEx profile: mods from BepInEx/plugins are enabled.")
    else:
        backup = os.path.join(game, "dwkit", "backup")
        restored = 0
        for f in ("winhttp.dll", "doorstop_config.ini", ".doorstop_version"):
            src = os.path.join(backup, f + ".orig")
            if os.path.isfile(src):
                shutil.copy2(src, os.path.join(game, f))
                restored += 1
        if restored == 0:
            die("no backup of the original loader (dwkit/backup). "
                "The DWMP profile is only available after installing over a clean game folder.")
        print("DWMP profile: original loader and the multiplayer mod.")
    os.makedirs(os.path.join(game, "dwkit"), exist_ok=True)
    with open(os.path.join(game, "dwkit", "profile.txt"), "w", encoding="utf-8") as f:
        f.write(name + "\n")


def cmd_doctor(args):
    game = find_game(args.game, required=False)
    print("DummyWar Linux ModKit diagnostics\n")
    if not game:
        print("  [FAIL] game folder not found (DummyWar.exe)")
        return
    print("  game:", game)
    ok = True

    def check(cond, text, hint=""):
        nonlocal ok
        print(("  [ OK ] " if cond else "  [FAIL] ") + text)
        if not cond:
            ok = False
            if hint:
                print("         " + hint)

    check(os.path.isfile(os.path.join(game, "DummyWar.exe")), "DummyWar.exe found")
    check(os.path.isdir(os.path.join(game, "DummyWar_Data")), "DummyWar_Data found")
    check(os.path.isfile(os.path.join(game, "BepInEx", "core", "BepInEx.Preloader.dll")),
          "BepInEx installed", "run: ./dwmod bepinex")
    check(os.path.isfile(os.path.join(game, "winhttp.dll")), "winhttp.dll (loader) present")
    cfg_path = os.path.join(game, "doorstop_config.ini")
    cfg = open(cfg_path, encoding="utf-8", errors="ignore").read() if os.path.isfile(cfg_path) else ""
    check("enabled = true" in cfg, "doorstop_config.ini: enabled = true",
          "switch the profile: ./dwmod profile bepinex")
    check("BepInEx" in cfg, "doorstop_config.ini points to BepInEx.Preloader.dll")

    wine = shutil.which("wine") or shutil.which("wine64")
    proton = shutil.which("proton")
    print(f"  [ .. ] wine: {wine or 'not found'}")
    print(f"  [ .. ] proton: {proton or 'not found in PATH'}")
    if not wine and not proton:
        print("         Install wine (sudo apt install wine64) or use Steam Proton.")
        ok = False

    log = os.path.join(game, "BepInEx", "LogOutput.log")
    if os.path.isfile(log):
        print(f"\n  Last BepInEx lines ({log}):")
        try:
            with open(log, encoding="utf-8", errors="ignore") as f:
                lines = f.readlines()[-12:]
            for ln in lines:
                print("    " + ln.rstrip())
        except Exception as ex:
            print("    could not read:", ex)
    else:
        print("\n  BepInEx log not created yet - the modded game has never been launched.")
    print("\nResult:", "all good" if ok else "problems found (see above)")
    return 0 if ok else 1


def cmd_log(args):
    game = find_game(args.game)
    log = os.path.join(game, "BepInEx", "LogOutput.log")
    if not os.path.isfile(log):
        die("no log yet: " + log)
    with open(log, encoding="utf-8", errors="ignore") as f:
        lines = f.readlines()
    for ln in lines[-args.lines:]:
        print(ln.rstrip())


def cmd_config(args):
    if args.game:
        game = os.path.abspath(os.path.expanduser(args.game))
        if not os.path.isfile(os.path.join(game, "DummyWar.exe")):
            die("no DummyWar.exe in this folder")
        cfg = load_config()
        cfg["game_dir"] = game
        cfg["kit_version"] = KIT_VERSION
        save_config(cfg)
        print("Game folder saved:", game)
    else:
        cfg = load_config()
        print("Config:", CONFIG_FILE)
        print("Game:", cfg.get("game_dir", "not set"))
        print("Kit:", kit_dir())


# ---------------------------------------------------------------- CLI

def build_parser():
    p = argparse.ArgumentParser(
        prog="dwmod",
        description="DummyWar mod manager for Linux (Wine/Proton + BepInEx 5)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  ./dwmod list\n"
               "  ./dwmod search weapons\n"
               "  ./dwmod install 3\n"
               "  ./dwmod install 5f6e1a43\n"
               "  ./dwmod update\n"
               "  ./dwmod doctor\n")
    p.add_argument("--game", help="game folder (otherwise from config/DW_GAME)")
    sub = p.add_subparsers(dest="cmd", required=True)

    q = sub.add_parser("list", help="mod catalogue")
    q.add_argument("--page", type=int, default=0)
    q.add_argument("--limit", type=int, default=20)
    q.add_argument("--q", help="search query")
    q.add_argument("--tag")
    q.add_argument("--version")
    q.add_argument("--sort", choices=["newest", "liked", "popular", "updated"])
    q.set_defaults(func=cmd_list)

    q = sub.add_parser("search", help="search the catalogue")
    q.add_argument("query")
    q.add_argument("--limit", type=int, default=20)
    q.set_defaults(func=cmd_search)

    q = sub.add_parser("info", help="mod details")
    q.add_argument("ref")
    q.set_defaults(func=cmd_info)

    q = sub.add_parser("install", help="install a mod")
    q.add_argument("ref")
    q.add_argument("--yes", "-y", action="store_true")
    q.add_argument("--keep-archive", action="store_true")
    q.set_defaults(func=cmd_install)

    q = sub.add_parser("installed", help="what is installed")
    q.set_defaults(func=cmd_installed)

    q = sub.add_parser("remove", help="remove a mod")
    q.add_argument("ref")
    q.set_defaults(func=cmd_remove)

    q = sub.add_parser("update", help="check for updates")
    q.add_argument("--yes", "-y", action="store_true")
    q.set_defaults(func=cmd_update)

    q = sub.add_parser("bepinex", help="install/reinstall BepInEx")
    q.set_defaults(func=cmd_bepinex)

    q = sub.add_parser("profile", help="switch the loader")
    q.add_argument("name", nargs="?", choices=["bepinex", "dwmp"])
    q.set_defaults(func=cmd_profile)

    q = sub.add_parser("doctor", help="diagnostics")
    q.set_defaults(func=cmd_doctor)

    q = sub.add_parser("log", help="tail the BepInEx log")
    q.add_argument("lines", nargs="?", type=int, default=40)
    q.set_defaults(func=cmd_log)

    q = sub.add_parser("config", help="show/set the game folder")
    q.add_argument("--game")
    q.set_defaults(func=cmd_config)
    return p


def main():
    args = build_parser().parse_args()
    try:
        rc = args.func(args)
    except KeyboardInterrupt:
        eprint("\nInterrupted.")
        sys.exit(130)
    sys.exit(rc if isinstance(rc, int) else 0)


if __name__ == "__main__":
    main()
