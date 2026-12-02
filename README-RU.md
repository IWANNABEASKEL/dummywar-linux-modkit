# DummyWar Linux ModKit (RU)

Запуск **DummyWar Alpha 0.0.5 Hotfix1** на Linux через **Wine или Steam Proton**
с модами с [dummywar.dev/mods](https://www.dummywar.dev/mods).

Неофициальный проект сообщества. Не связан со Smiling Snail Studios, файлы игры
не распространяет.

> **Это не нативный порт.** Игра остаётся Windows-билдом. Нативная сборка
> невозможна без проекта Unity: все 82 шейдера в билде скомпилированы только под
> Direct3D 11, а Linux-плеера не существует.

## Требования

- Linux x64, рабочий Vulkan (`vulkaninfo --summary`);
- Steam Proton (рекомендуется) или Wine 9+;
- `python3` (3.8+), `curl`, `unzip`, `sha256sum`;
- ~1 ГБ свободного места.

## Установка

```bash
git clone https://github.com/IWANNABEASKEL/dummywar-linux-modkit.git
cd dummywar-linux-modkit
chmod +x setup.sh install.sh run.sh
./setup.sh
```

`setup.sh` сам ищет папку с `DummyWar.exe`, скачивает BepInEx 5.4.23.6
(с проверкой SHA-256) и устанавливает комплект. Если папка не найдена — спросит путь.
Можно указать явно:

```bash
./setup.sh "/путь/к/DummyWar Alpha 0.0.5 Hotfix1"
```

## Запуск

```bash
cd "/путь/к/игре"

./DummyWar-Mods.sh                 # Proton, если найден, иначе Wine
./DummyWar-Mods.sh --proton
./DummyWar-Mods.sh --wine
./DummyWar-Mods.sh --check         # проверить, что BepInEx внедрился
```

Аргументы Unity — после `--`:

```bash
./DummyWar-Mods.sh -- -screen-fullscreen 0 -screen-width 1600 -screen-height 900
```

## Моды

```bash
./dwmod list                 # каталог
./dwmod search оружие
./dwmod info 5f6e1a43
./dwmod install 3            # по номеру из списка
./dwmod installed
./dwmod remove "Hide HUD"
./dwmod update
./dwmod doctor
```

Профили загрузчика: `./dwmod profile bepinex` (моды) и `./dwmod profile dwmp`
(оригинальный Doorstop + мультиплеерный мод; `DummyWar-Vanilla.sh` включает его сам).

## Статус проверки

Проверено: работа с API каталога, скачивание архивов, установка BepInEx и файлов
загрузчика, распаковка модов, учёт/удаление/обновление, переключение профилей,
`doctor`, синтаксис скриптов, перепаковка комплекта.

**Не проверено автором:** реальный запуск игры на Linux с GPU — в среде сборки не
было рабочего Linux/Wine с графикой. Если игра не стартует, запустите
`./DummyWar-Mods.sh --check` и приложите `dwkit/last-run.log` и
`BepInEx/LogOutput.log` к issue.

Подробнее: [README.md](README.md) (EN) и [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md).
