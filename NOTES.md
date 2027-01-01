# Smalland notes: save format and game mechanics

What we learned while extending Clover. It is meant for anyone working on this tool, including AI assistants such as Claude, so they don't have to find it all out again.

**You are invited to add what you know.** If you have learned something about the game or the save format that is missing or wrong here, please add or correct it, and say how you know it. We would be glad to learn from you.

Evidence levels:
- **[game]** seen or tested in the running game
- **[save]** read from save files or from the code, not checked in game
- **[open]** assumption or observation that still needs a test

Game version of the saves: 2.3.1. State: January 2027.

## Never commit or attach saves

A `.plr` file contains the Steam ID, Epic ID and player name. Don't put saves into issues, pull requests or the repository.

## Levels and quality

| `LQ` | Quality | Bonus to max level |
|---|---|---|
| 0 (field absent) | Common | +10 |
| 1 | Fine | +20 |
| 2 | Pure | +30 |
| 3 | Legendary | +40 |

- `NLevel` is the **base level** (0 if absent). `Level` is the number of levels gained (1 if absent). The level shown in game is `NLevel + Level`. [game]
- Max level = base level + 100 + quality bonus. It is the same for tamed and bred creatures. [game]
- Christmas event companions follow the same rule. They are caught and Common, so their max is base + 110. [game]
- Highest natural base level seen: 99. [save]
- Higher base levels work: 300 and 900 showed correct max levels (440 and 1040) without crashes. [game]
- Scorpions and Horned Beetles from Amber Valley had base level 0 so far. [open]
- Hatched creatures take the base level of the egg. [game]

## Attributes and points

- 2 attribute points per level above 1. [game]
- Each of Health, Stamina, Damage and Speed stops at 110. [game]
- All four at 110 (440 points) is reached at level 221. From level 222 on, points can't be spent and the game shows a level-up forever. [game]
- No benefit has been seen from levels above 221. [open]
- Reaching 440 points needs base level 81+ (Legendary), 91+ (Pure), 101+ (Fine) or 111+ (Common). So most companions at max level have fewer than 440. [save]
- Two hornets with different base levels but the same max level had identical health and resilience. [game]

## Health, resilience, bond

Bars in game: health dark red, XP light blue, bond pink, resilience dark blue.

- `Health` is the current value. The save holds no max health; the game computes it and caps higher values. Writing 99999 is therefore a safe "full health". [game]
- A level 220 Viper with 110 Health has 9,450 health. [game]
- The wiki lists no trait that raises max health. [open]
- `Resilience` stores the **missing** amount: absent or 0 is a full bar (100/100), 90 shows as 10/100. Clover shows the in-game value. [game]
- Resilience doesn't seem to recover on its own. [open]
- `OR` is the bond (0 to 100). At 0 the companion leaves for good, even in worlds where companions can't die. Petting raises it. [game]

## Traits

- Up to 3 per creature (`Traits`, list of class paths). Traits have tiers Common, Uncommon, Rare, Legendary.
- **A save with a companion that has no trait can't start a game.** [game]
- Three traits per creature is stable. Whether one or two are always enough is untested. [open]
- Some traits may only roll on higher quality creatures. [open]

## Behaviour (`AIS`)

| `AIS` | Behaviour |
|---|---|
| absent / 0 | Standard |
| 1 | Defensive |
| 2 | Aggressive |
| 3 | Passive |

- [game] `AIS` is **not** a "downed" flag. Clover used to report aggressive companions as Down.
- Clover now treats `Health <= 0` as Down. No save with a fallen companion was available yet. [open]
- The Wait / Follow command was not found in the save. After logging in, companions seem to Wait at a tree base and Follow in the wild. [open]

## Party and stables

- Party: `StoredTamedCreatures.PreSerializeCreatures` plus records. Stable: `SerializedAnimalEntries[].SerializedAnimal` with `CreatureEntry` and `Serialize` records. [save]
- The game has a 100-point party budget. It is not checked when a save is loaded, only when a companion is called. [game]
- Point cost depends on species and rises with level. It is not stored in the save, and we have no formula. Examples: Hornet L152 = 34, Viper L120 = 19, Horned Beetle L37 = 44, L110 = 47. [game]
- More than 4 active companions: joining timed out. Clover allows at most 4. [open]
- Stable size (small, medium, large) is not stored; the game derives it from the species. Mods can change it. [open]

## Inventory

- A companion's inventory hangs on `CharInv` (beetles, scorpion) or `Subobject0` (ladybug). Every item has its own record under its id; eggs have an extra `<id>BP` record. [save]
- No inventory size is stored. It probably follows from species and traits. [open]
- Hidden Pouch and Increased Inventory can be on the same creature. A scorpion has an inventory only with such a trait. [game]
- Copying a companion needs **new ids** for the inventory and every item. Deleting one must remove the item records too. Clover used to share the id on Duplicate and leave records behind on Delete. [save]
- What happens to the items when the inventory trait is removed is untested. [open]

## Species

- Frog: loads fine when it has traits. [game]
- Wyrdweaver companion and Ghost Whisp: work. [game]
- Armored Hornet: can be ridden, but can't fly up and can't be dismounted. [game]
- Forgotten Companion and Roadsman: apparently don't work; the game ignores them. [open]

## Save files and the editor

- `.plr` is zlib-compressed in chunks; the content is UTF-16 JSON. Fields with default values are left out, and Clover does the same. [save]
- Clover writes `<save>.plr.bak` before the first overwrite only and never refreshes it. Keep your own backups. [save]
- Added companions are always marked `Bred`. No effect in game has been noticed. [open]

## Open questions

1. Is a fallen companion recognised as Down, and does Heal/Revive All bring it back?
2. Are one or two traits always enough?
3. What happens to items when an inventory trait is removed?
4. Does the XP bar look normal after changing the level?
5. Is there a formula for the party point cost?
