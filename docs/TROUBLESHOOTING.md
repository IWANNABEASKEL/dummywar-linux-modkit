# Troubleshooting

Start with the built-in checks:

```bash
./DummyWar-Mods.sh --check
./dwmod doctor
./dwmod log 120
```

`--check` tells you whether the problem is the **loader** (no BepInEx log) or
**graphics** (log exists, but the window is black/crashes).

---

## 1. No BepInEx log, mods do nothing

Symptoms: `BepInEx/LogOutput.log` is missing or empty, plugins are ignored.

Check the loader config in the game folder:

```ini
[General]
enabled = true
target_assembly=BepInEx\core\BepInEx.Preloader.dll
```

- If `enabled = false` or the target is `DummyWar.Multiplayer.dll`, you are in the
  `dwmp` profile: `./dwmod profile bepinex`.
- BepInEx under Wine requires the DLL override. The launcher sets it, but if you
  start the game manually:

  ```bash
  WINEDLLOVERRIDES="winhttp=n,b" wine DummyWar.exe
  ```

- Under Steam/Proton, add to launch options:

  ```
  WINEDLLOVERRIDES="winhttp=n,b" %command%
  ```

- Verify files exist: `BepInEx/core/BepInEx.Preloader.dll`,
  `winhttp.dll`, `.doorstop_version`.
  Reinstall: `./dwmod bepinex`.

---

## 2. Game starts without mods but BepInEx is installed

Usually the wrong `winhttp.dll` is in the folder (for example, the Doorstop
launcher from the multiplayer mod). Reinstall the loader:

```bash
./dwmod profile bepinex
./dwmod bepinex
```

---

## 3. Black screen, artifacts, driver errors

BepInEx is fine; the renderer is not.

- No DXVK in a plain Wine prefix:

  ```bash
  sudo apt install winetricks
  winetricks dxvk
  ```

- Or use Proton (`./DummyWar-Mods.sh --proton`), which ships DXVK itself.
- NVIDIA: proprietary driver + `nvidia_icd.json` visible to Vulkan
  (`vulkaninfo --summary`).
- Wayland: try X11 (`GDK_BACKEND=x11`, run under XWayland) if the window behaves oddly.
- Steam Deck: force Proton for the non-Steam shortcut.

---

## 4. Wine prefix is broken

Delete the prefix and let the launcher recreate it:

```bash
rm -rf ~/.local/share/dummywar-linux/wine-prefix    # Wine
rm -rf ~/.local/share/dummywar-linux/proton-prefix  # Proton
```

The game and mods are not touched.

---

## 5. Proton is not detected

Pass it explicitly:

```bash
./DummyWar-Mods.sh --proton-path "$HOME/.steam/steam/steamapps/common/Proton 9.0/proton"
```

or set `DW_PROTON`.

If you use a Flatpak Steam, Proton lives under
`~/.var/app/com.valvesoftware.Steam/...` — pass the path manually.

---

## 6. No sound, broken reverb, audio crackle

The game uses Steam Audio (Phonon) plus AMD TrueAudioNext. Under Wine the GPU
convolution may fail; Steam Audio should fall back to CPU. If audio is completely
broken, try Proton (better audio stack integration) and check
`WINEDEBUG=+audio` output.

---

## 7. A mod archive contains a RAR/7z

`dwmod` expands nested archives if a tool is available:

```bash
sudo apt install p7zip-full unrar-free   # or: unrar
```

Then reinstall the mod. Without the tools, the nested archive is left in the plugin
folder and a warning is printed.

---

## 8. A mod asks for another mod or a specific game version

```bash
./dwmod info <mod>
```

The **Dependencies** field is written by the author. Install the required mods, and
make sure the game is `0.0.5 Hotfix1`.

Note: version **0.0.6 moves the game to IL2CPP**. BepInEx 5 and all current DLL mods
stop working there; an official SDK is planned by the developers. Keep a backup of the
`0.0.5` folder.

---

## 9. Antivirus / SmartScreen complains

`winhttp.dll` is a proxy loader (Doorstop) used by BepInEx; mod DLLs are unsigned.
False positives are common. Verify that files came from the official BepInEx release
and from dummywar.dev, and scan archives before installing.

---

## 10. Collecting a good bug report

Attach:

- `dwkit/last-run.log`
- `BepInEx/LogOutput.log`
- output of `./dwmod doctor`
- distro, GPU, driver, Proton/Wine version (`wine --version`, `proton --version` if available)
- `./DummyWar-Mods.sh --check` output
