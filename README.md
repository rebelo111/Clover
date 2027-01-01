# Clover - Smalland save editor

VirusTotal: https://www.virustotal.com/gui/file/304f26953c8e8f067e1c3046040bf3205b34cdfbfa3bb48dfa3de9f10fa77294?nocache=1

Clover is a save editor for **Smalland: Survive the Wilds**. It opens a character save (`.plr`) in a simple window and lets you edit your stats, inventory and tamed creatures, then write the save back.

**Single-player only. Close the game and back up your save before editing.**

## Features

- **Character:** health, energy, food, level, XP, attributes and available points, Teleport to Encampment.
- **Inventory:** a clickable grid of item icons (all 40 slots plus your equipped items) that fills the window. Click an item to select it, click an empty slot to add one, double-click to edit the amount, press Delete to remove. A List button switches to the old table view. View, edit, add (538 items) and delete items. Stacks cap at 50, 40 slots. A few items have no icon in the game files and show letters instead.
- **Companions:** edit nickname, quality, base level, level, attributes (up to 110 each), resilience, bond and health; add (96 creature types), duplicate (with or without inventory), delete, summon or send to a stable, revive one or Heal/Revive All. Max level is shown live.
- **Warnings:** before saving a companion without any trait (the game can't load it), and for creature types with known problems.
- **Spells:** unlock all spells (untested in game).
- **Schematics:** unlock all crafting recipes, including the Halloween, Yuletide, toy, statue, banner, lamppost and trophy items (355 entries, untested in game).
- **Traits:** add or remove up to 3 traits per creature from a list of 23.
- **Colors:** edit a creature's three colors, Rust gecko preset (geckos only), save your own presets.
- **Faction:** edit your Contribution Points balance and switch between the Drustana, Lisandra, Mirmek and Skadi factions. A list shows your tier with each faction, and buttons unlock tier 2 and tier 3 (the highest) without spending points. Faction quests are not changed.
- **Item names:** rename any item type as the editor shows it (the Coin is shown as Hoot Coin, its in-game name). Only the editor changes, not the game.
- **World (.wld):** change the season, weather and time of day, erase every item lying on the ground, and bring back harvested resources (plants, flint, berries). See the notes below.
- **Undo / Redo** for every change (Ctrl+Z / Ctrl+Y, up to 100 steps).
- Learns new creatures, items and traits from any save you open.

## Notes and limits

- How levels, quality, resilience and the save format work is written down in [NOTES.md](NOTES.md). Additions and corrections are welcome.
- The state "Down" (health 0) has not been checked against a save with a fallen companion.
- Character `.plr` saves and world `.wld` saves can be opened. World edits are limited to the World tab: season, weather, time of day, dropped items and resources. Hives, buildings, containers and story progress cannot be edited.
- World edits were never tested in game. All four seasons and 17 weather types (sunny, cloudy, overcast with light/mid/high precipitation, extreme events) use the game's real names, taken from the SmallandNameDumper F7 dump. Setting Summer was tested in game; how each weather looks was not. Unknown weather names are replaced by sunny weather. The time-of-day clock needs a day length and a start hour the save does not contain: set the day length, then use Calibrate with the clock you saw when you saved.
- Creatures marked *(untested)* or *(guessed name)* may not work in game. Test on a backup.
- Character points per level (3) is an estimate. Creature points per level (2) was confirmed in game.
- Made with saves from game version 2.3.1. A game update may change the save format.
- Colors have only been seen on geckos.

## Run from source

Requires Python 3 with tkinter (on Windows, keep "tcl/tk and IDLE" enabled in the python.org installer).

```
python smalland_gui.py
```

or double-click `run_editor.bat`. The command-line version is `smalland_edit.py` (`python smalland_edit.py --help`).

## Build the Windows program

1. Install Python 3 from python.org (tick "Add Python to PATH", keep "tcl/tk and IDLE").
2. Double-click `build_clover.bat`.
The item icons come from `clover_icons.zip`, which must stay next to `smalland_gui.py` when you build; the build script bundles it into the exe.
3. You get `dist\Clover\Clover.exe` and `Clover.zip` (next to `dist`, not inside it).

It makes a folder build with UPX off, which triggers fewer antivirus false positives than a single-file exe. If a scanner still flags it, report a false positive to that vendor.

## Settings files

Clover stores what it learns and your color presets next to the exe (or next to `smalland_gui.py`), so they travel with it: `smalland_editor_species.json`, `smalland_editor_items.json`, `smalland_editor_traits.json`, `smalland_editor_colors.json`, `smalland_editor_world.json`, `smalland_editor_itemnames.json`. If that folder can't be written to, they go in your user folder instead. Files from an older version (with a leading dot, in your user folder or next to the exe) are copied to the new names the first time. Delete them any time.

## Disclaimer

Unofficial fan tool, not affiliated with the game's developers. Use at your own risk and keep backups of your saves.
