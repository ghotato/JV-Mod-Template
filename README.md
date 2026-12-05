# JV+ mod template

a starter project for making a mod that runs in the JV+ mod manager for
just volleyball.

to get your copy: hit the green **use this template** button at the top of
[this repo](https://github.com/ghotato/JV-Mod-Template). it copies the whole
project, the `mod/` folder and the `tools/` build script, into a new repo of
yours. no other download needed. (you can also fork it, or grab the zip
from the code button, if you prefer.)

## what a mod is

a mod is one encrypted pck file that lives in the game's `mods` folder.
presence = on: the JV+ boot pack loads every `mods/*.pck` at game start,
after the untouched vanilla files, so whatever scripts the pck carries
replace the game's versions while it runs. delete the pck and the game is
exactly as shipped.

inside, a mod is:

```
mod/
  jvplus/
    <id>.cfg        required, id, name, tag
  game/
    ...your compiled scripts (.gdc + .gd.remap)
```

- **`jvplus/<id>.cfg`**, two required lines:
  - `id = your-mod-id` (lowercase, hyphens, must match the cfg filename)
  - `name = Your Mod` (shown in the manager)
  - optional: `version`, `author`, `description`, and, only for mods that
    change lobby play, `tag = your mod` (the pill shown on modded lobby
    rows). cosmetic mods like outline colors should leave the tag out; without
    it the mod simply never appears on lobby rows.
- **`game/`**, your scripts at their real game paths, compiled. example:
  a mod that changes ball physics ships `game/ball/ball.gdc` +
  `game/ball/ball.gd.remap`. anything you don't include stays vanilla.

## writing the mod

1. recover the game's scripts from **your own install**, one command, fully
   automatic (needs [GDRE tools](https://github.com/bruvzg/gdsdecomp)):

   ```
   python3 tools/build.py --gdre /path/to/gdre_tools --fetch-source "C:\...\Just Volleyball"
   ```

   that puts every game script, plain readable GDScript, into `gamesource/`.
   no reverse-engineering, it's all there to browse.
2. copy only the files your mod changes from `gamesource/` into `mod/game/`,
   keeping their paths.
3. keep mods small: **if two mods ship the same file, the alphabetically-last
   one wins** for that file. avoid touching files other mods commonly change
   (`net.gd`, `menu.gd`) when you can.

## building

you need python 3 and (only if you keep `.gd` sources) GDRE tools:

```
python3 tools/build.py --gdre /path/to/gdre_tools
```

this compiles every `.gd` under `mod/game/` with the bytecode revision the
game uses, then packs `mod/` into `<your-id>.pck`, encrypted and ready.

already have compiled `.gdc` files? drop them (and their `.gd.remap`s) into
`mod/game/` and run the build without `--gdre`.

## testing

drop `<your-id>.pck` into the game's mods folder and launch with mods from the
JV+ manager. toggle it off by removing the file. test with friends: everyone
in a modded lobby needs the same mods, and your `tag` shows on the lobby row.

## submitting to the catalog

the build already made it for you: a `submit/<id>/` folder next to the pck,
holding `<id>.pck`, `<id>.json`, and `<id>.png` if you put a
`mod/icon.png` in your template. [open the catalog's mods
folder](https://github.com/ghotato/JV-Catalog/upload/main/mods) and drag
that whole folder in. one drag, one propose click, and the pck, icon and
entry arrive together for review, so they can never be swapped afterward. no
git needed.


once merged, every JV+ manager lists your mod with a toggle, and your
`tag` shows on lobbies for players who don't even have it. mods are never
downloaded from anywhere but this repo.

the `<id>.json` written into your submit folder is `{"kind": "addon",
"name": ..., "version": ..., "author": ..., "description": ...}`.
`kind` is `"addon"` for a normal mod; `"jvplus"` marks the boot pack
itself, which the manager fetches on its own, so leave it as the build
wrote it.

`icon` is optional (a square png); without it the manager shows your mod's
initials on a colored tile.

## the fine print

- the game's pck encryption key ships in `tools/build.py`, it's the same key
  the game itself uses, and every mod pck needs it.
- your mod replaces game files at runtime. don't touch saves, don't touch
  vanilla lobbies, and remember: use at your own risk.

## notes

- `gamesource/` is recovered from your own copy of the game and stays on your
  machine, don't commit it with your mod.
