# Change notes

## Unreleased (based on v3.2)

### Fixed
- The level shown was the base level (+1) for creatures that have one. Level is now base level + gained levels, and attribute points are calculated from it.
- Aggressive companions were reported as "Down". `AIS` is the behaviour, not a downed flag. Down now means health 0 (not yet checked against a save with a fallen companion).
- Duplicate shared the inventory id with the original. The copy now gets its own ids.
- Delete left the item records of the inventory behind.
- Added companions were always Fine quality.
- The Add / Remove trait buttons could be hidden in the window.

### Added
- Quality, Base Level and Level fields; Max Level shown live (base level + 100 + 10/20/30/40).
- Nickname editing.
- "Summon Companion" / "Send to Stable".
- "Heal/Revive All".
- Duplicate asks whether to copy the inventory; Delete warns if it holds items.
- Behaviour (Standard, Defensive, Aggressive, Passive) shown in the info area.
- Warning before saving a companion without traits (the game can't load such a save).
- Notes for Armored Hornet, Roadsman and Forgotten Companion.
- `NOTES.md` with what we know about the game and the save format.

### Changed
- Attributes are limited to 110 each. Base levels above 99 are allowed, with a hint.
- "Available points" is now a read-only "free / total" display.
- Resilience is shown and entered as in game (100 = full).
- Revive sets health to 99999; the game caps it at the creature's maximum.
- Wider window; Add Companion dialog uses the same field order as the edit panel.

### Removed
- Raising a creature's level by entering available points. Use the Level field instead.
