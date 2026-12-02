# DummyWar Linux ModKit

[![checks](https://github.com/IWANNABEASKEL/dummywar-linux-modkit/actions/workflows/checks.yml/badge.svg)](https://github.com/IWANNABEASKEL/dummywar-linux-modkit/actions/workflows/checks.yml)

Run **DummyWar Alpha 0.0.5 Hotfix1** on Linux through **Wine or Steam Proton**, with
mods from [dummywar.dev/mods](https://www.dummywar.dev/mods) and a command-line mod
manager.

This is an **unofficial community project**. It is not affiliated with Smiling Snail
Studios and it does not include any game files.

---

## What it is (and what it is not)

- **Not a native Linux port.** The game is a Windows Unity x64 build; the kit runs it
  through Wine/Proton. A native build is impossible without the Unity project: every
  shader in the shipped build is compiled for Direct3D 11 only, and no Linux player
  exists.
- **A mod loader setup.** It installs BepInEx 5.4.23.6 (Mono x64) — the loader used by
  the DummyWar community — plus launch scripts and a mod manager that talks to the
  official mod catalogue API.

---

## Requirements

- Linux x64 (X11 or Wayland)
- **Steam Proton** (recommended) or **Wine 9+**
- Working Vulkan driver (Mesa for AMD/Intel, proprietary for NVIDIA)
- `python3` (3.8+) for the mod manager
- `curl`, `unzip`, `sha256sum` for `setup.sh`
- ~1 GB free space (BepInEx, cache, prefix)

Check your GPU: `vulkaninfo --summary`.

---

## Install

```bash
git clone https://github.com/IWANNABEASKEL/dummywar-linux-modkit.git
cd dummywar-linux-modkit
chmod +x setup.sh install.sh run.sh
./setup.sh
```

`setup.sh` looks for `DummyWar.exe` in common locations, asks for the folder if needed,
downloads BepInEx (checksum-pinned), and installs everything:

```
DummyWar-Mods.sh      # launch with BepInEx mods
DummyWar-Vanilla.sh   # launch with the original loader (DWMP/vanilla)
dwmod                 # mod manager
BepInEx/
dwkit/                # config, backups, cache, logs, installed list
```

Explicit game path:

```bash
./setup.sh "/home/you/Games/DummyWar Alpha 0.0.5 Hotfix1"
```

Offline bundle: put a `BepInEx/` folder next to `setup.sh` — it will be used instead of
downloading.

---

## Play

```bash
cd "/path/to/game"

./DummyWar-Mods.sh                 # auto: Proton if found, otherwise Wine
./DummyWar-Mods.sh --proton
./DummyWar-Mods.sh --wine
./DummyWar-Mods.sh --proton-path ~/.steam/steam/steamapps/common/Proton\ 9.0/proton

# Unity arguments after --
./DummyWar-Mods.sh -- -screen-fullscreen 0 -screen-width 1600 -screen-height 900

# verify that BepInEx actually injects (launches for ~60s, then reports)
./DummyWar-Mods.sh --check
```

Environment variables: `DW_GAME`, `DW_WINE`, `DW_PROTON`, `DW_PREFIX`.

`--check` is the fastest way to diagnose: it reports whether BepInEx wrote its log and
how many plugin DLLs are installed. If the log is there but the window is black, the
problem is graphics (DXVK), not the loader.

---

## Mods

```bash
./dwmod list                  # catalogue (55 mods at the time of writing)
./dwmod list --sort popular --page 1
./dwmod search weapons
./dwmod info 5f6e1a43         # short id prefixes work
./dwmod info "DWP Gun Pack"

./dwmod install 3             # by number from the last list
./dwmod install "Hide HUD" -y
./dwmod installed
./dwmod remove "Hide HUD"
./dwmod update
```

Archives are extracted intelligently:

- if the ZIP contains `BepInEx/` or game files, it is unpacked into the game root;
- a flat DLL or a mod folder goes to `BepInEx/plugins/<Mod title>/`
  (BepInEx scans recursively);
- nested `zip`/`rar`/`7z` inside a mod are expanded automatically when
  `7z`/`unrar`/`bsdtar` is available.

Mods with `external` downloads (often `.exe` launchers) are not installed
automatically; `dwmod` prints the link.

> **Security:** the mod site states that uploaded archives are not malware-scanned.
> A mod is executable code with the game's privileges. Install only what you trust.

---

## Two loader profiles

`dwkit/profile.txt` selects the loader:

- `bepinex` (default) — mods from `BepInEx/plugins/`;
- `dwmp` — the original Doorstop loader and the multiplayer mod
  (`DummyWar-Vanilla.sh` forces this profile).

```bash
./dwmod profile dwmp
./dwmod profile bepinex
```

The `dwmp` profile restores the original `winhttp.dll`/`doorstop_config.ini` from
`dwkit/backup/` (created only if you installed over a clean game folder).

---

## Diagnostics

```bash
./dwmod doctor      # checks game, BepInEx, profile, Wine/Proton, prints log tail
./dwmod log 80      # last 80 lines of BepInEx/LogOutput.log
```

More fixes: [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).

---

## Steam Deck / Steam

With Steam on Linux, the simplest setup is:

1. Run `./setup.sh` in Desktop Mode.
2. Add `DummyWar.exe` as a non-Steam game and force **Proton** in its properties.
3. Add launch option: `WINEDLLOVERRIDES="winhttp=n,b" %command%`
   (required for BepInEx to inject under Wine).

---

## Test status (please read)

Verified in CI on **Ubuntu 24.04** (`install-smoke-test` job on every push):

- `setup.sh` downloads BepInEx 5.4.23.6, checks its SHA-256 and installs it;
- the installed layout, backups and `dwmod` launcher are correct;
- the manager talks to the live dummywar.dev catalogue (list, info);
- a real mod (`Hide HUD`) is downloaded, extracted into `BepInEx/plugins/`,
  recorded, then removed;
- switching `bepinex` ⇄ `dwmp` profiles really rewrites the loader config;
- `doctor`, shell syntax and Python syntax.

Verified locally as well: installation into a folder with spaces, nested archives,
update checks, and repacking the kit.

**Not verified:** launching the game itself under Wine/Proton with a GPU. CI runners
have no graphics, and the build environment had no working Linux/Wine. Everything up
to the game process is covered; the last step depends on your distro, GPU and
Proton/Wine version. If the game fails to start, run `./DummyWar-Mods.sh --check` and
attach `dwkit/last-run.log` plus `BepInEx/LogOutput.log` to an issue — that is the
fastest way to improve compatibility for everyone.

---

## Project layout

```
setup.sh        # one-command installer (downloads BepInEx)
install.sh      # offline installer (uses local BepInEx/)
run.sh          # Wine/Proton launcher, --check mode
dwmod.py        # mod manager (Python stdlib only)
docs/           # troubleshooting
```

---

## License and credits

- This kit's scripts: MIT (see [LICENSE](LICENSE)).
- [BepInEx](https://github.com/BepInEx/BepInEx) 5.4.23.6 — LGPL-2.1; downloaded from
  official releases at install time, not bundled in this repository.
- DummyWar and its assets belong to Smiling Snail Studios. This project redistributes
  none of them.

See [NOTICE](NOTICE).
