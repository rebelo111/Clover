#!/usr/bin/env python3
"""
smalland_edit.py - save editor for Smalland: Survive the Wild (.plr / .wld)

Smalland saves are zlib-compressed blocks containing a JSON document. This tool
unpacks them, makes small in-place text edits (nothing else in the file is
touched), and repacks them in the same format. Unedited saves repack
byte-for-byte identical to the original.

  python smalland_edit.py show   link.plr
  python smalland_edit.py set    link.plr health 100
  python smalland_edit.py set    link.plr level 25
  python smalland_edit.py set    link.plr strength 12
  python smalland_edit.py qty    link.plr Chitin 99          # name or item Id
  python smalland_edit.py qty    link.plr all 50             # every stackable item
  python smalland_edit.py dur    link.plr all 500            # every tool/weapon
  python smalland_edit.py encampment link.plr                # send player to their encampment on load
  python smalland_edit.py companions link.plr                # list tamed creatures
  python smalland_edit.py revive     link.plr gecko          # revive a companion
  python smalland_edit.py delcompanion link.plr gecko     # delete a companion completely
  python smalland_edit.py dupcompanion link.plr gecko     # make an exact copy of a companion
  python smalland_edit.py add        link.plr ladybug --level 3 --name Spot [--to stable]
  python smalland_edit.py add        link.plr gecko --color rust   # the rust-colored gecko
  python smalland_edit.py addtrait   link.plr gecko sturdy   # up to 3 traits per creature
  python smalland_edit.py deltrait   link.plr gecko sturdy
  python smalland_edit.py setcolor   link.plr gecko "#CD5129" "#FF8566" "#FFA891"
  python smalland_edit.py setcolor   link.plr gecko default   # remove custom colors
  python smalland_edit.py additem    link.plr Wood --qty 50   # put an item in a free slot
  python smalland_edit.py delitem    link.plr 550181          # delete an inventory item by id
  python smalland_edit.py export link.plr link.json          # full JSON for manual edits
  python smalland_edit.py import link.plr link.json

Stats for `set`: health, energy, food, level, xp,
                 strength, dexterity, constitution, endurance, intelligence

Close the game first. A .bak backup is made the first time a file is edited in
place; use -o NEWFILE to write somewhere else instead.
"""
import argparse
import json
import os
import re
import shutil
import struct
import sys
import zlib

TAG = 0x9E2A83C1
CHUNK = 131072
NUM = r"-?[0-9]+(?:\.[0-9]+)?(?:[eE][+-]?[0-9]+)?"
ATTRS = ["strength", "dexterity", "constitution", "endurance", "intelligence"]


# ---------------------------------------------------------------- file format
def unpack(d):
    p, out = 0, b""
    while p < len(d):
        tag, _chunk, _ctot, utot = struct.unpack_from("<QQQQ", d, p)
        if tag != TAG:
            raise SystemExit("Not a Smalland save (bad block header).")
        p += 32
        tbl, got = [], 0
        while got < utot:
            c, u = struct.unpack_from("<QQ", d, p)
            p += 16
            tbl.append((c, u))
            got += u
        for c, u in tbl:
            out += zlib.decompress(d[p:p + c])
            p += c
    return out


def pack(raw):
    out = b""
    for i in range(0, len(raw), CHUNK):
        u = raw[i:i + CHUNK]
        c = zlib.compress(u, 6)
        out += struct.pack("<QQQQ", TAG, CHUNK, len(c), len(u))
        out += struct.pack("<QQ", len(c), len(u)) + c
    return out


def load(path):
    raw = unpack(open(path, "rb").read())
    n = struct.unpack_from("<i", raw, 4)[0]
    kind = raw[8:8 + n - 1].decode()
    p = 8 + n
    L = struct.unpack_from("<i", raw, p)[0]
    p += 4
    if L >= 0:
        raise SystemExit("Unexpected save layout (JSON is not UTF-16).")
    text = raw[p:p + (-L - 1) * 2].decode("utf-16-le")
    return kind, text


def build(kind, text):
    k = kind.encode() + b"\0"
    body = struct.pack("<i", len(k)) + k
    t = text.encode("utf-16-le") + b"\0\0"
    body += struct.pack("<i", -(len(text) + 1)) + t
    return pack(struct.pack("<i", len(body)) + body)


def write(path, kind, text, out, original):
    json.loads(text)  # refuse to write invalid JSON
    data = build(kind, text)
    if out == original and not os.path.exists(original + ".bak"):
        shutil.copy2(original, original + ".bak")
    open(out, "wb").write(data)
    if __name__ == "__main__" and kind != WORLD_KIND:     # command line use
        bare = without_traits(text)
        if bare:
            print(f"WARNING: {TRAIT_WARNING} No trait: {', '.join(bare)}")


# ------------------------------------------------------------------ editing
def fmt(v, as_int):
    f = float(v)
    if as_int or f == int(f):
        return str(int(round(f)))
    return repr(f)


def sub_one(text, pattern, newval, group=1, what=""):
    ms = list(re.finditer(pattern, text))
    if len(ms) != 1:
        raise SystemExit(f"Couldn't find a unique '{what}' in this save "
                         f"({len(ms)} matches).")
    m = ms[0]
    old = m.group(group)
    return text[:m.start(group)] + newval + text[m.end(group):], old


def player_region(text):
    i = text.find('"PlayerCharacter"')
    if i < 0:
        raise SystemExit("No PlayerCharacter section in this file.")
    return i


def set_stat(text, stat, value):
    stat = stat.lower()
    if stat in ATTRS:
        key = "CA_Player_" + stat.capitalize()
        return sub_one(text, rf'"{key}":({NUM})', fmt(value, True), 1, stat)
    if stat in ("level", "xp"):
        pat = rf'"Level":({NUM}),"XP":({NUM}),"Attributes"'
        return sub_one(text, pat, fmt(value, True), 1 if stat == "level" else 2, stat)
    if stat in ("health", "energy"):
        i = player_region(text)
        pat = rf'"Health":({NUM}),"Energy":({NUM}),"OwningPlayer"'
        m = re.compile(pat).search(text, i)
        if not m:
            raise SystemExit("Couldn't find health/energy.")
        g = 1 if stat == "health" else 2
        old = m.group(g)
        return text[:m.start(g)] + fmt(value, False) + text[m.end(g):], old
    if stat == "food":
        i = player_region(text)
        m = re.compile(rf'"Food":({NUM})').search(text, i)
        if not m:
            raise SystemExit("Couldn't find food.")
        return text[:m.start(1)] + fmt(value, False) + text[m.end(1):], m.group(1)
    raise SystemExit("Unknown stat. Options: health energy food level xp "
                     + " ".join(ATTRS))


# Names and categories the game itself uses, read from its own item data files
# (DisplayName and InventoryCategory of each item's DI_ asset). The class path is
# the key. Items not listed here fall back to a name made from the file name.
ITEM_INFO = {
    '/Game/Items/ArmorSets/AcornSet/BPI_AcornSet_Helmet1.BPI_AcornSet_Helmet1_C': ('Haunted Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/AcornSet/BPI_AcornSet_Helmet2.BPI_AcornSet_Helmet2_C': ('Haunted Helmet (Angered)', 'Clothing'),
    '/Game/Items/ArmorSets/BackersSet/Arms/BPI_BackerSet_Arms.BPI_BackerSet_Arms_C': ('Backer Stone Vambraces', 'Clothing'),
    '/Game/Items/ArmorSets/BackersSet/Helmet/BPI_BackerSet_Helmet.BPI_BackerSet_Helmet_C': ('Backer Stone Mask', 'Clothing'),
    '/Game/Items/ArmorSets/BackersSet/Legs/BPI_BackerSet_Legs.BPI_BackerSet_Legs_C': ('Backer Stone Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/BackersSet/Torso/BPI_BackerSet_Torso.BPI_BackerSet_Torso_C': ('Backer Stone Breast', 'Clothing'),
    '/Game/Items/ArmorSets/BeeArmor2/Arms/BPI_BeeArmor2_Arms.BPI_BeeArmor2_Arms_C': ('Ironwing Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/BeeArmor2/Helmet/BPI_BeeArmor2_Helmet.BPI_BeeArmor2_Helmet_C': ('Ironwing Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/BeeArmor2/Legs/BPI_BeeArmor2_Legs.BPI_BeeArmor2_Legs_C': ('Ironwing Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/BeeArmor2/Torso/BPI_BeeArmor2_Torso.BPI_BeeArmor2_Torso_C': ('Ironwing Breastplate', 'Clothing'),
    '/Game/Items/ArmorSets/BlackAntSet1/Arms/BPI_BlackAntSet1_Arms.BPI_BlackAntSet1_Arms_C': ('Formic Vambraces (Black Ant)', 'Clothing'),
    '/Game/Items/ArmorSets/BlackAntSet1/Helmet/BPI_BlackAntSet1_Helmet.BPI_BlackAntSet1_Helmet_C': ('Formic Helmet (Black Ant)', 'Clothing'),
    '/Game/Items/ArmorSets/BlackAntSet1/Legs/BPI_BlackAntSet1_Legs.BPI_BlackAntSet1_Legs_C': ('Formic Greaves (Black Ant)', 'Clothing'),
    '/Game/Items/ArmorSets/BlackAntSet1/Torso/BPI_BlackAntSet1_Torso.BPI_BlackAntSet1_Torso_C': ('Formic Chestpiece (Black Ant)', 'Clothing'),
    '/Game/Items/ArmorSets/ChitinSet/Arms/BPI_ChitinArmor_Arms.BPI_ChitinArmor_Arms_C': ('Chitin Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/ChitinSet/Helmet/BPI_ChitinArmor_Helmet.BPI_ChitinArmor_Helmet_C': ('Chitin Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/ChitinSet/Legs/BPI_ChitinArmor_Legs.BPI_ChitinArmor_Legs_C': ('Chitin Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/ChitinSet/Torso/BPI_ChitinArmor_Torso.BPI_ChitinArmor_Torso_C': ('Chitin Pauldron', 'Clothing'),
    '/Game/Items/ArmorSets/DefaultArmor/Arms/BPI_DefaultArmor_Arms.BPI_DefaultArmor_Arms_C': ('Underdweller Sleeves', 'Clothing'),
    '/Game/Items/ArmorSets/DefaultArmor/Helmet/BPI_DefaultArmor_Helmet.BPI_DefaultArmor_Helmet_C': ('No Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/DefaultArmor/Legs/BPI_DefaultArmor_Legs.BPI_DefaultArmor_Legs_C': ('Underdweller Legs', 'Clothing'),
    '/Game/Items/ArmorSets/DefaultArmor/Torso/BPI_DefaultArmor_Torso.BPI_DefaultArmor_Torso_C': ('Underdweller Body Armour', 'Clothing'),
    '/Game/Items/ArmorSets/DrustanaSet1/Arms/BPI_DrustanaSet1_Arms.BPI_DrustanaSet1_Arms_C': ('Regal Vambraces (Drustana)', 'Clothing'),
    '/Game/Items/ArmorSets/DrustanaSet1/Helmet/BPI_DrustanaSet1_Helmet.BPI_DrustanaSet1_Helmet_C': ('Regal Mantle (Drustana)', 'Clothing'),
    '/Game/Items/ArmorSets/DrustanaSet1/Legs/BPI_DrustanaSet1_Legs.BPI_DrustanaSet1_Legs_C': ('Regal Greaves (Drustana)', 'Clothing'),
    '/Game/Items/ArmorSets/DrustanaSet1/Torso/BPI_DrustanaSet1_Torso.BPI_DrustanaSet1_Torso_C': ('Regal Plate (Drustana)', 'Clothing'),
    '/Game/Items/ArmorSets/EadricusHelmet/BPI_EadricusSet_Helmet.BPI_EadricusSet_Helmet_C': ("Tyrant's Crown", 'Clothing'),
    '/Game/Items/ArmorSets/GhostAntSet1/Arms/BPI_GhostAntSet1_Arms.BPI_GhostAntSet1_Arms_C': ('Bone Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/GhostAntSet1/Helmet/BPI_GhostAntSet1_Helmet.BPI_GhostAntSet1_Helmet_C': ('Bone Helm', 'Clothing'),
    '/Game/Items/ArmorSets/GhostAntSet1/Legs/BPI_GhostAntSet1_Legs.BPI_GhostAntSet1_Legs_C': ('Bone Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/GhostAntSet1/Torso/BPI_GhostAntSet1_Torso.BPI_GhostAntSet1_Torso_C': ('Bone Plating', 'Clothing'),
    '/Game/Items/ArmorSets/IcarusSet1/Arms/BPI_IcarusSet_Arms.BPI_IcarusSet_Arms_C': ('Icarus Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/IcarusSet1/Helmet/BPI_IcarusSet_Helmet.BPI_IcarusSet_Helmet_C': ('Icarus Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/IcarusSet1/Legs/BPI_IcarusSet_Legs.BPI_IcarusSet_Legs_C': ('Icarus Leggings', 'Clothing'),
    '/Game/Items/ArmorSets/IcarusSet1/Torso/BPI_IcarusSet_Torso.BPI_IcarusSet_Torso_C': ('Icarus Pauldron', 'Clothing'),
    '/Game/Items/ArmorSets/LisandraSet1/Arms/BPI_LisandraSet1_Arms.BPI_LisandraSet1_Arms_C': ('Faction Silkweave Arms', 'Clothing'),
    '/Game/Items/ArmorSets/LisandraSet1/Helmet/BPI_LisandraSet1_Helmet.BPI_LisandraSet1_Helmet_C': ('Silkweave Mask (Lisandra)', 'Clothing'),
    '/Game/Items/ArmorSets/LisandraSet1/Legs/BPI_LisandraSet1_Legs.BPI_LisandraSet1_Legs_C': ('Silkweave Leggings (Lisandra)', 'Clothing'),
    '/Game/Items/ArmorSets/LisandraSet1/Torso/BPI_LisandraSet1_Torso.BPI_LisandraSet1_Torso_C': ('Silkweave Torso (Lisandra)', 'Clothing'),
    '/Game/Items/ArmorSets/MantisSet/Arms/BPI_MantisSet_Arms.BPI_MantisSet_Arms_C': ('Serrated Vanbraces', 'Clothing'),
    '/Game/Items/ArmorSets/MantisSet/Helmet/BPI_MantisSet_Helmet.BPI_MantisSet_Helmet_C': ('Serrated Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/MantisSet/Legs/BPI_MantisSet_Legs.BPI_MantisSet_Legs_C': ('Serrated Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/MantisSet/Torso/BPI_MantisSet_Torso.BPI_MantisSet_Torso_C': ('Serrated Chestpiece', 'Clothing'),
    '/Game/Items/ArmorSets/MirmekSet1/Arms/BPI_MirmekSet1_Arms.BPI_MirmekSet1_Arms_C': ('Formic Vambraces (Mirmek)', 'Clothing'),
    '/Game/Items/ArmorSets/MirmekSet1/Helmet/BPI_MirmekSet1_Helmet.BPI_MirmekSet1_Helmet_C': ('Formic Helmet (Mirmek)', 'Clothing'),
    '/Game/Items/ArmorSets/MirmekSet1/Legs/BPI_MirmekSet1_Legs.BPI_MirmekSet1_Legs_C': ('Formic Greaves (Mirmek)', 'Clothing'),
    '/Game/Items/ArmorSets/MirmekSet1/Torso/BPI_MirmekSet1_Torso.BPI_MirmekSet1_Torso_C': ('Formic Chestpiece (Mirmek)', 'Clothing'),
    '/Game/Items/ArmorSets/Misc/JumpingLegs/BPI_JumpingBoots.BPI_JumpingBoots_C': ('Jumping Boots', 'Clothing'),
    '/Game/Items/ArmorSets/PrimalSet1/Arms/BPI_PrimalSet1_Arms.BPI_PrimalSet1_Arms_C': ('Primal Wrappings (Primal)', 'Clothing'),
    '/Game/Items/ArmorSets/PrimalSet1/Helmet/BPI_PrimalSet1_Helmet.BPI_PrimalSet1_Helmet_C': ('Primal Cowl (Primal)', 'Clothing'),
    '/Game/Items/ArmorSets/PrimalSet1/Legs/BPI_PrimalSet1_Legs.BPI_PrimalSet1_Legs_C': ('Primal Leggings (Primal)', 'Clothing'),
    '/Game/Items/ArmorSets/PrimalSet1/Torso/BPI_PrimalSet1_Torso.BPI_PrimalSet1_Torso_C': ('Primal Tunic (Primal)', 'Clothing'),
    '/Game/Items/ArmorSets/PyriteSet/Arms/BPI_PyriteSet_Arms.BPI_PyriteSet_Arms_C': ('Pyrite Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/PyriteSet/Helmet/BPI_PyriteSet_Helmet.BPI_PyriteSet_Helmet_C': ('Pyrite Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/PyriteSet/Legs/BPI_PyriteSet_Legs.BPI_PyriteSet_Legs_C': ('Pyrite Leggings', 'Clothing'),
    '/Game/Items/ArmorSets/PyriteSet/Torso/BPI_PyriteSet_Torso.BPI_PyriteSet_Torso_C': ('Pyrite Pauldron', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet/Arms/BPI_RodentSet_Arms.BPI_RodentSet_Arms_C': ('Rodent Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet/Helmet/BPI_RodentSet_Helmet.BPI_RodentSet_Helmet_C': ('Rodent Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet/Legs/BPI_RodentSet_Legs.BPI_RodentSet_Legs_C': ('Rodent Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet/Torso/BPI_RodentSet_Torso.BPI_RodentSet_Torso_C': ('Rodent Plating', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet2/Arms/BPI_WhiteRodentSet_Arms.BPI_WhiteRodentSet_Arms_C': ('White Rodent Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet2/Helmet/BPI_WhiteRodentSet_Helmet.BPI_WhiteRodentSet_Helmet_C': ('White Rodent Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet2/Legs/BPI_WhiteRodentSet_Legs.BPI_WhiteRodentSet_Legs_C': ('White Rodent Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/RodentSet2/Torso/BPI_WhiteRodentSet_Torso.BPI_WhiteRodentSet_Torso_C': ('White Rodent Plating', 'Clothing'),
    '/Game/Items/ArmorSets/RoyalBeeSet2/Arms/BPI_RoyalBeeSet2_Arms.BPI_RoyalBeeSet2_Arms_C': ('Regal Vambraces (Royal Bee)', 'Clothing'),
    '/Game/Items/ArmorSets/RoyalBeeSet2/Helmet/BPI_RoyalBeeSet2_Helmet.BPI_RoyalBeeSet2_Helmet_C': ('Regal Mantle (Royal Bee)', 'Clothing'),
    '/Game/Items/ArmorSets/RoyalBeeSet2/Legs/BPI_RoyalBeeSet2_Legs.BPI_RoyalBeeSet2_Legs_C': ('Regal Greaves (Royal Bee)', 'Clothing'),
    '/Game/Items/ArmorSets/RoyalBeeSet2/Torso/BPI_RoyalBeeSet2_Torso.BPI_RoyalBeeSet2_Torso_C': ('Regal Plate (Royal Bee)', 'Clothing'),
    '/Game/Items/ArmorSets/RufousMask/BPI_RufousSet_Helmet.BPI_RufousSet_Helmet_C': ('Rufous Mask', 'Clothing'),
    '/Game/Items/ArmorSets/ScorpiolaminateSet/Arms/BPI_ScorpiolaminateSet_Arms.BPI_ScorpiolaminateSet_Arms_C': ('Scorpiolaminate Vambrace', 'Clothing'),
    '/Game/Items/ArmorSets/ScorpiolaminateSet/Helmet/BPI_ScorpiolaminateSet_Helmet.BPI_ScorpiolaminateSet_Helmet_C': ('Scorpiolaminate Helmet', 'Clothing'),
    '/Game/Items/ArmorSets/ScorpiolaminateSet/Legs/BPI_ScorpiolaminateSet_Legs.BPI_ScorpiolaminateSet_Legs_C': ('Scorpiolaminate Leggings', 'Clothing'),
    '/Game/Items/ArmorSets/ScorpiolaminateSet/Torso/BPI_ScorpiolaminateSet_Torso.BPI_ScorpiolaminateSet_Torso_C': ('Scorpiolaminate Chest', 'Clothing'),
    '/Game/Items/ArmorSets/SkadiSet1/Arms/BPI_SkadiSet1_Arms.BPI_SkadiSet1_Arms_C': ('Primal Wrappings (Skadi)', 'Clothing'),
    '/Game/Items/ArmorSets/SkadiSet1/Helmet/BPI_SkadiSet1_Helmet.BPI_SkadiSet1_Helmet_C': ('Primal Cowl (Skadi)', 'Clothing'),
    '/Game/Items/ArmorSets/SkadiSet1/Legs/BPI_SkadiSet1_Legs.BPI_SkadiSet1_Legs_C': ('Primal Leggings (Skadi)', 'Clothing'),
    '/Game/Items/ArmorSets/SkadiSet1/Torso/BPI_SkadiSet1_Torso.BPI_SkadiSet1_Torso_C': ('Primal Tunic (Skadi)', 'Clothing'),
    '/Game/Items/ArmorSets/SpiderSet1/Arms/BPI_SpiderSet1_Arms.BPI_SpiderSet1_Arms_C': ('Silkweave Arms', 'Clothing'),
    '/Game/Items/ArmorSets/SpiderSet1/Helmet/BPI_SpiderSet1_Helmet.BPI_SpiderSet1_Helmet_C': ('Silkweave Mask (Spider)', 'Clothing'),
    '/Game/Items/ArmorSets/SpiderSet1/Legs/BPI_SpiderSet1_Legs.BPI_SpiderSet1_Legs_C': ('Silkweave Leggings (Spider)', 'Clothing'),
    '/Game/Items/ArmorSets/SpiderSet1/Torso/BPI_SpiderSet1_Torso.BPI_SpiderSet1_Torso_C': ('Silkweave Torso (Spider)', 'Clothing'),
    '/Game/Items/ArmorSets/StoneSet1/Arms/BPI_SentinelSet1_Arms.BPI_SentinelSet1_Arms_C': ('Stone Vambraces', 'Clothing'),
    '/Game/Items/ArmorSets/StoneSet1/Helmet/BPI_SentinelSet1_Helmet.BPI_SentinelSet1_Helmet_C': ('Stone Mask', 'Clothing'),
    '/Game/Items/ArmorSets/StoneSet1/Legs/BPI_SentinelSet1_Legs.BPI_SentinelSet1_Legs_C': ('Stone Greaves', 'Clothing'),
    '/Game/Items/ArmorSets/StoneSet1/Torso/BPI_SentinelSet1_Torso.BPI_SentinelSet1_Torso_C': ('Stone Breast', 'Clothing'),
    '/Game/Items/ArmorSets/TravelerSet/Arms/BPI_TravelerSet_Arms.BPI_TravelerSet_Arms_C': ("Traveler's Gauntlets", 'Clothing'),
    '/Game/Items/ArmorSets/TravelerSet/Legs/BPI_TravelerSet_Legs.BPI_TravelerSet_Legs_C': ("Traveler's Legs", 'Clothing'),
    '/Game/Items/ArmorSets/TravelerSet/Torso/BPI_TravelerSet_Torso.BPI_TravelerSet_Torso_C': ("Traveler's Torso", 'Clothing'),
    '/Game/Items/ArmorSets/VanguardColdSet/Arms/BPI_VanguardCold_Arms.BPI_VanguardCold_Arms_C': ('Padded Bracers', 'Clothing'),
    '/Game/Items/ArmorSets/VanguardColdSet/Legs/BPI_VanguardCold_Legs.BPI_VanguardCold_Legs_C': ('Padded Breeches', 'Clothing'),
    '/Game/Items/ArmorSets/VanguardColdSet/Torso/BPI_VanguardCold_Torso.BPI_VanguardCold_Torso_C': ('Padded Wrap', 'Clothing'),
    '/Game/Items/ArmorSets/VanguardHeatSet/Arms/BPI_VanguardHeat_Arms.BPI_VanguardHeat_Arms_C': ('Light Gauntlets', 'Clothing'),
    '/Game/Items/ArmorSets/VanguardHeatSet/Legs/BPI_VanguardHeat_Legs.BPI_VanguardHeat_Legs_C': ('Light Leggings', 'Clothing'),
    '/Game/Items/ArmorSets/VanguardHeatSet/Torso/BPI_VanguardHeat_Torso.BPI_VanguardHeat_Torso_C': ('Light Singlet', 'Clothing'),
    '/Game/Items/ArmorSets/WiccanSet1/Arms/BPI_WiccanSet1_Arms.BPI_WiccanSet1_Arms_C': ("Healer's Guard", 'Clothing'),
    '/Game/Items/ArmorSets/WiccanSet1/Helmet/BPI_WiccanSet1_Helmet.BPI_WiccanSet1_Helmet_C': ("Healer's Mask", 'Clothing'),
    '/Game/Items/ArmorSets/WiccanSet1/Legs/BPI_WiccanSet1_Legs.BPI_WiccanSet1_Legs_C': ("Healer's Dirndl", 'Clothing'),
    '/Game/Items/ArmorSets/WiccanSet1/Torso/BPI_WiccanSet1_Torso.BPI_WiccanSet1_Torso_C': ("Healer's Chestplate", 'Clothing'),
    '/Game/Items/ArmorSets/WyrdWeaverSet/Arms/BPI_WyrdweaverSet_Arms.BPI_WyrdweaverSet_Arms_C': ('Wyrd-corrupted Maniquettes', 'Clothing'),
    '/Game/Items/ArmorSets/WyrdWeaverSet/Helmet/BPI_WyrdweaverSet_Helmet.BPI_WyrdweaverSet_Helmet_C': ('Wyrd-corrupted Hood', 'Clothing'),
    '/Game/Items/ArmorSets/WyrdWeaverSet/Legs/BPI_WyrdweaverSet_Legs.BPI_WyrdweaverSet_Legs_C': ('Wyrd-corrupted Skirt', 'Clothing'),
    '/Game/Items/ArmorSets/WyrdWeaverSet/Torso/BPI_WyrdweaverSet_Torso.BPI_WyrdweaverSet_Torso_C': ('Wyrd-corrupted Robe', 'Clothing'),
    '/Game/Items/Baits/BPI_Bait_Basic.BPI_Bait_Basic_C': ('Simple Bait', 'Resources'),
    '/Game/Items/Baits/BPI_Bait_Delicious.BPI_Bait_Delicious_C': ('Delicious Bait', 'Resources'),
    '/Game/Items/Baits/BPI_Bait_Superb.BPI_Bait_Superb_C': ('Superb Bait', 'Resources'),
    '/Game/Items/Baits/BPI_Bait_Tasty.BPI_Bait_Tasty_C': ('Tasty Bait', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_BlackSpiderBait.BPI_BlackSpiderBait_C': ('Wolf Spider Treat', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_DamselflyBait.BPI_DamselflyBait_C': ('Damselfly Treat', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_GeckoBait.BPI_GeckoBait_C': ('Gecko Treat', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_GrasshopperBait.BPI_GrasshopperBait_C': ('Grasshopper Treat', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_HornetBait.BPI_HornetBait_C': ('Hornet Treat', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_LadybugTravelingKit.BPI_LadybugTravelingKit_C': ('Ladybug Travel Kit', 'Resources'),
    '/Game/Items/Baits/Old_Bait/BPI_ScorpionBait.BPI_ScorpionBait_C': ('Scorpion Treat', 'Resources'),
    '/Game/Items/Consumables/AetherinTunnelKey/BPI_AetherinTunnelKey.BPI_AetherinTunnelKey_C': ('Aetherin Tunnel Key', 'Items'),
    '/Game/Items/Consumables/ApotecharyTable/BloodPotion/BPI_Con_BloodPotion.BPI_Con_BloodPotion_C': ('Blood Potion', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/HealthElixir/BPI_Con_HealthElixir.BPI_Con_HealthElixir_C': ('Health Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/HealthElixirGreater/BPI_Con_HealthElixirGreater.BPI_Con_HealthElixirGreater_C': ('Greater Health Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/HealthElixirLesser/BPI_Con_HealthElixirLesser.BPI_Con_HealthElixirLesser_C': ('Lesser Health Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/JesterBrew/BPI_Con_JesterBrew.BPI_Con_JesterBrew_C': ('Jester Brew', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/LichenElixir/BPI_Con_LichenElixir.BPI_Con_LichenElixir_C': ('Lichen Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/LichenElixirGreater/BPI_Con_LichenElixirGreater.BPI_Con_LichenElixirGreater_C': ('Greater Lichen Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/LichenElixirLesser/BPI_Con_LichenElixirLesser.BPI_Con_LichenElixirLesser_C': ('Lesser Lichen Elixir', 'Healing'),
    '/Game/Items/Consumables/ApotecharyTable/PoisonAntidote/BPI_Con_PoisonAntidote.BPI_Con_PoisonAntidote_C': ('Poison Antidote', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/PoisonResistanceBrew/BPI_Con_PoisonResistanceBrew.BPI_Con_PoisonResistanceBrew_C': ('Poison Resistance Brew', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/PoisonResistanceBrewLesser/BPI_Con_PoisonResistanceBrewLesser.BPI_Con_PoisonResistanceBrewLesser_C': ('Lesser Poison Resistance Brew', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/RodentBrew/BPI_Con_RodentBrew.BPI_Con_RodentBrew_C': ('Rodent Brew', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/StaminaTonic/BPI_Con_StaminaTonic.BPI_Con_StaminaTonic_C': ('Stamina Tonic', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/StaminaTonicGreater/BPI_Con_StaminaTonicGreater.BPI_Con_StaminaTonicGreater_C': ('Greater Stamina Tonic', 'Consumables'),
    '/Game/Items/Consumables/ApotecharyTable/StaminaTonicLesser/BPI_Con_StaminaTonicLesser.BPI_Con_StaminaTonicLesser_C': ('Lesser Stamina Tonic', 'Healing'),
    '/Game/Items/Consumables/Campfire/AntSkewer/BPI_Con_AntSkewer.BPI_Con_AntSkewer_C': ('Ant Skewer', 'Consumables'),
    '/Game/Items/Consumables/Campfire/BloodSausage/BPI_Con_BloodSausage.BPI_Con_BloodSausage_C': ('Beetle Sausage', 'Consumables'),
    '/Game/Items/Consumables/Campfire/GrilledGrasshopperLeg/BPI_Con_GrilledGrasshopperLeg.BPI_Con_GrilledGrasshopperLeg_C': ('Grilled Grasshopper Legs', 'Consumables'),
    '/Game/Items/Consumables/Campfire/LubberRoast/BPI_Con_LubberRoast.BPI_Con_LubberRoast_C': ('Lubber Roast', 'Consumables'),
    '/Game/Items/Consumables/Campfire/MushroomSteak/BPI_Con_MushroomSteak.BPI_Con_MushroomSteak_C': ('Mushroom Steak', 'Consumables'),
    '/Game/Items/Consumables/Campfire/PixieOmelette/BPI_Con_PixieOmelette.BPI_Con_PixieOmelette_C': ('Pixie Omelette', 'Consumables'),
    '/Game/Items/Consumables/Campfire/RedJerky/BPI_Con_RedJerky.BPI_Con_RedJerky_C': ('Red Jerky', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/BlackberryJam/BPI_Con_BlackberryJam.BPI_Con_BlackberryJam_C': ('Blackberry Jam', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/BloodSoup/BPI_Con_BloodSoup.BPI_Con_BloodSoup_C': ('Blood Soup', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/BoiledPoisonedMushroom/BPI_Con_BoiledPoisonedMushroom.BPI_Con_BoiledPoisonedMushroom_C': ('Boiled Poisonous Mushroom', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/FayChowder/BPI_Con_FayChowder.BPI_Con_FayChowder_C': ('Fay Chowder', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/FireflyBalm/BPI_Con_FireflyBalm.BPI_Con_FireflyBalm_C': ('Firefly Balm', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/ForestDelight/BPI_Con_ForestDelight.BPI_Con_ForestDelight_C': ('Forest Delight', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/GarlicPudding/BPI_Con_GarlicPudding.BPI_Con_GarlicPudding_C': ('Garlic Pudding', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/OffalBroth/BPI_Con_OffalBroth.BPI_Con_OffalBroth_C': ('Offal Broth', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/ReishiSoup/BPI_Con_ReishiSoup.BPI_Con_ReishiSoup_C': ('Reishi Soup', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/SpiderStew/BPI_Con_SpiderStew.BPI_Con_SpiderStew_C': ('Spider Stew', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/StrawberryJam/BPI_Con_StrawberryJam.BPI_Con_StrawberryJam_C': ('Strawberry Jam', 'Consumables'),
    '/Game/Items/Consumables/Cauldron/WoodlandBroth/BPI_Con_WoodlandBroth.BPI_Con_WoodlandBroth_C': ('Sorrel Broth', 'Consumables'),
    '/Game/Items/Consumables/ElixirOfLife/BPI_ElixirOfLife.BPI_ElixirOfLife_C': ('Elixir of Life', 'Items'),
    '/Game/Items/Consumables/Halloween/Candy_Corn/BPI_Con_CandyCorn.BPI_Con_CandyCorn_C': ('Candy Corn', 'Consumables'),
    '/Game/Items/Consumables/Schematic/TelsonHammer/BPI_Schematic_TelsonHammer.BPI_Schematic_TelsonHammer_C': ('Schematic: Telson Hammer', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/BlackberryCake/BPI_Con_BlackberryCake.BPI_Con_BlackberryCake_C': ('Blackberry Cake', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/CaramelizedAntHead/BPI_Con_CaramelizedAntHead.BPI_Con_CaramelizedAntHead_C': ('Caramelized Ant Head', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/CaramelizedBeeHead/BPI_Con_CaramelizedBeeHead.BPI_Con_CaramelizedBeeHead_C': ('Caramelized Bee Head', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/CaramelizedSpiderHead/BPI_Con_CaramelizedSpiderHead.BPI_Con_CaramelizedSpiderHead_C': ('Caramelized Spider Head', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/Caramelized_MantisHead/BPI_Con_CaramelizedMantisHead.BPI_Con_CaramelizedMantisHead_C': ('Caramelized Mantis Head', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/HerptileRoulade/BPI_Con_HerptileRoulade.BPI_Con_HerptileRoulade_C': ('Herptile Roulade', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/HoneyBiscuits/BPI_Con_HoneyBiscuits.BPI_Con_HoneyBiscuits_C': ('Honey Biscuits', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/Rodent_Dumpling/BPI_Con_RodentDumpling.BPI_Con_RodentDumpling_C': ('Rodent Dumpling', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/SeedPie/BPI_Con_SeedPie.BPI_Con_SeedPie_C': ('Seeds Pie', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/SmallfolkCasserole/BPI_Con_SmallfolkCasserole.BPI_Con_SmallfolkCasserole_C': ('Smallfolk Casserole', 'Consumables'),
    '/Game/Items/Consumables/StoneOven/StrawberryCake/BPI_Con_StrawberryCake.BPI_Con_StrawberryCake_C': ('Strawberry Cake', 'Consumables'),
    '/Game/Items/Consumables/Uncooked/BeetleHeart/BPI_BeetleHeart.BPI_BeetleHeart_C': ('Beetle Heart', 'Resources'),
    '/Game/Items/Consumables/Uncooked/Blackberry/BPI_Blackberry.BPI_Blackberry_C': ('Blackberry', 'Resources'),
    '/Game/Items/Consumables/Uncooked/BugLymph/BPI_BugLymph.BPI_BugLymph_C': ("Bug's Lymph", 'Resources'),
    '/Game/Items/Consumables/Uncooked/CupLichen/BPI_CupLichen_pick-up.BPI_CupLichen_pick-up_C': ('Cup Lichen', 'Resources'),
    '/Game/Items/Consumables/Uncooked/ForestStrawberry/BPI_ForestStrawberry.BPI_ForestStrawberry_C': ('Wild Strawberry', 'Resources'),
    '/Game/Items/Consumables/Uncooked/HoneyCrumble/BPI_HoneyCrumble.BPI_HoneyCrumble_C': ('Honey Crumble', 'Resources'),
    '/Game/Items/Consumables/Uncooked/InsectEgg/BPI_InsectEgg.BPI_InsectEgg_C': ('Insect Gelatine', 'Resources'),
    '/Game/Items/Consumables/Uncooked/Lichen/BPI_Lichen.BPI_Lichen_C': ('Lichen', 'Resources'),
    '/Game/Items/Consumables/Uncooked/MushroomEdible/BPI_MushroomEdible.BPI_MushroomEdible_C': ('Edible Mushroom', 'Resources'),
    '/Game/Items/Consumables/Uncooked/MushroomPoisonous/BPI_MushroomPoisonous.BPI_MushroomPoisonous_C': ('Poisonous Mushroom', 'Resources'),
    '/Game/Items/Consumables/Uncooked/ReishiMushroom/BPI_ReishiMushroom.BPI_ReishiMushroom_C': ('Reishi Mushroom', 'Resources'),
    '/Game/Items/Consumables/Uncooked/RoachMeat/BPI_RoachMeat.BPI_RoachMeat_C': ('Roach Meat', 'Resources'),
    '/Game/Items/Consumables/Uncooked/SpiderEye/BPI_SpiderEye.BPI_SpiderEye_C': ('Spider Eye', 'Resources'),
    '/Game/Items/Consumables/Uncooked/ToadFlesh/BPI_ToadFlesh.BPI_ToadFlesh_C': ('Frog Flesh', 'Resources'),
    '/Game/Items/Consumables/Workbench/ClayPatch/BPI_Con_ClayPatch.BPI_Con_ClayPatch_C': ('Clay Bandage', 'Healing'),
    '/Game/Items/Consumables/Workbench/DroneBandage/BPI_Con_DroneBandage.BPI_Con_DroneBandage_C': ('Healing Patch', 'Healing'),
    '/Game/Items/Consumables/Workbench/RepairKit/BPI_Con_RepairKit.BPI_Con_RepairKit_C': ('Repair Kit', 'Misc'),
    '/Game/Items/Consumables/Workbench/SimpleBandage/BPI_Con_SimpleBandage.BPI_Con_SimpleBandage_C': ('Simple Bandage', 'Healing'),
    '/Game/Items/Consumables/WyrdweaverTable/WyrdElixir_Greater/BPI_Con_WyrdElixir_Greater.BPI_Con_WyrdElixir_Greater_C': ('Greater Wyrd Elixir', 'Healing'),
    '/Game/Items/Consumables/WyrdweaverTable/WyrdElixir_Lesser/BPI_Con_WyrdElixir_Lesser.BPI_Con_WyrdElixir_Lesser_C': ('Lesser Wyrd Elixir', 'Healing'),
    '/Game/Items/Deployable/Defensive/Bones/BPI_FloorSpikes_BoneBlades.BPI_FloorSpikes_BoneBlades_C': ('Bone Blades', 'Misc'),
    '/Game/Items/Deployable/Defensive/Bones/BPI_SpikeWall_X_BoneBlades.BPI_SpikeWall_X_BoneBlades_C': ('Bone Blades (X-shaped)', 'Misc'),
    '/Game/Items/Deployable/Defensive/Cobwebs/BPI_CobWebWall_X_01.BPI_CobWebWall_X_01_C': ('Cobweb Wall', 'Misc'),
    '/Game/Items/Deployable/Defensive/Cobwebs/BPI_FloorSpikes_Cobwebs.BPI_FloorSpikes_Cobwebs_C': ('Cobweb Morass', 'Misc'),
    '/Game/Items/Deployable/Defensive/Honey/BPI_FloorSpikes_HoneyPuddle.BPI_FloorSpikes_HoneyPuddle_C': ('Honey Puddle', 'Misc'),
    '/Game/Items/Deployable/Defensive/Metal/BPI_FloorSpikes_Metal.BPI_FloorSpikes_Metal_C': ('Metal Spikes', 'Misc'),
    '/Game/Items/Deployable/Defensive/Metal/BPI_SpikeWall_X_Metal.BPI_SpikeWall_X_Metal_C': ('Metal Spikes (X-shaped)', 'Misc'),
    '/Game/Items/Deployable/Defensive/Stingers/BPI_FloorSpikes_Stingers.BPI_FloorSpikes_Stingers_C': ('Stinger Spikes', 'Misc'),
    '/Game/Items/Deployable/Defensive/Stingers/BPI_SpikeWall_X_RazorWireMandible.BPI_SpikeWall_X_RazorWireMandible_C': ('Mandible Razorwire', 'Misc'),
    '/Game/Items/Deployable/Defensive/Wood/BPI_FloorSpikes_Wood.BPI_FloorSpikes_Wood_C': ('Wood Spikes', 'Misc'),
    '/Game/Items/Deployable/Defensive/Wood/BPI_SpikeWall_X_Wood.BPI_SpikeWall_X_Wood_C': ('Wood Spikes (X-shaped)', 'Misc'),
    '/Game/Items/Deployable/DeployableTest/BPI_DeployableTest.BPI_DeployableTest_C': ('DeployableTest', 'Tools'),
    '/Game/Items/Deployable/Landmine/BPI_Landmine_Firesand.BPI_Landmine_Firesand_C': ('Firesand Mine', 'Misc'),
    '/Game/Items/Deployable/Landmine/BPI_Landmine_Stink.BPI_Landmine_Stink_C': ('Stink Mine', 'Misc'),
    '/Game/Items/Deployable/Resonator/BPI_Resonator.BPI_Resonator_C': ('Crystal Attuner', 'Misc'),
    '/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Advanced.BPI_TamingTrap_Advanced_C': ('Advanced Taming Trap', 'Misc'),
    '/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Basic.BPI_TamingTrap_Basic_C': ('Basic Taming Trap', 'Misc'),
    '/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Improved.BPI_TamingTrap_Improved_C': ('Improved Taming Trap', 'Misc'),
    '/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Supreme.BPI_TamingTrap_Supreme_C': ('Supreme Taming Trap', 'Misc'),
    '/Game/Items/Gear/Wings/DrustanaWings1/BPI_DrustanaWings1.BPI_DrustanaWings1_C': ('Butterfly Gliding Wings', 'Clothing'),
    '/Game/Items/Gear/Wings/Eadricarus/BPI_EadricusGlidingWings.BPI_EadricusGlidingWings_C': ("Tyrant's Wings", 'Clothing'),
    '/Game/Items/Gear/Wings/Icarus/BPI_IcarusGlidingWings.BPI_IcarusGlidingWings_C': ('Icarus Gliding Wings', 'Clothing'),
    '/Game/Items/Gear/Wings/Sapphire/BPI_SapphireGlidingWings.BPI_SapphireGlidingWings_C': ('Sapphire Gliding Wings', 'Clothing'),
    '/Game/Items/Gear/Wings/Simple/BPI_SimpleGlidingWings.BPI_SimpleGlidingWings_C': ('Simple Gliding Wings', 'Clothing'),
    '/Game/Items/Gear/Wings/SkadiWings1/BPI_SkadiWings1.BPI_SkadiWings1_C': ('Leather Gliding Wings', 'Clothing'),
    '/Game/Items/Other/BPI_AncientCloverSeal.BPI_AncientCloverSeal_C': ('Ancient Clover Seal', 'Items'),
    '/Game/Items/Other/BPI_CloverLeafJewel_Blue.BPI_CloverLeafJewel_Blue_C': ('Clover Leaf Jewel - Blue', 'Items'),
    '/Game/Items/Other/BPI_CloverLeafJewel_Green.BPI_CloverLeafJewel_Green_C': ('Clover Leaf Jewel - Green', 'Items'),
    '/Game/Items/Other/BPI_CloverLeafJewel_Red.BPI_CloverLeafJewel_Red_C': ('Clover Leaf Jewel - Red', 'Items'),
    '/Game/Items/Other/BPI_CloverLeafJewel_Yellow.BPI_CloverLeafJewel_Yellow_C': ('Clover Leaf Jewel - Yellow', 'Items'),
    '/Game/Items/Other/BPI_Coin.BPI_Coin_C': ('Hoots', 'Items'),
    '/Game/Items/Other/BPI_ContributionPoint.BPI_ContributionPoint_C': ('Contribution Points', 'Items'),
    '/Game/Items/Other/BPI_HealingPotionRecipe_TopHalf.BPI_HealingPotionRecipe_TopHalf_C': ('Ancient Scroll', 'Items'),
    '/Game/Items/Other/BPI_OldTongueTome.BPI_OldTongueTome_C': ('Tome of the Unspoken Old Tongue', 'Items'),
    '/Game/Items/Other/SummoningPebble/BPI_SummoningPebble.BPI_SummoningPebble_C': ('Summoning Pebble', 'Items'),
    '/Game/Items/Projectiles/FireArrow/BPI_FireArrow.BPI_FireArrow_C': ('Fire Arrow', 'Ammo'),
    '/Game/Items/Projectiles/FlintArrow/BPI_FlintArrow.BPI_FlintArrow_C': ('Flint Arrow', 'Ammo'),
    '/Game/Items/Projectiles/Hook/BPI_Hook.BPI_Hook_C': ('Hook', 'Ammo'),
    '/Game/Items/Projectiles/IronAmmo/BPI_IronAmmo.BPI_IronAmmo_C': ('Iron Ammo', 'Ammo'),
    '/Game/Items/Projectiles/LongArrow/BPI_LongArrow.BPI_LongArrow_C': ('Long Arrow', 'Ammo'),
    '/Game/Items/Projectiles/PoisonArrow/BPI_PoisonArrow.BPI_PoisonArrow_C': ('Poison Arrow', 'Ammo'),
    '/Game/Items/Projectiles/PoisonDart/BPI_PoisonDart.BPI_PoisonDart_C': ('Poisoned Dart', 'Ammo'),
    '/Game/Items/Projectiles/PyriteArrow/BPI_PyriteArrow.BPI_PyriteArrow_C': ('Icarus Arrow', 'Ammo'),
    '/Game/Items/Projectiles/UrticatingDart/BPI_UrticatingDart.BPI_UrticatingDart_C': ('Urticating Dart', 'Ammo'),
    '/Game/Items/Projectiles/WoodArrow/BPI_WoodArrow.BPI_WoodArrow_C': ('Wood Arrow', 'Ammo'),
    '/Game/Items/RangedWeapons/Blowgun/BPI_Blowgun.BPI_Blowgun_C': ('Blowgun', 'Weapons'),
    '/Game/Items/RangedWeapons/Bow/ChitinBow/BPI_ChitinBow.BPI_ChitinBow_C': ('Chitin Bow', 'Weapons'),
    '/Game/Items/RangedWeapons/Bow/CompositeBow/BPI_CompositeBow.BPI_CompositeBow_C': ('Composite Bow', 'Weapons'),
    '/Game/Items/RangedWeapons/Bow/RecurveBow/BPI_RecurveBow.BPI_RecurveBow_C': ('Recurve Bow', 'Weapons'),
    '/Game/Items/RangedWeapons/Bow/SimpleBow/BPI_SimpleBow.BPI_SimpleBow_C': ('Simple Bow', 'Weapons'),
    '/Game/Items/RangedWeapons/Bow/YuletideRecurveBow/BPI_YuletideRecurveBow.BPI_YuletideRecurveBow_C': ('Yuletide Recurve Bow', 'Weapons'),
    '/Game/Items/RangedWeapons/Firearms/HandCannon/BPI_HandCannon.BPI_HandCannon_C': ('Hand Cannon', 'Weapons'),
    '/Game/Items/RangedWeapons/Firearms/Musket/BPI_Musket.BPI_Musket_C': ('Musket', 'Weapons'),
    '/Game/Items/RangedWeapons/Grenade/Firesand/BPI_FiresandGrenade.BPI_FiresandGrenade_C': ('Firesand Bomb', 'Ammo'),
    '/Game/Items/RangedWeapons/Grenade/StinkBomb/BPI_StinkBomb.BPI_StinkBomb_C': ('Stink Bomb', 'Ammo'),
    '/Game/Items/Resources/BPI_Acorn.BPI_Acorn_C': ('Acorn', 'Consumables'),
    '/Game/Items/Resources/BPI_AlbinoSpiderEye.BPI_AlbinoSpiderEye_C': ('Albino Spider Eye', 'Resources'),
    '/Game/Items/Resources/BPI_AmphibianHide.BPI_AmphibianHide_C': ('Herptile Hide', 'Resources'),
    '/Game/Items/Resources/BPI_AmphibianLeather.BPI_AmphibianLeather_C': ('Herptile Leather', 'Resources'),
    '/Game/Items/Resources/BPI_AntHead.BPI_AntHead_C': ('Ant Head', 'Resources'),
    '/Game/Items/Resources/BPI_AntMandible.BPI_AntMandible_C': ('Bull Ant Mandible', 'Resources'),
    '/Game/Items/Resources/BPI_Bark.BPI_Bark_C': ('Bark', 'Fuel'),
    '/Game/Items/Resources/BPI_BeeHead.BPI_BeeHead_C': ('Bee Head', 'Resources'),
    '/Game/Items/Resources/BPI_BloodDrop.BPI_BloodDrop_C': ('Blood Sac', 'Resources'),
    '/Game/Items/Resources/BPI_BlueTitEgg.BPI_BlueTitEgg_C': ('Blue Tit Egg', 'Resources'),
    '/Game/Items/Resources/BPI_BoneFragments.BPI_BoneFragments_C': ('Bone Fragments', 'Resources'),
    '/Game/Items/Resources/BPI_Bones.BPI_Bones_C': ('Bones', 'Resources'),
    '/Game/Items/Resources/BPI_Bottlecap.BPI_Bottlecap_C': ('Bottlecap', 'Resources'),
    '/Game/Items/Resources/BPI_Charcoal.BPI_Charcoal_C': ('Charcoal', 'Fuel'),
    '/Game/Items/Resources/BPI_Chitin.BPI_Chitin_C': ('Chitin', 'Resources'),
    '/Game/Items/Resources/BPI_Clay.BPI_Clay_C': ('Clay', 'Resources'),
    '/Game/Items/Resources/BPI_ClayMortar.BPI_ClayMortar_C': ('Clay Mortar', 'Resources'),
    '/Game/Items/Resources/BPI_ColonySpiderAbdomen.BPI_ColonySpiderAbdomen_C': ('Colony Spider Abdomen', 'Resources'),
    '/Game/Items/Resources/BPI_CrystalByproduct.BPI_CrystalByproduct_C': ('Crystal Byproduct', 'Resources'),
    '/Game/Items/Resources/BPI_Ectoplasm.BPI_Ectoplasm_C': ('Otherwordly Glitter', 'Resources'),
    '/Game/Items/Resources/BPI_Feather.BPI_Feather_C': ('Feather', 'Resources'),
    '/Game/Items/Resources/BPI_Fiber.BPI_Fiber_C': ('Fiber', 'Fuel'),
    '/Game/Items/Resources/BPI_FiberString.BPI_FiberString_C': ('Fiber String', 'Resources'),
    '/Game/Items/Resources/BPI_FireflyJuice.BPI_FireflyJuice_C': ('Firefly Juice', 'Resources'),
    '/Game/Items/Resources/BPI_Flint.BPI_Flint_C': ('Flint', 'Resources'),
    '/Game/Items/Resources/BPI_Flour.BPI_Flour_C': ('Flour', 'Resources'),
    '/Game/Items/Resources/BPI_GarlicLeaf.BPI_GarlicLeaf_C': ('Garlic Leaf', 'Resources'),
    '/Game/Items/Resources/BPI_GoldBullion.BPI_GoldBullion_C': ('Gold Bullion', 'Resources'),
    '/Game/Items/Resources/BPI_GoldScrap.BPI_GoldScrap_C': ('Gold Scrap', 'Resources'),
    '/Game/Items/Resources/BPI_GrasshopperLeg.BPI_GrasshopperLeg_C': ('Grasshopper Leg', 'Resources'),
    '/Game/Items/Resources/BPI_Gunpowder.BPI_Gunpowder_C': ('Firesand', 'Resources'),
    '/Game/Items/Resources/BPI_InsectFat.BPI_InsectFat_C': ('Insect Fat', 'Resources'),
    '/Game/Items/Resources/BPI_InsectSting.BPI_InsectSting_C': ('Insect Sting', 'Resources'),
    '/Game/Items/Resources/BPI_InsectWings.BPI_InsectWings_C': ('Insect Wings', 'Resources'),
    '/Game/Items/Resources/BPI_IronIngot.BPI_IronIngot_C': ('Iron Ingot', 'Resources'),
    '/Game/Items/Resources/BPI_Ironwood.BPI_Ironwood_C': ('Ironwood', 'Fuel'),
    '/Game/Items/Resources/BPI_KingStagPincer.BPI_KingStagPincer_C': ('King Stag Pincer', 'Resources'),
    '/Game/Items/Resources/BPI_LeafBlades.BPI_LeafBlades_C': ('Leaf Blades', 'Resources'),
    '/Game/Items/Resources/BPI_LichenPulp.BPI_LichenPulp_C': ('Lichen Pulp', 'Resources'),
    '/Game/Items/Resources/BPI_LizardClaw.BPI_LizardClaw_C': ('Lizard Claw', 'Resources'),
    '/Game/Items/Resources/BPI_LubberFemur.BPI_LubberFemur_C': ('Lubber Femur', 'Resources'),
    '/Game/Items/Resources/BPI_MantisHead.BPI_MantisHead_C': ('Mantis Head', 'Resources'),
    '/Game/Items/Resources/BPI_MetalPiece.BPI_MetalPiece_C': ('Iron Shard', 'Resources'),
    '/Game/Items/Resources/BPI_MouseFur.BPI_MouseFur_C': ('Mouse Fur', 'Resources'),
    '/Game/Items/Resources/BPI_MouseFurWhite.BPI_MouseFurWhite_C': ('White Mouse Fur', 'Resources'),
    '/Game/Items/Resources/BPI_MouseHide.BPI_MouseHide_C': ('Mouse Hide', 'Resources'),
    '/Game/Items/Resources/BPI_MushyCompound.BPI_MushyCompound_C': ('Mushy Compound', ''),
    '/Game/Items/Resources/BPI_Nectar.BPI_Nectar_C': ('Nectar', 'Resources'),
    '/Game/Items/Resources/BPI_Petal.BPI_Petal_C': ('Petal', 'Resources'),
    '/Game/Items/Resources/BPI_PoisonGland.BPI_PoisonGland_C': ('Poison Gland', 'Resources'),
    '/Game/Items/Resources/BPI_Pyrite.BPI_Pyrite_C': ('Pyrite', 'Resources'),
    '/Game/Items/Resources/BPI_RefinedChitin.BPI_RefinedChitin_C': ('Heavy Chitin', 'Resources'),
    '/Game/Items/Resources/BPI_RefinedSaltpeter.BPI_RefinedSaltpeter_C': ('Refined Saltpeter', 'Fuel'),
    '/Game/Items/Resources/BPI_RefinedSulphur.BPI_RefinedSulphur_C': ('Refined Sulfur', 'Fuel'),
    '/Game/Items/Resources/BPI_RefinedWood.BPI_RefinedWood_C': ('Refined Wood', 'Fuel'),
    '/Game/Items/Resources/BPI_ReishiLeather.BPI_ReishiLeather_C': ('Reishi Leather', 'Resources'),
    '/Game/Items/Resources/BPI_Resin.BPI_Resin_C': ('Resin', 'Fuel'),
    '/Game/Items/Resources/BPI_RhinoSplitHorn.BPI_RhinoSplitHorn_C': ('Rhino Split Horn', 'Resources'),
    '/Game/Items/Resources/BPI_SaltPeter.BPI_SaltPeter_C': ('Saltpeter', 'Resources'),
    '/Game/Items/Resources/BPI_SapphireWings.BPI_SapphireWings_C': ('Sapphire Wings', 'Resources'),
    '/Game/Items/Resources/BPI_ScorpionChitin.BPI_ScorpionChitin_C': ('Scorpion Chitin', 'Resources'),
    '/Game/Items/Resources/BPI_ScorpionTelson.BPI_ScorpionTelson_C': ('Scorpion Telson', 'Resources'),
    '/Game/Items/Resources/BPI_Screw.BPI_Screw_C': ('Screw', 'Resources'),
    '/Game/Items/Resources/BPI_SeedOil.BPI_SeedOil_C': ('Seed Oil', 'Fuel'),
    '/Game/Items/Resources/BPI_Seeds.BPI_Seeds_C': ('Seeds', 'Resources'),
    '/Game/Items/Resources/BPI_SerratedChitin.BPI_SerratedChitin_C': ('Serrated Chitin', 'Resources'),
    '/Game/Items/Resources/BPI_Seta.BPI_Seta_C': ('Insect Fur', 'Resources'),
    '/Game/Items/Resources/BPI_Silk.BPI_Silk_C': ('Silk', 'Resources'),
    '/Game/Items/Resources/BPI_SilkThread.BPI_SilkThread_C': ('Silk Thread', 'Resources'),
    '/Game/Items/Resources/BPI_SnakeFang.BPI_SnakeFang_C': ('Snake Fang', 'Resources'),
    '/Game/Items/Resources/BPI_SnakeLeather.BPI_SnakeLeather_C': ('Snake Leather', 'Resources'),
    '/Game/Items/Resources/BPI_SnakeSkin.BPI_SnakeSkin_C': ('Snake Skin', 'Resources'),
    '/Game/Items/Resources/BPI_SorrelLeaf.BPI_SorrelLeaf_C': ('Leaves', 'Resources'),
    '/Game/Items/Resources/BPI_SpiderHead.BPI_SpiderHead_C': ('Spider Head', 'Resources'),
    '/Game/Items/Resources/BPI_SpiderMatriarchFang.BPI_SpiderMatriarchFang_C': ('Spider Matriarch Fang', 'Resources'),
    '/Game/Items/Resources/BPI_StinkGland.BPI_StinkGland_C': ('Stink Gland', 'Resources'),
    '/Game/Items/Resources/BPI_Stone.BPI_Stone_C': ('Stone', 'Resources'),
    '/Game/Items/Resources/BPI_StoneBrick.BPI_StoneBrick_C': ('Stone Brick', 'Resources'),
    '/Game/Items/Resources/BPI_Sulphur.BPI_Sulphur_C': ('Sulfur', 'Resources'),
    '/Game/Items/Resources/BPI_TextilePatch.BPI_TextilePatch_C': ('Textile Patch', 'Resources'),
    '/Game/Items/Resources/BPI_TibialSpine.BPI_TibialSpine_C': ('Tibial Spine', 'Resources'),
    '/Game/Items/Resources/BPI_UrticatingHair.BPI_UrticatingHair_C': ('Urticating Hair', 'Resources'),
    '/Game/Items/Resources/BPI_WaspQueenHead.BPI_WaspQueenHead_C': ('Wasp Queen Head', 'Resources'),
    '/Game/Items/Resources/BPI_Wood.BPI_Wood_C': ('Wood', 'Fuel'),
    '/Game/Items/Tools/BuildersHammer/BPI_BuildersHammer.BPI_BuildersHammer_C': ("Builder's Hammer", 'Tools'),
    '/Game/Items/Tools/CreatureWhistle/BPI_CreatureWhistle.BPI_CreatureWhistle_C': ('Pet Whistle', 'Misc'),
    '/Game/Items/Tools/CrystalTorches/Autumn/BPI_CrystalTorch_Autumn.BPI_CrystalTorch_Autumn_C': ('Amber Crystal Torch', 'Tools'),
    '/Game/Items/Tools/CrystalTorches/Spring/BPI_CrystalTorch_Spring.BPI_CrystalTorch_Spring_C': ('Green Crystal Torch', 'Tools'),
    '/Game/Items/Tools/CrystalTorches/Summer/BPI_CrystalTorch_Summer.BPI_CrystalTorch_Summer_C': ('Purple Crystal Torch', 'Tools'),
    '/Game/Items/Tools/CrystalTorches/Winter/BPI_CrystalTorch_Winter.BPI_CrystalTorch_Winter_C': ('Blue Crystal Torch', 'Tools'),
    '/Game/Items/Tools/FireflyTorch/BPI_FireflyTorch.BPI_FireflyTorch_C': ('Firefly Torch', 'Tools'),
    '/Game/Items/Tools/FlintHatchet/BPI_FlintHatchet.BPI_FlintHatchet_C': ('Flint Hatchet', 'Tools'),
    '/Game/Items/Tools/FlintPickaxe/BPI_FlintPickaxe.BPI_FlintPickaxe_C': ('Flint Pickaxe', 'Tools'),
    '/Game/Items/Tools/GrapplingHook/BPI_GrapplingHook.BPI_GrapplingHook_C': ('Grapple Gun', 'Tools'),
    '/Game/Items/Tools/IronPickaxe/BPI_IronPickAxe.BPI_IronPickAxe_C': ('Iron Pickaxe', 'Tools'),
    '/Game/Items/Tools/MandibularPickAxe/BPI_MandibularPickAxe.BPI_MandibularPickAxe_C': ('Mandibular Pickaxe', 'Tools'),
    '/Game/Items/Tools/PaintBrush/BPI_PaintBrush.BPI_PaintBrush_C': ('Paint Brush', 'Tools'),
    '/Game/Items/Tools/PyriteHatchet/BPI_PyriteHatchet.BPI_PyriteHatchet_C': ('Pyrite Hatchet', 'Tools'),
    '/Game/Items/Tools/PyritePickaxe/BPI_PyritePickaxe.BPI_PyritePickaxe_C': ('Pyrite Pickaxe', 'Tools'),
    '/Game/Items/Tools/RevivalTool/BPI_RevivalTool.BPI_RevivalTool_C': ('Revive Incense', 'Misc'),
    '/Game/Items/Tools/RevivalToolGuild/BPI_RevivalToolGuild.BPI_RevivalToolGuild_C': ('Revive Powder', 'Misc'),
    '/Game/Items/Tools/ScrapPickaxe/BPI_SpikePickaxe.BPI_SpikePickaxe_C': ('Spike Pickaxe', 'Tools'),
    '/Game/Items/Tools/Shears/BPI_Shears.BPI_Shears_C': ('Flint Shears', 'Tools'),
    '/Game/Items/Tools/StoneHatchet/BPI_StoneHatchet.BPI_StoneHatchet_C': ('Crude Hatchet', 'Tools'),
    '/Game/Items/Tools/WoodHatchet/BPI_WoodHatchet.BPI_WoodHatchet_C': ('Wood Hatchet', 'Tools'),
    '/Game/Items/Weapons/Axes/ChitinAxe/BPI_ChitinAxe.BPI_ChitinAxe_C': ('Chitin Axe', 'Weapons'),
    '/Game/Items/Weapons/Axes/MetalAxe/BPI_MetalAxe.BPI_MetalAxe_C': ('Iron Axe', 'Weapons'),
    '/Game/Items/Weapons/Club/Bone_Club/BPI_BoneMace.BPI_BoneMace_C': ('Bone Mace', 'Weapons'),
    '/Game/Items/Weapons/Club/LubberMace/BPI_LubberMace.BPI_LubberMace_C': ('Lubber Mace', 'Weapons'),
    '/Game/Items/Weapons/Club/Torch/BPI_Torch.BPI_Torch_C': ('Torch', 'Tools'),
    '/Game/Items/Weapons/Club/WoodClub/BPI_WoodClub.BPI_WoodClub_C': ('Wood Club', 'Weapons'),
    '/Game/Items/Weapons/Hammers/MetalHammer/BPI_MetalHammer.BPI_MetalHammer_C': ('Iron Hammer', 'Weapons'),
    '/Game/Items/Weapons/Hammers/Morningstar/BPI_Morningstar.BPI_Morningstar_C': ('Morningstar', 'Weapons'),
    '/Game/Items/Weapons/Hammers/PoisonedMace/BPI_PoisonedMace.BPI_PoisonedMace_C': ('Poisoned Mace', 'Weapons'),
    '/Game/Items/Weapons/Hammers/PyriteHammer/BPI_PyriteHammer.BPI_PyriteHammer_C': ('Aetherin Hammer', 'Weapons'),
    '/Game/Items/Weapons/Hammers/Stonehammer/BPI_StoneHammer.BPI_StoneHammer_C': ('Stone Hammer', 'Weapons'),
    '/Game/Items/Weapons/Hammers/YuletideMetalHammer/BPI_YuletideMetalHammer.BPI_YuletideMetalHammer_C': ('Yuletide Hammer', 'Weapons'),
    '/Game/Items/Weapons/Sabres/GrasshopperScythe/BPI_GrasshopperScythe.BPI_GrasshopperScythe_C': ('Grasshopper Scythe', 'Weapons'),
    '/Game/Items/Weapons/Sabres/LisandraWeapon1/BPI_LisandraWeapon1.BPI_LisandraWeapon1_C': ('Spider Faction Scythe', 'Weapons'),
    '/Game/Items/Weapons/Sabres/MetalScythe/BPI_MetalScythe.BPI_MetalScythe_C': ('Iron Scythe', 'Weapons'),
    '/Game/Items/Weapons/Spears/ChitinSpear/BPI_ChitinSpear.BPI_ChitinSpear_C': ('Chitin Spear', 'Weapons'),
    '/Game/Items/Weapons/Spears/FlintSpear/BPI_FlintSpear.BPI_FlintSpear_C': ('Flint Spear', 'Weapons'),
    '/Game/Items/Weapons/Spears/RodentSpear/BPI_RodentSpear.BPI_RodentSpear_C': ('Rodent Spear', 'Weapons'),
    '/Game/Items/Weapons/Spears/StingerLance/BPI_StingerLance.BPI_StingerLance_C': ('Stinger Lance', 'Weapons'),
    '/Game/Items/Weapons/Spears/StoneSpear/BPI_StoneSpear.BPI_StoneSpear_C': ('Stone Spear', 'Weapons'),
    '/Game/Items/Weapons/Swords/FangSabre/BPI_FangSabre.BPI_FangSabre_C': ('Viper Sabre', 'Weapons'),
    '/Game/Items/Weapons/Swords/FlintSword/BPI_FlintSword.BPI_FlintSword_C': ('Flint Sword', 'Weapons'),
    '/Game/Items/Weapons/Swords/MantisSabre/BPI_MantisSabre.BPI_MantisSabre_C': ('Serrated Sabre', 'Weapons'),
    '/Game/Items/Weapons/Swords/MetalSword/BPI_MetalSword.BPI_MetalSword_C': ('Iron Sword', 'Weapons'),
    '/Game/Items/Weapons/Swords/SharpenedWood/BPI_SharpenedWood.BPI_SharpenedWood_C': ('Wood Sword', 'Weapons'),
    '/Game/Items/Weapons/Swords/YuletideMetalSword/BPI_YuletideMetalSword.BPI_YuletideMetalSword_C': ('Yuletide Iron Sword', 'Weapons'),
    '/Game/Items/Weapons/Swords/YuletideWoodSword/BPI_YuletideSharpenedWood.BPI_YuletideSharpenedWood_C': ('Yuletide Wood Sword', 'Weapons'),
    '/Game/Items/Weapons/TwoHandedAxes/AntGreataxe/BPI_MyrmekWeapon1.BPI_MyrmekWeapon1_C': ('Mandibular Greataxe', 'Weapons'),
    '/Game/Items/Weapons/TwoHandedAxes/PyriteGreataxe/BPI_PyriteGreataxe.BPI_PyriteGreataxe_C': ('Aetherin Greataxe', 'Weapons'),
    '/Game/Items/Weapons/TwoHandedHammers/TelsonHammer/BPI_TelsonHammer.BPI_TelsonHammer_C': ('Telson Hammer', 'Weapons'),
    '/Game/Items/Weapons/TwoHandedSwords/ChampionGreatsword/BPI_ChampionGreatsword.BPI_ChampionGreatsword_C': ("Queen's Grace", 'Weapons'),
    '/Game/Items/Weapons/TwoHandedSwords/PyriteGreatsword/BPI_PyriteGreatsword.BPI_PyriteGreatsword_C': ('Pyrite Greatsword', 'Weapons'),
}


# Extra name overrides (none are needed now; ITEM_INFO above holds the game's names).
# Your own renames (made in the Inventory list) are loaded into USER_ITEM_NAMES by the GUI.
BUILTIN_ITEM_NAMES = {}
USER_ITEM_NAMES = {}


def custom_item_name(cls):
    """The replacement name for an item class, or None to use the file name."""
    return USER_ITEM_NAMES.get(cls) or BUILTIN_ITEM_NAMES.get(cls)


def set_user_item_names(names):
    """Replace the user's own item names (class path -> name). Bad entries are skipped."""
    USER_ITEM_NAMES.clear()
    for k, v in (names or {}).items():
        if isinstance(k, str) and k.startswith("/Game/") and isinstance(v, str) \
                and v.strip() and len(v.strip()) <= 60:
            USER_ITEM_NAMES[k] = v.strip()


def items(text):
    j = json.loads(text)
    S = j["Serialize"]
    pre = j["Preserialize"]
    rows = []
    groups = [("inventory", pre["PlayerInventory"]["InventoryItems"]),
              ("equipped", pre["PlayerEquipment"]["EquippedItems"])]
    for where, lst in groups:
        for it in lst:
            i = str(it["Id"])
            d = S.get(i, {})
            raw = re.sub(r"^BPI_|_C$", "", it["Class"].rsplit(".", 1)[-1])
            name = item_label(it["Class"])
            rows.append({"id": i, "name": name, "raw": raw, "class": it["Class"],
                         "where": where,
                         "qty": d.get("Quantity"), "dur": d.get("Durability")})
    return rows


MAX_STACK = 50          # most items one inventory slot can hold


def cap_quantity(value):
    """Return (quantity, was_capped). Anything above MAX_STACK becomes MAX_STACK."""
    try:
        f = float(value)
    except (TypeError, ValueError):
        raise SystemExit("Quantity must be a number.")
    if f < 1:
        raise SystemExit("Quantity must be at least 1 (use Delete Item to remove an "
                         "item).")
    if f > MAX_STACK:
        return MAX_STACK, True
    return int(round(f)), False


def set_item_field(text, item_id, field, value, as_int):
    if field == "Quantity":
        value, _capped = cap_quantity(value)
    pat = rf'("{item_id}":\{{[^{{}}]*?"{field}":)({NUM})'
    m = re.search(pat, text)
    if not m:
        raise SystemExit(f"Item {item_id} has no {field}.")
    return text[:m.start(2)] + fmt(value, as_int) + text[m.end(2):], m.group(2)


def pick(rows, who, field):
    if who.lower() == "all":
        return [r for r in rows if r[field] is not None]
    if who.isdigit():
        hit = [r for r in rows if r["id"] == who]
    else:
        hit = [r for r in rows if who.lower() in (r["name"].lower(), r["raw"].lower())]
        if not hit:
            hit = [r for r in rows if who.lower() in r["name"].lower()]
    hit = [r for r in hit if r[field] is not None]
    if not hit:
        raise SystemExit(f"No item matching '{who}' with a {field}. Try 'show'.")
    return hit


# ----------------------------------------------------------------- location
# The save stores one player position, "LVPL" (inside the death-state data).
# The game checks it when loading, and if it doesn't accept it, it relocates the
# player to their claimed great-tree encampment ("You have been moved!").
# We use that: write a position the game rejects (100 m above where you were
# last recorded, i.e. in mid-air) so it sends you to the encampment.
LVPL_RE = re.compile(rf'"LVPL":"X=({NUM}) Y=({NUM}) Z=({NUM})"')
ENCAMPMENT_LIFT_CM = 10000.0


def get_lvpl(text):
    m = LVPL_RE.search(text)
    return tuple(float(g) for g in m.groups()) if m else None


def set_lvpl(text, x, y, z):
    ms = list(LVPL_RE.finditer(text))
    if len(ms) != 1:
        raise SystemExit("Couldn't find this save's location field (LVPL).")
    m = ms[0]
    new = f'"LVPL":"X={x:.3f} Y={y:.3f} Z={z:.3f}"'
    return text[:m.start()] + new + text[m.end():]


def send_to_encampment(text):
    loc = get_lvpl(text)
    if not loc:
        raise SystemExit("Couldn't find this save's location field (LVPL).")
    x, y, z = loc
    return set_lvpl(text, x, y, z + ENCAMPMENT_LIFT_CM)


# ------------------------------------------------- attribute points (all kinds)
# Neither the character nor a creature stores "available attribute points". The
# game works them out on load as (points earned from level) minus (points spent
# on attributes), so the only ways to get more are to raise the level or to lower
# attributes. Points earned per level above level 1:
#   * creatures: 2  (confirmed against the game on a gecko)
#   * the character: 3 (reported by players, and it matches your saves: level 20
#     with attributes adding up to 57 = 3 x 19). Player level is capped at 100.
# A single attribute can't be higher than the level.
CREATURE_POINTS_PER_LEVEL = 2
PLAYER_POINTS_PER_LEVEL = 3
PLAYER_MAX_LEVEL = 100
PLAYER_ATTRS = ["strength", "dexterity", "constitution", "endurance", "intelligence"]
POINTS_ONLY_RAISE = ("Available points can only be raised here. To spend points, raise "
                     "an attribute instead.")
PLAYER_ATTR_TOO_HIGH = "Attribute can't be higher than the character's current level!"


def player_info(text):
    j = json.loads(text)
    rec = j["Serialize"][str(j["Preserialize"]["PlayerProgression"]["Id"])]
    have = rec.get("Attributes", {})
    attrs = {n: have.get("CA_Player_" + n.capitalize(), 0) for n in PLAYER_ATTRS}
    level = rec.get("Level")
    used = sum(v for v in have.values() if isinstance(v, (int, float)))
    budget = None if level is None else PLAYER_POINTS_PER_LEVEL * (level - 1)
    return {"level": level, "xp": rec.get("XP"), "attrs": attrs, "used": used,
            "budget": budget, "free": None if budget is None else budget - used}


def plan_player_changes(text, changes, available=None):
    """Check character edits against the attribute-point rules.

    changes: {stat: typed value} for any of the Character tab's stats.
    available: wanted number of unspent points (raises the level if needed).
    Returns (final, notes, raised): final = what to write, notes = messages for the
    user, raised = (old_level, new_level) if the level had to go up for points.
    """
    info = player_info(text)
    if info["level"] is None:
        raise SystemExit("Couldn't find the character's level in this save.")
    per = PLAYER_POINTS_PER_LEVEL
    final = dict(changes)
    notes, raised = [], None
    new_level = info["level"]
    if "level" in changes:
        new_level = _whole(changes["level"], "Level")
        if new_level < 1:
            raise SystemExit("Level must be at least 1.")
        if new_level > PLAYER_MAX_LEVEL:
            raise SystemExit(f"The character's level can't be above {PLAYER_MAX_LEVEL}.")
    attrs = dict(info["attrs"])
    for n in PLAYER_ATTRS:
        if n in changes:
            attrs[n] = _whole(changes[n], n.capitalize())
    level_changed = new_level != info["level"]
    if available is not None:
        target = _whole(available, "Available points")
        free_now = per * (new_level - 1) - sum(attrs.values())
        if target < free_now:
            raise SystemExit(POINTS_ONLY_RAISE)
        if target > free_now:
            more = -(-(target - free_now) // per)
            old, new_level = new_level, new_level + more
            if new_level > PLAYER_MAX_LEVEL:
                top = per * (PLAYER_MAX_LEVEL - 1) - sum(attrs.values())
                raise SystemExit(
                    f"That would need level {new_level}, but the highest level is "
                    f"{PLAYER_MAX_LEVEL} (at most {top} available points with your "
                    "current attributes).")
            raised, level_changed = (old, new_level), True
            notes.append(f"Level raised from {old} to {new_level} to give {target} "
                         f"available points ({per} per level), so you now have "
                         f"{free_now + more * per}.")
    for n in PLAYER_ATTRS:
        # only block what makes it worse: raising an attribute above the level, or
        # lowering the level below an attribute. Lowering an attribute is always fine.
        worse = attrs[n] > info["attrs"][n] or new_level < info["level"]
        if attrs[n] > new_level and worse:
            raise SystemExit(PLAYER_ATTR_TOO_HIGH)
    budget, total = per * (new_level - 1), sum(attrs.values())
    was_over = max(0, info["used"] - info["budget"])
    if max(0, total - budget) > was_over:
        raise SystemExit(
            f"Not enough attribute points! At level {new_level} the character has "
            f"{budget} points to spend in total, but the attributes add up to {total}. "
            "Lower an attribute or raise the level.")
    if level_changed:
        final["level"] = new_level
    for n in PLAYER_ATTRS:
        if attrs[n] != info["attrs"][n]:
            final[n] = attrs[n]
    return final, notes, raised


# --------------------------------------------------------------- companions
# Tamed creatures are saved in the character file in two places:
#  * the active party: "StoredTamedCreatures" (a list plus, for each creature,
#    a vitals record and a "progression" record), and
#  * stables: "SerializedAnimalEntries", where each entry carries its own copy of
#    those two records (and "Name", the creature's nickname, lives in the
#    progression record).
# The progression record holds level, XP, attributes, traits and "OR", which
# appears to be the bond meter (0-100).
#
# Origin: a creature hatched from an incubated egg has "Bred": true in its
# progression record; a creature tamed in the wild does not.
#
# "AIS" in the creature record is how it behaves, as set in game: missing = Standard,
# 1 = Defensive, 2 = Aggressive, 3 = Passive. It says nothing about being down or
# stabled, so we never change it. A creature is "down" when its Health is 0.
# The Wait / Follow command wasn't found in the save.
#
# Level rules (checked against saves and in game). The game leaves a field out
# when it holds its default value:
#   NLevel  base level                     default 0
#   Level   levels on top of the base      default 1
#   LQ      quality 0 Common, 1 Fine,      default 0
#           2 Pure, 3 Legendary
#  * current level = NLevel + Level
#  * max level     = NLevel + 100 + 10 * (LQ + 1)
#  * each of the four attributes tops out at 110, so 440 points is all that can
#    be used (reached at level 221). Higher levels exist but bring no benefit.
#  * attribute points = 2 per current level above 1. The game works out
#    "available points" on load as that budget minus the points spent on
#    attributes, so we refuse edits that would overspend.
#  * base level stops at 99 in normal play; higher values work in game.
ANIMAL_ATTRS = [("Health", "CA_Animal_Health"), ("Stamina", "CA_Animal_Stamina"),
                ("Damage", "CA_Animal_Damage"), ("Speed", "CA_Animal_Speed")]
REVIVE_HEALTH = 99999       # the game should cap this at the creature's max
MAX_RESILIENCE = 100
MAX_BOND = 100
MAX_PARTY = 4               # active followers (community-reported; see notes)
START_BOND = 50             # bond given to a newly added companion
QUALITY_NAMES = ("Common", "Fine", "Pure", "Legendary")     # stored as LQ 0-3
MAX_NATURAL_BASE = 99       # highest base level found in normal play
MAX_ATTRIBUTE = 110         # the game caps each attribute here
FULL_LEVEL = 221            # 440 points = all four attributes at 110
BASE_LEVEL_HINT = ("The game normally stops at base level 99. There is no benefit above "
                   "81 (Legendary), 91 (Pure), 101 (Fine) or 111 (Common).")
LEVEL_HINT = ("Levels above 221 bring no benefit: all four attributes can already be "
              "maxed at 110.")
BEHAVIOURS = ("Standard", "Defensive", "Aggressive", "Passive")   # AIS 0-3
ATTR_TOO_HIGH = "Attribute can't be higher than the creature's current level!"

# Creature types whose exact class path has been seen in real saves. Anything else
# is learned from the saves you open (see species_in_save).
KNOWN_SPECIES = {
    "/Game/Pawns/Animals/Gecko/BP_Gecko.BP_Gecko_C":
        {"level_key": "NLevel", "subobject": False},
    "/Game/Pawns/Animals/Ants/AntWarrior_Black/BP_AntWarrior_Black.BP_AntWarrior_Black_C":
        {"level_key": "Level", "subobject": False},
    "/Game/Pawns/Animals/Ladybug/BP_Ladybug.BP_Ladybug_C":
        {"level_key": "NLevel", "subobject": True},
    # Names below were reported by the running game (SmallandNameDumper). How each is
    # stored in a save is ASSUMED until a save containing one is opened, which
    # replaces the assumption automatically.
    "/Game/Pawns/Animals/Lubber/BP_Lubber.BP_Lubber_C":
        {"level_key": "Level", "subobject": False},     # a real bred Lubber stores "Level"
    "/Game/Pawns/Animals/Grasshopper/BP_Grasshopper.BP_Grasshopper_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/GrasshopperNocturnal/BP_GrasshopperNocturnal.BP_GrasshopperNocturnal_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/LadybugNocturnal/BP_LadybugNocturnal.BP_LadybugNocturnal_C":
        {"level_key": "NLevel", "subobject": True, "assumed": True},
    "/Game/Pawns/Animals/Moth/BP_Moth.BP_Moth_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Sawyer/BP_Sawyer.BP_Sawyer_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    # Firefly: reported working in the game by a player (added with the NLevel layout)
    "/Game/Pawns/Animals/Firefly/BP_Firefly.BP_Firefly_C":
        {"level_key": "NLevel", "subobject": False},
    # Goshawk: reported working in the game by a player (added with the NLevel layout)
    "/Game/Pawns/Animals/Eagle/BP_Hawk.BP_Hawk_C":
        {"level_key": "NLevel", "subobject": False},
    # Snake and Mouse: reported working in the game by a player (added with the NLevel layout)
    "/Game/Pawns/Animals/Snake/BP_Snake.BP_Snake_C":
        {"level_key": "NLevel", "subobject": False},
    "/Game/Pawns/Animals/Mouse/BP_Mouse.BP_Mouse_C":
        {"level_key": "NLevel", "subobject": False},
    "/Game/Pawns/Animals/Ants/AntWarrior_Red/BP_AntWarrior_Red.BP_AntWarrior_Red_C":
        {"level_key": "Level", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Ants/AntWarrior_Ghost/BP_Ant_Ghost.BP_Ant_Ghost_C":
        {"level_key": "Level", "subobject": False, "assumed": True},
}


# Every creature class the running game has reported (SmallandNameDumper), including
# ones you can't normally tame. The names are real; HOW each is stored in a save is
# assumed until a save containing one is opened, which replaces the assumption.
GAME_CREATURES = {
    "/Game/Pawns/Animals/AlbinoScorpion/Companion_Wyrdweaver/BP_Albino_Scorpion_Comp_Wyrdweaver.BP_Albino_Scorpion_Comp_Wyrdweaver_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Bee/BP_Bee.BP_Bee_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Bee_Drone/BP_BeeDrone.BP_BeeDrone_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/BlueTit_Domesticated/BP_BlueTit_Domesticated.BP_BlueTit_Domesticated_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    # Boss bird: named by the game's Rufous Mother Boss hive; its blueprint file is not in the game's paks.
    "/Game/Pawns/Animals/RufousBelliedTit/BP_RufousBelliedTit.BP_RufousBelliedTit_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/RufousBelliedTitChick/BP_RufousBelliedTitChick.BP_RufousBelliedTitChick_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Butterfly/BP_Butterfly.BP_Butterfly_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Dragonfly/BP_Damselfly.BP_Damselfly_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Dragonfly1/BP_Dragonfly1.BP_Dragonfly1_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/GreenBeetle/BP_GreenBeetle.BP_GreenBeetle_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/SmallCockroach/BP_Waterbug.BP_Waterbug_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/SpiderMom/BP_SpiderMom.BP_SpiderMom_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Spiderling/BP_Spiderling.BP_Spiderling_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Animals/Wasp/BP_Wasp.BP_Wasp_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
    "/Game/Pawns/Humanoids/WyrdWeaver/BP_WyrdWeaver.BP_WyrdWeaver_C":
        {"level_key": "NLevel", "subobject": False, "assumed": True},
}


# Creature classes found on a real player's machine (names imported from the mod's dump or
# read from saves they opened; those saves may have been edited with this tool, so how each
# is stored is still ASSUMED). Real class paths.
# (class path, level key as read there)
_USER_SPECIES = (
    ("SpiderNocturnal/BP_WolfSpider", "NLevel"), ("Stinkbug/BP_StinkBug", "NLevel"),
    ("SpiderAlbino/BP_SpiderAlbino", "NLevel"), ("SpiderA/BP_SpiderA", "NLevel"),
    ("SpiderB/BP_SpiderB", "NLevel"), ("Hornet/BP_Hornet", "NLevel"),
    ("Frog/BP_Toad", "NLevel"), ("Cockroach/BP_Cockroach", "NLevel"),
    ("StagBeetle/BP_StagBeetle", "NLevel"), ("Mosquito/BP_Mosquito", "NLevel"),
    ("RhinoBeetle/BP_RhinoBeetle", "NLevel"),
    ("MantisElite/BP_MantisElite", "NLevel"), ("SpiderColony/BP_SpiderColony", "NLevel"),
    ("SmallLizard/BP_SmallLizard", "NLevel"), ("Mantis/BP_Mantis", "NLevel"),
    ("Scorpion/BP_Scorpion", "NLevel"), ("HornedBeetle/BP_HornedBeetle", "NLevel"),
    ("WaspQueen/BP_WaspQueen", "NLevel"), ("JumpingSpider/BP_JumpingSpider", "NLevel"),
    ("JumpingSpider/Crystallized/Winter/BP_JumpingSpiderCrystalized_Winter", "NLevel"),
    ("Ants/AntWorker_Black/BP_AntWorker_Black", "Level"),
    ("Fly/BP_Fly", "Level"), ("BlackHornet/BP_BlackHornet", "Level"),
    ("DragonflyNocturnal/Crystallized/Winter/BP_DragonflyNocturnalCrystallized_Winter",
     "NLevel"),
    # Read from the game's own files with FModel (Pawns/Animals/<folder>/BP_<name>).
    # Level key assumed NLevel (most creatures); ants/flies use "Level" above.
    ("ArmoredHornet/BP_ArmoredHornet", "NLevel"), ("Cicada/BP_Cicada", "NLevel"),
    ("KingStagBeetle/BP_KingStagBeetle", "NLevel"), ("Moth/BP_Moth", "NLevel"),
    ("Moth/BP_MothCrystalized", "NLevel"), ("Sawyer/BP_Sawyer", "NLevel"),
    ("Snail/BP_Snail", "NLevel"), ("FireSalamander/BP_FireSalamander", "NLevel"),
    ("AlbinoSalamander/BP_AlbinoSalamander", "NLevel"),
    ("AlbinoScorpion/BP_Albino_Scorpion", "NLevel"),
    ("FrogAncient/BP_FrogAncient", "NLevel"), ("Frog/BP_Toad_Green", "NLevel"),
    ("Frog/BP_SmallToad1", "NLevel"),
    ("GrasshopperNocturnal/BP_GrasshopperNocturnal", "NLevel"),
    ("LadybugNocturnal/BP_LadybugNocturnal", "NLevel"),
    ("DragonflyNocturnal/BP_DragonflyNocturnal", "NLevel"),
    ("Mouse/BP_Mouse_Golden", "NLevel"), ("Mouse/BP_Mouse_Gray", "NLevel"),
    ("Mouse/BP_Mouse_White", "NLevel"), ("MouseAlbino/BP_MouseAlbino", "NLevel"),
    ("MouseHoarder/BP_MouseHoarder", "NLevel"),
    ("SpiderBoss/BP_SpiderBoss", "NLevel"), ("Albino_WhipSpider/BP_WhipSpiderBoss", "NLevel"),
    ("WhipSpider/BP_WhipSpider", "NLevel"),
    ("SpiderTarantula/BP_SpiderTarantula", "NLevel"),
    ("SpiderTarantulaYoung/BP_SpiderTarantula_Young", "NLevel"),
    ("SpiderTarantulaYoung/BP_SpiderYellowTarantula_Young", "NLevel"),
    ("WaspTarantula/BP_WaspTarantula", "NLevel"),
    ("Lizard/BP_Lizard", "NLevel"),
    # more from the game files (FModel): seasonal Wyrd-afflicted variants, camp companions, etc.
    ("Ants/AntWarrior_Thief/BP_AWT", "Level"),
    ("Ants/AntWorker_Red/BP_AntWorker_Red", "Level"),
    ("Mosquito/Crystallized/BP_Crystallized_Mosquito_Winter", "NLevel"),
    ("Butterfly/Crystallized/Spring/BP_ButterflyCrystallized_Spring", "NLevel"),
    ("Cockroach/Crystallized/Autumn/BP_CockroachCrystallized_Autumn", "NLevel"),
    ("Cockroach/Crystallized/Spring/BP_CockroachCrystallized_Spring", "NLevel"),
    ("FireSalamander/Crystallized/Autumn/BP_FireSalamanderCrystallized_Autumn", "NLevel"),
    ("FireSalamander/Crystallized/Winter/BP_FireSalamanderCrystallized_Winter", "NLevel"),
    ("GreenBeetle/Crystallized/Autumn/BP_GreenBeetleCrystallized_Autumn", "NLevel"),
    ("GreenBeetle/Crystallized/Spring/BP_GreenBeetleCrystallized_Spring", "NLevel"),
    ("JumpingSpider/Crystallized/Summer/BP_JumpingSpiderCrystallized_Summer", "NLevel"),
    ("Lubber/Crystallized/Autumn/BP_LubberCrystallized_Autumn", "NLevel"),
    ("Lubber/Crystallized/Spring/BP_LubberCrystallized_Spring", "NLevel"),
    ("Lubber/Crystallized/Summer/BP_LubberCrystallized_Summer", "NLevel"),
    ("Scorpion/Crystallized/Autumn/BP_ScorpionCrystallized_Autumn", "NLevel"),
    ("ForgottenCompanions/ForgottenCompanion_DesertCamp/BP_ForgottenCompanion_DesertCamp", "NLevel"),
    ("ForgottenCompanions/ForgottenCompanion_MainCamp/BP_ForgottenCompanion_MainCamp", "NLevel"),
    ("ForgottenCompanions/ForgottenCompanion_OakCamp/BP_ForgottenCompanion_OakCamp", "NLevel"),
    ("ForgottenCompanions/ForgottenCompanion_SwampCamp/BP_ForgottenCompanion_SwampCamp", "NLevel"),
)
for _p, _k in _USER_SPECIES:
    _n = _p.rsplit("/", 1)[-1]
    GAME_CREATURES[f"/Game/Pawns/Animals/{_p}.{_n}_C"] = {
        "level_key": _k, "subobject": False, "assumed": True}


def _skip_string(s, i):
    i += 1
    while s[i] != '"':
        i += 2 if s[i] == "\\" else 1
    return i + 1


def _skip_value(s, i):
    c = s[i]
    if c == '"':
        return _skip_string(s, i)
    if c in "{[":
        depth = 0
        while True:
            ch = s[i]
            if ch == '"':
                i = _skip_string(s, i)
                continue
            if ch in "{[":
                depth += 1
            elif ch in "}]":
                depth -= 1
                if depth == 0:
                    return i + 1
            i += 1
    j = i
    while s[j] not in ",}]":
        j += 1
    return j


def _members(s):
    """Top-level members of a JSON object text: (key, key_start, val_start, val_end)."""
    out, i = [], 1
    while s[i] != "}":
        ks = i
        i = _skip_string(s, i)
        key = json.loads(s[ks:i])
        i += 1                                  # the colon
        vs = i
        i = _skip_value(s, i)
        out.append((key, ks, vs, i))
        if s[i] == ",":
            i += 1
    return out


def _abs_members(text, a, b):
    """Members of the JSON object text[a:b] as {key: (abs_start, abs_end)}."""
    return {k: (a + vs, a + ve) for k, _ks, vs, ve in _members(text[a:b])}


def _array_elems(s):
    """(start, end) of each element of a JSON array text."""
    out, i = [], 1
    while s[i] != "]":
        a = i
        i = _skip_value(s, i)
        out.append((a, i))
        if s[i] == ",":
            i += 1
    return out


def _obj_get(s, key):
    for k, ks, vs, ve in _members(s):
        if k == key:
            return s[vs:ve]
    return None


def _obj_set(s, key, valtext):
    ms = _members(s)
    for k, ks, vs, ve in ms:
        if k == key:
            return s[:vs] + valtext + s[ve:]
    return s[:-1] + ("," if ms else "") + json.dumps(key) + ":" + valtext + "}"


def _obj_del(s, key):
    ms = _members(s)
    for n, (k, ks, vs, ve) in enumerate(ms):
        if k != key:
            continue
        if n > 0:
            return s[:ms[n - 1][3]] + s[ve:]
        if len(ms) > 1:
            return s[:ks] + s[ms[1][1]:]
        return s[:ks] + s[ve:]
    return s


def _numtxt(v):
    f = float(v)
    return str(int(f)) if f == int(f) else repr(f)


def _split_words(name):
    return re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=[A-Z])(?=[A-Z][a-z])", " ", name)


# Names the game shows that differ from the internal class name.
CREATURE_NAMES = {
    # In-game display names, read from each creature's data file (TypeName) with FModel.
    "/Game/Pawns/Animals/AlbinoSalamander/BP_AlbinoSalamander.BP_AlbinoSalamander_C": "Wyrd-crazed Albino Salamander",
    "/Game/Pawns/Animals/AlbinoScorpion/BP_Albino_Scorpion.BP_Albino_Scorpion_C": "Wyrd-crazed Albino Scorpion (Wild)",
    "/Game/Pawns/Animals/AlbinoScorpion/Companion_Wyrdweaver/BP_Albino_Scorpion_Comp_Wyrdweaver.BP_Albino_Scorpion_Comp_Wyrdweaver_C": "Wyrd-crazed Albino Scorpion",
    "/Game/Pawns/Animals/Albino_WhipSpider/BP_WhipSpiderBoss.BP_WhipSpiderBoss_C": "Wyrd-crazed Whip Spider",
    "/Game/Pawns/Animals/Ants/AntWarrior_Black/BP_AntWarrior_Black.BP_AntWarrior_Black_C": "Carpenter Ant Warrior",
    "/Game/Pawns/Animals/Ants/AntWarrior_Ghost/BP_Ant_Ghost.BP_Ant_Ghost_C": "Dawn Ant",
    "/Game/Pawns/Animals/Ants/AntWarrior_Red/BP_AntWarrior_Red.BP_AntWarrior_Red_C": "Bull Ant",
    "/Game/Pawns/Animals/Ants/AntWarrior_Thief/BP_AWT.BP_AWT_C": "Thief Ant Warrior",
    "/Game/Pawns/Animals/Ants/AntWorker_Black/BP_AntWorker_Black.BP_AntWorker_Black_C": "Carpenter Ant Worker",
    "/Game/Pawns/Animals/Ants/AntWorker_Red/BP_AntWorker_Red.BP_AntWorker_Red_C": "Fire Ant Worker",
    "/Game/Pawns/Animals/ArmoredHornet/BP_ArmoredHornet.BP_ArmoredHornet_C": "Armored Hornet",
    "/Game/Pawns/Animals/Bee/BP_Bee.BP_Bee_C": "Bee",
    "/Game/Pawns/Animals/Bee_Drone/BP_BeeDrone.BP_BeeDrone_C": "Bee Drone",
    "/Game/Pawns/Animals/BlackHornet/BP_BlackHornet.BP_BlackHornet_C": "Black Hornet",
    "/Game/Pawns/Animals/BlueTit_Domesticated/BP_BlueTit_Domesticated.BP_BlueTit_Domesticated_C": "Blue Tit",
    "/Game/Pawns/Animals/RufousBelliedTit/BP_RufousBelliedTit.BP_RufousBelliedTit_C": "Rufous Bellied Tit",
    "/Game/Pawns/Animals/RufousBelliedTitChick/BP_RufousBelliedTitChick.BP_RufousBelliedTitChick_C": "Rufous Bellied Tit Chick",
    "/Game/Pawns/Animals/Butterfly/BP_Butterfly.BP_Butterfly_C": "Butterfly",
    "/Game/Pawns/Animals/Cicada/BP_Cicada.BP_Cicada_C": "Cicada",
    "/Game/Pawns/Animals/Cockroach/BP_Cockroach.BP_Cockroach_C": "Cockroach",
    "/Game/Pawns/Animals/Dragonfly/BP_Damselfly.BP_Damselfly_C": "Damselfly",
    "/Game/Pawns/Animals/Dragonfly1/BP_Dragonfly1.BP_Dragonfly1_C": "Dragonfly",
    "/Game/Pawns/Animals/DragonflyNocturnal/BP_DragonflyNocturnal.BP_DragonflyNocturnal_C": "Nocturnal Dragonfly",
    "/Game/Pawns/Animals/Eagle/BP_Hawk.BP_Hawk_C": "Goshawk",
    "/Game/Pawns/Animals/Firefly/BP_Firefly.BP_Firefly_C": "Firefly",
    "/Game/Pawns/Animals/Fly/BP_Fly.BP_Fly_C": "Grey Fly",
    "/Game/Pawns/Animals/Frog/BP_Toad.BP_Toad_C": "Frog",
    "/Game/Pawns/Animals/Frog/BP_Toad_Green.BP_Toad_Green_C": "Frog (Green)",
    "/Game/Pawns/Animals/Frog/BP_SmallToad1.BP_SmallToad1_C": "Small Frog",
    "/Game/Pawns/Animals/FrogAncient/BP_FrogAncient.BP_FrogAncient_C": "Ancient Frog",
    "/Game/Pawns/Animals/Gecko/BP_Gecko.BP_Gecko_C": "Gecko",
    "/Game/Pawns/Animals/Grasshopper/BP_Grasshopper.BP_Grasshopper_C": "Grasshopper",
    "/Game/Pawns/Animals/GrasshopperNocturnal/BP_GrasshopperNocturnal.BP_GrasshopperNocturnal_C": "Nocturnal Grasshopper",
    "/Game/Pawns/Animals/GreenBeetle/BP_GreenBeetle.BP_GreenBeetle_C": "Green Beetle",
    "/Game/Pawns/Animals/HornedBeetle/BP_HornedBeetle.BP_HornedBeetle_C": "Horned Beetle",
    "/Game/Pawns/Animals/Hornet/BP_Hornet.BP_Hornet_C": "Hornet",
    "/Game/Pawns/Animals/JumpingSpider/BP_JumpingSpider.BP_JumpingSpider_C": "Jumping Spider",
    "/Game/Pawns/Animals/KingStagBeetle/BP_KingStagBeetle.BP_KingStagBeetle_C": "King Stag Beetle",
    "/Game/Pawns/Animals/Ladybug/BP_Ladybug.BP_Ladybug_C": "Ladybug",
    "/Game/Pawns/Animals/LadybugNocturnal/BP_LadybugNocturnal.BP_LadybugNocturnal_C": "Nocturnal Ladybug",
    "/Game/Pawns/Animals/Lizard/BP_Lizard.BP_Lizard_C": "Lizard (Deprecated)",
    "/Game/Pawns/Animals/Lubber/BP_Lubber.BP_Lubber_C": "Lubber",
    "/Game/Pawns/Animals/Mantis/BP_Mantis.BP_Mantis_C": "Mantis",
    "/Game/Pawns/Animals/MantisElite/BP_MantisElite.BP_MantisElite_C": "Red Mantis",
    "/Game/Pawns/Animals/Mosquito/BP_Mosquito.BP_Mosquito_C": "Mosquito",
    "/Game/Pawns/Animals/Moth/BP_Moth.BP_Moth_C": "Moth",
    "/Game/Pawns/Animals/Mouse/BP_Mouse.BP_Mouse_C": "Mouse",
    "/Game/Pawns/Animals/Mouse/BP_Mouse_White.BP_Mouse_White_C": "Albino Mouse",
    "/Game/Pawns/Animals/MouseAlbino/BP_MouseAlbino.BP_MouseAlbino_C": "Wyrd-crazed Albino Mouse",
    "/Game/Pawns/Animals/MouseHoarder/BP_MouseHoarder.BP_MouseHoarder_C": "Hoarder Mouse",
    "/Game/Pawns/Animals/RhinoBeetle/BP_RhinoBeetle.BP_RhinoBeetle_C": "Rhino Beetle",
    "/Game/Pawns/Animals/Sawyer/BP_Sawyer.BP_Sawyer_C": "Sawyer Beetle",
    "/Game/Pawns/Animals/Scorpion/BP_Scorpion.BP_Scorpion_C": "Scorpion",
    "/Game/Pawns/Animals/SmallCockroach/BP_Waterbug.BP_Waterbug_C": "Waterbug",
    "/Game/Pawns/Animals/SmallLizard/BP_SmallLizard.BP_SmallLizard_C": "Lizard",
    "/Game/Pawns/Animals/Snail/BP_Snail.BP_Snail_C": "Snail",
    "/Game/Pawns/Animals/Snake/BP_Snake.BP_Snake_C": "Viper",
    "/Game/Pawns/Animals/SpiderA/BP_SpiderA.BP_SpiderA_C": "Wolf Spider",
    "/Game/Pawns/Animals/SpiderAlbino/BP_SpiderAlbino.BP_SpiderAlbino_C": "Giant Albino Spider",
    "/Game/Pawns/Animals/SpiderB/BP_SpiderB.BP_SpiderB_C": "Black Widow",
    "/Game/Pawns/Animals/SpiderBoss/BP_SpiderBoss.BP_SpiderBoss_C": "Spooky Spider",
    "/Game/Pawns/Animals/SpiderColony/BP_SpiderColony.BP_SpiderColony_C": "Colony Spider",
    "/Game/Pawns/Animals/SpiderMom/BP_SpiderMom.BP_SpiderMom_C": "Spider Matriarch",
    "/Game/Pawns/Animals/SpiderNocturnal/BP_WolfSpider.BP_WolfSpider_C": "Nocturnal Spider",
    "/Game/Pawns/Animals/SpiderTarantula/BP_SpiderTarantula.BP_SpiderTarantula_C": "Tarantula",
    "/Game/Pawns/Animals/SpiderTarantulaYoung/BP_SpiderTarantula_Young.BP_SpiderTarantula_Young_C": "Tarantula Youngling",
    "/Game/Pawns/Animals/SpiderTarantulaYoung/BP_SpiderYellowTarantula_Young.BP_SpiderYellowTarantula_Young_C": "Tarantula Youngling (Yellow)",
    "/Game/Pawns/Animals/Spiderling/BP_Spiderling.BP_Spiderling_C": "Spiderling",
    "/Game/Pawns/Animals/StagBeetle/BP_StagBeetle.BP_StagBeetle_C": "Stag Beetle",
    "/Game/Pawns/Animals/Stinkbug/BP_StinkBug.BP_StinkBug_C": "Stink Bug",
    "/Game/Pawns/Animals/Wasp/BP_Wasp.BP_Wasp_C": "Wasp",
    "/Game/Pawns/Animals/WaspQueen/BP_WaspQueen.BP_WaspQueen_C": "Wasp Queen",
    "/Game/Pawns/Animals/WaspTarantula/BP_WaspTarantula.BP_WaspTarantula_C": "Tarantula Hawk",
    "/Game/Pawns/Animals/WhipSpider/BP_WhipSpider.BP_WhipSpider_C": "Whip Spider",
    "/Game/Pawns/Animals/Mosquito/Crystallized/BP_Crystallized_Mosquito_Winter.BP_Crystallized_Mosquito_Winter_C": "Wyrd-infused Mosquito",
    "/Game/Pawns/Animals/Butterfly/Crystallized/Spring/BP_ButterflyCrystallized_Spring.BP_ButterflyCrystallized_Spring_C": "Wyrd-afflicted Butterfly",
    "/Game/Pawns/Animals/Cockroach/Crystallized/Autumn/BP_CockroachCrystallized_Autumn.BP_CockroachCrystallized_Autumn_C": "Wyrd-afflicted Cockroach (Autumn)",
    "/Game/Pawns/Animals/Cockroach/Crystallized/Spring/BP_CockroachCrystallized_Spring.BP_CockroachCrystallized_Spring_C": "Wyrd-afflicted Cockroach (Spring)",
    "/Game/Pawns/Animals/DragonflyNocturnal/Crystallized/Winter/BP_DragonflyNocturnalCrystallized_Winter.BP_DragonflyNocturnalCrystallized_Winter_C": "Wyrd-afflicted Dragonfly",
    "/Game/Pawns/Animals/FireSalamander/Crystallized/Autumn/BP_FireSalamanderCrystallized_Autumn.BP_FireSalamanderCrystallized_Autumn_C": "Wyrd-afflicted Salamander (Autumn)",
    "/Game/Pawns/Animals/FireSalamander/Crystallized/Winter/BP_FireSalamanderCrystallized_Winter.BP_FireSalamanderCrystallized_Winter_C": "Wyrd-afflicted Salamander (Winter)",
    "/Game/Pawns/Animals/GreenBeetle/Crystallized/Autumn/BP_GreenBeetleCrystallized_Autumn.BP_GreenBeetleCrystallized_Autumn_C": "Wyrd-afflicted Green Beetle (Autumn)",
    "/Game/Pawns/Animals/GreenBeetle/Crystallized/Spring/BP_GreenBeetleCrystallized_Spring.BP_GreenBeetleCrystallized_Spring_C": "Wyrd-afflicted Green Beetle (Spring)",
    "/Game/Pawns/Animals/JumpingSpider/Crystallized/Summer/BP_JumpingSpiderCrystallized_Summer.BP_JumpingSpiderCrystallized_Summer_C": "Wyrd-afflicted Jumping Spider (Summer)",
    "/Game/Pawns/Animals/JumpingSpider/Crystallized/Winter/BP_JumpingSpiderCrystalized_Winter.BP_JumpingSpiderCrystalized_Winter_C": "Wyrd-afflicted Jumping Spider (Winter)",
    "/Game/Pawns/Animals/Lubber/Crystallized/Autumn/BP_LubberCrystallized_Autumn.BP_LubberCrystallized_Autumn_C": "Wyrd-afflicted Lubber (Autumn)",
    "/Game/Pawns/Animals/Lubber/Crystallized/Spring/BP_LubberCrystallized_Spring.BP_LubberCrystallized_Spring_C": "Wyrd-afflicted Lubber (Spring)",
    "/Game/Pawns/Animals/Lubber/Crystallized/Summer/BP_LubberCrystallized_Summer.BP_LubberCrystallized_Summer_C": "Wyrd-afflicted Lubber (Summer)",
    "/Game/Pawns/Animals/Scorpion/Crystallized/Autumn/BP_ScorpionCrystallized_Autumn.BP_ScorpionCrystallized_Autumn_C": "Wyrd-afflicted Scorpion",
    "/Game/Pawns/Animals/ForgottenCompanions/ForgottenCompanion_DesertCamp/BP_ForgottenCompanion_DesertCamp.BP_ForgottenCompanion_DesertCamp_C": "Forgotten Companion (Desert Camp)",
    "/Game/Pawns/Animals/ForgottenCompanions/ForgottenCompanion_MainCamp/BP_ForgottenCompanion_MainCamp.BP_ForgottenCompanion_MainCamp_C": "Forgotten Companion (Main Camp)",
    "/Game/Pawns/Animals/ForgottenCompanions/ForgottenCompanion_OakCamp/BP_ForgottenCompanion_OakCamp.BP_ForgottenCompanion_OakCamp_C": "Forgotten Companion (Oak Camp)",
    "/Game/Pawns/Animals/ForgottenCompanions/ForgottenCompanion_SwampCamp/BP_ForgottenCompanion_SwampCamp.BP_ForgottenCompanion_SwampCamp_C": "Forgotten Companion (Swamp Camp)",
}


def pretty_creature(cls):
    if cls in CREATURE_NAMES:
        return CREATURE_NAMES[cls]
    base = cls.rsplit(".", 1)[-1]
    base = re.sub(r"^BP_|_C$", "", base)
    parts = [_split_words(p) for p in base.split("_")]
    return parts[0] + (" (" + " ".join(parts[1:]) + ")" if len(parts) > 1 else "")


def pretty_trait(path):
    base = re.sub(r"^CT_", "", path.rsplit(".", 1)[-1])
    return TRAIT_INFO[base][0] if base in TRAIT_INFO else _split_words(base)


def _tamed_span(text):
    marker = '"StoredTamedCreatures":'
    if text.count(marker) != 1:
        raise SystemExit("Couldn't find the companion data in this save.")
    vs = text.index(marker) + len(marker)
    return vs, _skip_value(text, vs)


def _stable_span(text):
    marker = '"SerializedAnimalEntries":'
    if text.count(marker) != 1:
        return None
    vs = text.index(marker) + len(marker)
    return vs, _skip_value(text, vs)


# A creature that carries things has a "CharInv" (or, for the ladybug, "Subobject0")
# field: {"Id": n, "InventoryItems": [{"Class", "Id"}, ...]}. The record "n" holds the
# slot of each item, every item has its own record under its id, and eggs a second
# one under id + "BP". All of them sit next to the creature's other records.
INVENTORY_KEYS = ("CharInv", "Subobject0")


def _item_count(entry):
    return sum(len(entry[k].get("InventoryItems", []))
               for k in INVENTORY_KEYS if k in entry)


def _scan(text):
    """Find every companion (party and stables) and where its records sit."""
    found = []
    if text.count('"StoredTamedCreatures":') == 1:
        vs, ve = _tamed_span(text)
        m = _abs_members(text, vs, ve)
        if "PreSerializeCreatures" in m:
            a, b = m["PreSerializeCreatures"]
            for c in json.loads(text[a:b]):
                cid = str(c["Id"])
                pid = str(c.get("CharProgression", {}).get("Id"))
                if cid in m and pid in m:
                    found.append({"where": "party", "cls": c["Class"], "cid": cid,
                                  "pid": pid, "cspan": m[cid], "pspan": m[pid],
                                  "has_sub": "Subobject0" in c,
                                  "inventory": _item_count(c)})
    sp = _stable_span(text)
    if sp:
        vs, ve = sp
        for ea, eb in _array_elems(text[vs:ve]):
            em = _abs_members(text, vs + ea, vs + eb)
            if "SerializedAnimal" not in em:
                continue
            sa = _abs_members(text, *em["SerializedAnimal"])
            ce = json.loads(text[sa["CreatureEntry"][0]:sa["CreatureEntry"][1]])
            pre = ce["PreSerialize"]
            cid = str(pre["Id"])
            pid = str(pre["CharProgression"]["Id"])
            ser = _abs_members(text, *sa["Serialize"])
            found.append({"where": "stable", "cls": ce["SpawnInfo"]["Class"],
                          "cid": cid, "pid": pid, "cspan": ser[cid], "pspan": ser[pid],
                          "has_sub": "Subobject0" in pre,
                          "inventory": _item_count(pre)})
    return found


def max_level(base, quality):
    return base + 100 + 10 * (quality + 1)


def _parse_quality(value):
    """0-3 from a number or a name like 'Legendary'."""
    t = str(value).strip().lower()
    for n, name in enumerate(QUALITY_NAMES):
        if t in (name.lower(), str(n)):
            return n
    raise SystemExit("Quality must be one of: " + ", ".join(QUALITY_NAMES) + ".")


TRAIT_WARNING = "The game can't load a save that has a companion without any trait."


def species_warning(cls):
    """Known in-game problems of a creature type, or "" if none are known."""
    if "/ArmoredHornet/" in cls:
        return ("Armored Hornet: it can be ridden, but it can't fly up and you can't "
                "dismount. Not usable as a mount.")
    if "BP_Roadsman_Companion" in cls:
        return "Roadsman: apparently doesn't work as a companion; the game ignores it."
    if "/ForgottenCompanions/" in cls:
        return "Forgotten Companion: apparently doesn't work; the game ignores it."
    return ""


def without_traits(text):
    """Labels of the companions that have no trait."""
    return [c["label"] for c in list_companions(text) if not c["trait_paths"]]


def list_companions(text):
    out = []
    for f in _scan(text):
        cr = json.loads(text[f["cspan"][0]:f["cspan"][1]])
        pr = json.loads(text[f["pspan"][0]:f["pspan"][1]])
        base = pr.get("NLevel", 0)
        gained = pr.get("Level", 1)
        quality = pr.get("LQ", 0)
        level = base + gained
        have = pr.get("Attributes", {})
        health = cr.get("Health")
        attrs = {n: have.get(k, 0) for n, k in ANIMAL_ATTRS}
        budget = CREATURE_POINTS_PER_LEVEL * (level - 1)
        # count every attribute the creature has, not just the four we edit
        used = sum(v for v in have.values() if isinstance(v, (int, float)))
        species = pretty_creature(f["cls"])
        nick = pr.get("Name") or ""
        label = f"{nick} ({species})" if nick else species
        if f["where"] == "stable":
            label += " (stable)"
        out.append({
            "id": f["cid"], "pid": f["pid"], "cls": f["cls"], "name": species,
            "nickname": nick, "label": label, "location": f["where"],
            "level": level, "base": base, "quality": quality,
            "inventory": f["inventory"],
            "max_level": max_level(base, quality), "xp": pr.get("XP"),
            "points_budget": budget, "points_used": used,
            "points_free": budget - used,
            "attrs": attrs,
            "health": health, "energy": cr.get("Energy"),
            # the save stores the missing part: 0 (or absent) is a full bar
            "resilience": max(0, MAX_RESILIENCE - cr.get("Resilience", 0)),
            "bond": pr.get("OR"),
            "ais": cr.get("AIS"),
            "traits": [pretty_trait(t) for t in pr.get("Traits", [])],
            "trait_paths": list(pr.get("Traits", [])),
            "colors": creature_colors(pr),
            "bred": bool(pr.get("Bred")),
            "origin": "Bred" if pr.get("Bred") else "Wild",
            "down": health is not None and health <= 0,
            "behaviour": (BEHAVIOURS[int(cr.get("AIS", 0))]
                          if cr.get("AIS", 0) in (0, 1, 2, 3) else "?"),
        })
    return out


def _whole(v, name):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SystemExit(f"{name} must be a number.")
    if f != int(f):
        raise SystemExit(f"{name} must be a whole number.")
    if f < 0:
        raise SystemExit(f"{name} can't be negative.")
    return int(f)


def _number(v, name):
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SystemExit(f"{name} must be a number.")
    if f < 0:
        raise SystemExit(f"{name} can't be negative.")
    return f


def _edit_records(text, comp, fix_creature=None, fix_progress=None):
    """Apply functions to a creature's two records, editing only those spans."""
    f = next((x for x in _scan(text) if x["cid"] == comp["id"]), None)
    if not f:
        raise SystemExit("That companion wasn't found.")
    jobs = []
    if fix_creature:
        jobs.append((f["cspan"], fix_creature))
    if fix_progress:
        jobs.append((f["pspan"], fix_progress))
    for (a, b), fn in sorted(jobs, key=lambda j: -j[0][0]):
        text = text[:a] + fn(text[a:b]) + text[b:]
    return text


def _find(text, cid):
    comp = next((c for c in list_companions(text) if c["id"] == str(cid)), None)
    if not comp:
        raise SystemExit("That companion wasn't found.")
    return comp


def edit_companion(text, cid, level=None, attrs=None, resilience=None, bond=None,
                   health=None, base=None, quality=None, name=None):
    """Change a companion. Returns (new_text, notes). Raises SystemExit on bad input.

    level: the current level as shown in game. base: the base level. quality: 0-3 or
    a name from QUALITY_NAMES. If only the base level changes, the levels gained on
    top of it are kept, so the current level moves with it.
    name: the nickname; "" removes it.
    Attribute points aren't set directly: they follow from the level (2 per level
    above 1).
    """
    comp = _find(text, cid)
    notes = []
    old_base, old_q, old_level = comp["base"], comp["quality"], comp["level"]
    new_base = old_base if base is None else _whole(base, "Base level")
    new_q = old_q if quality is None else _parse_quality(quality)
    top = max_level(new_base, new_q)
    lowest = new_base + 1
    if level is None:
        new_level = new_base + (old_level - old_base)
        if (new_base, new_q) != (old_base, old_q) and new_level > top:
            new_level = top
            notes.append(f"The level was lowered to the new maximum of {top}.")
    else:
        new_level = _whole(level, "Level")
        if new_level < lowest:
            raise SystemExit(f"Level must be at least {lowest} (base level + 1).")
        if new_level > top:
            raise SystemExit(f"Level can't be above {top}, this creature's maximum "
                             "(base level + 100 + quality bonus).")
    if new_base != old_base and new_base > MAX_NATURAL_BASE:
        notes.append(BASE_LEVEL_HINT)
    new_attrs = dict(comp["attrs"])
    for n, v in (attrs or {}).items():
        new_attrs[n] = _whole(v, n + " attribute")
    others = comp["points_used"] - sum(comp["attrs"].values())   # attributes we don't edit
    level_changed = new_level != old_level
    if level_changed and new_level > FULL_LEVEL:
        notes.append(LEVEL_HINT)
    gained = new_level - new_base
    old_gained = old_level - old_base
    attrs_changed = new_attrs != comp["attrs"]
    for n, v in new_attrs.items():
        # only block what makes it worse: raising an attribute above the level, or
        # lowering the level below an attribute. Lowering an attribute is fine.
        worse = v > comp["attrs"][n] or new_level < old_level
        if v > MAX_ATTRIBUTE and v > comp["attrs"][n]:
            raise SystemExit(f"{n} attribute can't be above {MAX_ATTRIBUTE}.")
        if v > new_level and worse:
            raise SystemExit(ATTR_TOO_HIGH)
    if level_changed or attrs_changed:
        budget = CREATURE_POINTS_PER_LEVEL * (new_level - 1)
        total = sum(new_attrs.values()) + others
        was_over = max(0, comp["points_used"] - comp["points_budget"])
        now_over = max(0, total - budget)
        # Block edits that overspend, but never block one that reduces an
        # overspend that is already there (so a bad creature can be fixed
        # one step at a time).
        if now_over > was_over:
            raise SystemExit(
                f"Not enough attribute points! At level {new_level} this creature has "
                f"{budget} points to spend in total, but the attributes add up to "
                f"{total}. Lower an attribute or raise the level.")
    new_res = new_bond = new_health = None
    if resilience is not None:
        new_res = _number(resilience, "Resilience")
        if new_res > MAX_RESILIENCE:
            new_res = MAX_RESILIENCE
            notes.append(f"Resilience can't be above {MAX_RESILIENCE}, so it was set to {MAX_RESILIENCE}.")
    if bond is not None:
        new_bond = _number(bond, "Bond")
        if new_bond > MAX_BOND:
            new_bond = MAX_BOND
            notes.append(f"Bond can't be above {MAX_BOND}, so it was set to {MAX_BOND}.")
    if health is not None:
        new_health = _number(health, "Health")

    def fix_progress(obj):
        if name is not None and name.strip() != comp["nickname"]:
            obj = (_obj_set(obj, "Name", json.dumps(name.strip(), ensure_ascii=False))
                   if name.strip() else _obj_del(obj, "Name"))
        # like the game, leave a field out when it holds its default value
        for key, old, new, default in (("NLevel", old_base, new_base, 0),
                                       ("Level", old_gained, gained, 1),
                                       ("LQ", old_q, new_q, 0)):
            if new != old:
                obj = (_obj_del(obj, key) if new == default
                       else _obj_set(obj, key, str(new)))
        if attrs and new_attrs != comp["attrs"]:
            cur = _obj_get(obj, "Attributes")
            d = json.loads(cur) if cur else {}
            for (n, key) in ANIMAL_ATTRS:
                if new_attrs[n]:
                    d[key] = new_attrs[n]
                else:
                    d.pop(key, None)
            obj = _obj_set(obj, "Attributes", json.dumps(d, separators=(",", ":")))
        if new_bond is not None:
            obj = _obj_set(obj, "OR", _numtxt(new_bond))
        return obj

    def fix_creature(obj):
        if new_res is not None:
            missing = MAX_RESILIENCE - new_res
            if missing == 0:
                obj = _obj_del(obj, "Resilience")
            else:
                obj = _obj_set(obj, "Resilience", _numtxt(missing))
        if new_health is not None:
            obj = _obj_set(obj, "Health", _numtxt(new_health))
        return obj

    return _edit_records(text, comp, fix_creature, fix_progress), notes


def revive_companion(text, cid):
    """Refill health and resilience."""
    comp = _find(text, cid)

    def fix(obj):
        obj = _obj_set(obj, "Health", str(REVIVE_HEALTH))
        obj = _obj_del(obj, "Resilience")
        return obj

    return _edit_records(text, comp, fix_creature=fix)


def revive_all(text):
    """Heal/revive every creature, in the party and in the stables."""
    for c in list_companions(text):
        text = revive_companion(text, c["id"])
    return text


# ---------------------------------------------------------------- traits
# A creature's traits are a list of paths in its progression record, up to three, e.g.
# "/Game/Pawns/Common/CharacterTraits/Sturdy/CT_Sturdy.CT_Sturdy".
MAX_TRAITS = 3
TRAIT_DIR = "/Game/Pawns/Common/CharacterTraits"
TRAIT_PATH_RE = re.compile(r"^/Game/(?:[A-Za-z0-9_]+/)+CT_([A-Za-z0-9_]+)\.CT_\1$")
TRAIT_IN_TEXT_RE = re.compile(r'"(/Game/(?:[A-Za-z0-9_]+/)+CT_([A-Za-z0-9_]+)\.CT_\2)"')
# Every trait in the game, read from its own data files (FModel export of
# /Game/Pawns/Common/CharacterTraits): folder name, name as shown in game, rarity, text.
# The path of a trait is built from its folder name, e.g. .../Sturdy/CT_Sturdy.CT_Sturdy.
TRAIT_INFO = {
    "Bioluminescence": ("Bioluminescense", "Common", "The companion emits a bioluminescencent light."),
    "Bolstered": ("Bolstered", "Uncommon", "Hardened carapace, reducing damage taken."),
    "DefensiveTactician": ("Defensive Tactician", "Legendary", "Inspires others with their will to defend their home."),
    "EnhancedMetabolism": ("Enhanced Metabolism", "Uncommon", "Reacts well to Elixirs, increasing their effects."),
    "Excavator": ("Excavator", "Rare", "Helps when mining some resources."),
    "FastLearner": ("Fast Learner", "Uncommon", "Learns from its mistakes."),
    "HealingAura": ("Healing Aura", "Legendary", "Its presence soothes every wound."),
    "HiddenPouch": ("Hidden Pouch", "Uncommon", "Inventory slightly bigger than usual."),
    "ImprovedJump": ("Improved Jump", "Uncommon", "Jumps higher."),
    "IncreasedInventory": ("Increased Inventory", "Rare", "Inventory bigger than usual."),
    "LikeASoftPlushie": ("Like a Soft Plushie", "Rare", "Unusually high body temperature."),
    "LoyalToTheEnd": ("Loyal to the end", "Legendary", "Follows you until death, no matter what."),
    "Metabolism": ("Metabolism", "Common", "Reacts well to Elixirs, slightly increasing their effects."),
    "Mycologist": ("Mycologist", "Rare", "Helps when gathering fungi-based resources."),
    "Pollinator": ("Pollinator", "Rare", "Helps when gathering plant-based resources."),
    "Scrapbug": ("Scrapbug", "Rare", "Helps when gathering metal-based resources."),
    "ShareTheLove": ("Share the love", "Uncommon", "Inspires others with their will to defend their home."),
    "StinkExplosion": ("Stink Explosion", "Rare", "Has a last resort, just in case."),
    "Sturdy": ("Sturdy", "Common", "Slightly hardened carapace."),
    "SweetTooth": ("Sweet Tooth", "Common", "Helps when gathering sugary resources."),
    "Territorial": ("Territorial", "Uncommon", "Really protective of their home."),
    "ThickChitin": ("Thick Chitin", "Rare", "Hardened carapace, greatly reducing damage taken."),
    "TooCuteToDie": ("Too Cute To Die", "Legendary", "When incapacitated there is a slight chance it recovers itself."),
}
GAME_TRAITS = tuple(TRAIT_INFO)


def trait_path(folder):
    return f"{TRAIT_DIR}/{folder}/CT_{folder}.CT_{folder}"


def valid_trait_path(path):
    return bool(TRAIT_PATH_RE.match(path or ""))


def traits_in_save(text):
    """Trait paths mentioned anywhere in a save."""
    return {m.group(1) for m in TRAIT_IN_TEXT_RE.finditer(text)}


def trait_choices(extra=None):
    """[(label, path, verified)] for every trait we know, sorted by name."""
    paths = {trait_path(f) for f in GAME_TRAITS} | set(extra or [])   # extra: from your saves
    order = {"Common": 0, "Uncommon": 1, "Rare": 2, "Legendary": 3}

    def key(p):
        info = TRAIT_INFO.get(re.sub(r"^CT_", "", p.rsplit(".", 1)[-1]))
        return (order.get(info[1], 9) if info else 9, pretty_trait(p).lower())

    return [(pretty_trait(p) + (f"  ({trait_rarity(p)})" if trait_rarity(p) else ""), p, True)
            for p in sorted(paths, key=key)]


def trait_rarity(path):
    """Common / Uncommon / Rare / Legendary, as the game shows it ('' if not known)."""
    info = TRAIT_INFO.get(re.sub(r"^CT_", "", path.rsplit(".", 1)[-1]))
    return info[1] if info else ""


def resolve_trait(name, extra=None):
    """A trait path from a full path, or a name like 'sturdy' / 'Thick Chitin'."""
    name = (name or "").strip()
    if name.startswith("/Game/"):
        return name
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    rows = trait_choices(extra)
    exact = [r for r in rows if re.sub(r"[^a-z0-9]", "", pretty_trait(r[1]).lower()) == key]
    hits = exact or [r for r in rows
                     if key and key in re.sub(r"[^a-z0-9]", "", pretty_trait(r[1]).lower())]
    if len(hits) != 1:
        raise SystemExit("Trait name matched %d traits. Choices: %s" %
                         (len(hits), ", ".join(pretty_trait(r[1]) for r in rows)))
    return hits[0][1]


def _write_traits(text, cid, paths):
    comp = _find(text, cid)
    val = json.dumps(list(paths), separators=(",", ":"))
    out = _edit_records(text, comp, fix_progress=lambda obj: _obj_set(obj, "Traits", val))
    json.loads(out)
    return out


def add_trait(text, cid, path):
    """Give a companion one more trait (at most three, no repeats)."""
    path = (path or "").strip()
    if not valid_trait_path(path):
        raise SystemExit("That doesn't look like a trait's internal name. It should look "
                         "like " + trait_path("Sturdy"))
    have = list(_find(text, cid)["trait_paths"])
    if len(have) >= MAX_TRAITS:
        raise SystemExit(f"This creature already has {MAX_TRAITS} traits, the most it can "
                         "have. Remove one first.")
    if path in have:
        raise SystemExit(f"This creature already has {pretty_trait(path)}.")
    return _write_traits(text, cid, have + [path])


def remove_trait(text, cid, path):
    """Take one trait off a companion."""
    have = list(_find(text, cid)["trait_paths"])
    if path not in have:
        raise SystemExit("This creature doesn't have that trait.")
    have.remove(path)
    return _write_traits(text, cid, have)


# ------------------------------------------------------ duplicate a companion
def _bundle(text, f):
    """Everything that makes up one companion: (list entry, {record key: raw JSON})."""
    if f["where"] == "stable":
        vs, ve = _stable_span(text)
        for ea, eb in _array_elems(text[vs:ve]):
            em = _abs_members(text, vs + ea, vs + eb)
            sa = _abs_members(text, *em["SerializedAnimal"])
            ce = json.loads(text[sa["CreatureEntry"][0]:sa["CreatureEntry"][1]])
            if str(ce["PreSerialize"]["Id"]) != f["cid"]:
                continue
            ser = _abs_members(text, *sa["Serialize"])
            entry = dict(ce["PreSerialize"], Class=f["cls"])
            return entry, {k: text[a:b] for k, (a, b) in ser.items()}
    else:
        vs, ve = _tamed_span(text)
        m = _abs_members(text, vs, ve)
        a, b = m["PreSerializeCreatures"]
        entry = next(e for e in json.loads(text[a:b]) if str(e["Id"]) == f["cid"])
        keys = [f["cid"], f["pid"]]
        for k in INVENTORY_KEYS:
            if k in entry:
                keys.append(str(entry[k]["Id"]))
                for item in entry[k].get("InventoryItems", []):
                    keys += [str(item["Id"]), str(item["Id"]) + "BP"]
        return entry, {k: text[slice(*m[k])] for k in keys if k in m}
    raise SystemExit("That companion wasn't found.")


def _insert_bundle(text, where, entry, records):
    """Put a companion into the party or into a stable. Returns the new text."""
    dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
    body = ",".join(json.dumps(k) + ":" + v for k, v in records.items())
    if where == "party":
        if text.count('"StoredTamedCreatures":') != 1:
            raise SystemExit("This save has no companion section yet. Tame a creature "
                             "in-game first, then try again.")
        vs, ve = _tamed_span(text)
        a, b = _abs_members(text, vs, ve)["PreSerializeCreatures"]
        text = text[:ve - 1] + "," + body + text[ve - 1:]       # records first
        sep = "" if text[a:b] == "[]" else ","
        line = {"Class": entry["Class"]}
        line.update((k, v) for k, v in entry.items() if k != "Class")
        return text[:b - 1] + sep + dump(line) + text[b - 1:]
    sp = _stable_span(text)
    if not sp:
        raise SystemExit("This save has no stable section. Claim a tree and build a "
                         "stable in-game first.")
    vs, ve = sp
    zero = {"X": 0, "Y": 0, "Z": 0}
    head = {"Version": 2, "CreatureEntry": {
        "SpawnInfo": {"Class": entry["Class"], "Transform": {
            "Loc": zero, "Rot": zero, "Scale": {"X": 1, "Y": 1, "Z": 1}},
            "Id": entry["Id"]},
        "PreSerialize": {k: v for k, v in entry.items() if k != "Class"}}}
    element = ('{"SerializedAnimal":' + dump(head)[:-1] + ',"Serialize":{' + body + "}}}")
    sep = "" if text[vs:ve] == "[]" else ","
    return text[:ve - 1] + sep + element + text[ve - 1:]


def _party_size(text):
    return sum(1 for f in _scan(text) if f["where"] == "party")


def _full_party():
    return SystemExit(f"You already have {MAX_PARTY} active companions, the most that "
                      "can follow you.")


def move_companion(text, cid, destination):
    """Summon a stabled companion ("party") or put a summoned one in a stable
    ("stable"). Same creature, same ids, inventory included. Returns the new text."""
    cid = str(cid)
    f = next((f for f in _scan(text) if f["cid"] == cid), None)
    if not f:
        raise SystemExit("That companion wasn't found.")
    if f["where"] == destination:
        return text
    if destination == "party" and _party_size(text) >= MAX_PARTY:
        raise _full_party()
    entry, records = _bundle(text, f)
    text = _insert_bundle(delete_companion(text, cid), destination, entry, records)
    json.loads(text)                                        # never hand back broken JSON
    return text


def duplicate_companion(text, cid, destination=None, with_inventory=False):
    """Make a copy of a companion with new ids of its own.

    destination: "party", "stable", or None for the same place as the original (a full
    party sends the copy to a stable instead). The copy gets its own inventory: with
    copies of all items if with_inventory, otherwise empty.
    Returns (new_text, new_id, where, notes).
    """
    cid = str(cid)
    f = next((f for f in _scan(text) if f["cid"] == cid), None)
    if not f:
        raise SystemExit("That companion wasn't found.")
    notes = []
    where = destination or f["where"]
    if where == "party" and _party_size(text) >= MAX_PARTY:
        if destination:
            raise _full_party()
        where = "stable"
        notes.append(f"Your party is full ({MAX_PARTY}/{MAX_PARTY}), so the copy went to "
                     "a stable.")
    entry, records = _bundle(text, f)
    entry = json.loads(json.dumps(entry))
    keys = [k for k in INVENTORY_KEYS if k in entry]
    old_items = [str(i["Id"]) for k in keys for i in entry[k].get("InventoryItems", [])]
    old_ids = [cid, f["pid"]] + [str(entry[k]["Id"]) for k in keys]
    if with_inventory:
        old_ids += old_items
    ids = dict(zip(old_ids, _next_ids(text, len(old_ids))))
    dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
    new_records = {}
    if not with_inventory:
        for item in old_items:                    # leave the items with the original
            records.pop(item, None)
            records.pop(item + "BP", None)
    for key, raw in records.items():
        base = key[:-2] if key.endswith("BP") else key
        new_records[str(ids[base]) + key[len(base):] if base in ids else key] = raw
    for k in keys:
        old_inv = str(entry[k]["Id"])
        slots = json.loads(records.get(old_inv, '{"InventoryItems":[]}'))
        if with_inventory:
            for item in slots.get("InventoryItems", []) + entry[k].get("InventoryItems", []):
                item["Id"] = ids.get(str(item["Id"]), item["Id"])
        else:
            slots["InventoryItems"] = []
            entry[k]["InventoryItems"] = []
        entry[k]["Id"] = ids[old_inv]
        new_records[str(ids[old_inv])] = dump(slots)
    entry["Id"] = ids[cid]
    entry["CharProgression"]["Id"] = ids[f["pid"]]
    text = _insert_bundle(text, where, entry, new_records)
    json.loads(text)
    if old_items:
        notes.append(f"The inventory was copied too ({len(old_items)} items)."
                     if with_inventory else "The copy's inventory is empty.")
    return text, str(ids[cid]), where, notes


# --------------------------------------------------------- delete a companion
def delete_companion(text, cid):
    """Remove a companion completely, as if it had never existed.

    A party companion is a line in the party list plus its records (creature,
    progression and, for creatures that carry an inventory, that inventory). A
    stabled companion is one entry holding all of its records. Both are cut out
    whole. No other part of the save refers to a companion's ids (checked on real
    saves), so nothing is left behind. Returns the new text.
    """
    cid = str(cid)
    comp = next((f for f in _scan(text) if f["cid"] == cid), None)
    if not comp:
        raise SystemExit("That companion wasn't found.")

    if comp["where"] == "stable":
        vs, ve = _stable_span(text)
        cut = _element_removal(
            text, vs, ve, lambda e: str(e["SerializedAnimal"]["CreatureEntry"]
                                        ["PreSerialize"]["Id"]) == cid)
        if not cut:
            raise SystemExit("Couldn't find that stabled companion's entry.")
        text = text[:cut[0]] + text[cut[1]:]
    else:
        vs, ve = _tamed_span(text)
        a, b = _abs_members(text, vs, ve)["PreSerializeCreatures"]
        entry = next(e for e in json.loads(text[a:b]) if str(e["Id"]) == cid)
        ids = [cid, comp["pid"]]
        for k in INVENTORY_KEYS:                 # its inventory and what is in it
            if k in entry:
                ids.append(str(entry[k]["Id"]))
                for item in entry[k].get("InventoryItems", []):
                    ids += [str(item["Id"]), str(item["Id"]) + "BP"]
        for key in ids:                          # its records first...
            vs, ve = _tamed_span(text)
            cut = _member_removal(text, vs, ve, key)
            if cut:
                text = text[:cut[0]] + text[cut[1]:]
        vs, ve = _tamed_span(text)               # ...then its line in the party list
        a, b = _abs_members(text, vs, ve)["PreSerializeCreatures"]
        cut = _element_removal(text, a, b, lambda e: str(e["Id"]) == cid)
        if not cut:
            raise SystemExit("Couldn't find that companion in the party list.")
        text = text[:cut[0]] + text[cut[1]:]
    json.loads(text)                             # never hand back broken JSON
    return text


# ------------------------------------------------------------ add a companion
def species_in_save(text):
    """Creature types present in a save: {class path: how that type is stored}."""
    out = {}
    for f in _scan(text):
        pr = json.loads(text[f["pspan"][0]:f["pspan"][1]])
        out.setdefault(f["cls"], {
            "level_key": "NLevel" if "NLevel" in pr else "Level",
            "subobject": f["has_sub"] and f["where"] == "party"})
    return out


def _player_owner(text):
    i = text.find('"PlayerCharacter"')
    for start in ([i] if i >= 0 else []) + [0]:
        m = re.compile(r'"OwningPlayer":(\{[^{}]*\})').search(text, start)
        if m:
            return json.loads(m.group(1))
    return None


def _next_ids(text, n):
    nums = [int(x) for x in re.findall(r'"Id":(\d+)', text)]
    nums += [int(x) for x in re.findall(r'"(\d{4,})":[{\[]', text)]
    start = max(nums, default=100000) + 1
    return [start + i for i in range(n)]


CLASS_PATH_RE = re.compile(r"^/Game/Pawns/(?:[A-Za-z0-9_]+/)+BP_([A-Za-z0-9_]+)\.BP_\1_C$")
CUSTOM_INFO = {"level_key": "NLevel", "subobject": False}


def valid_class_path(cls):
    """True if cls looks like a creature's internal name, e.g.
    /Game/Pawns/Animals/Gecko/BP_Gecko.BP_Gecko_C"""
    return bool(CLASS_PATH_RE.match(cls or ""))


GECKO_CLASS = "/Game/Pawns/Animals/Gecko/BP_Gecko.BP_Gecko_C"
# A creature's coloring is stored in its progression record as three ARGB colors, one
# for each of the three color areas on its body (MC_R, MC_G, MC_B). A normal gecko has
# none of these fields. The rust gecko has them, copied here exactly from a rust gecko
# tamed in the game. It is the same BP_Gecko class: there is no separate rust creature.
ANT_WARRIOR_CLASS = "/Game/Pawns/Animals/Ants/AntWarrior_Red/BP_AntWarrior_Red.BP_AntWarrior_Red_C"
COLOR_KEYS = ("MC_R", "MC_G", "MC_B")
CREATURE_COLORS = {
    "rust": {"label": "Rust gecko", "only": GECKO_CLASS,
             "MC_R": 4291645737, "MC_G": 4294935910, "MC_B": 4294944913},
    # copied exactly from a tamed hive-variant Bull Ant (internal name "Ant Warrior (Red)")
    "hivegreen": {"label": "Hive Green", "only": ANT_WARRIOR_CLASS,
                  "MC_R": 4292341248, "MC_G": 4291291648, "MC_B": 4281044965},
}


def argb_to_hex(v):
    """A stored color (ARGB number) as #RRGGBB."""
    return "#%06X" % (int(v) & 0xFFFFFF)


def hex_to_argb(text):
    """#RRGGBB (or RRGGBB) as a stored color: fully opaque, like the game's own."""
    t = (text or "").strip().lstrip("#")
    if not re.fullmatch(r"[0-9A-Fa-f]{6}", t):
        raise SystemExit("A color must be six hex digits, like #CD5129.")
    return 0xFF000000 | int(t, 16)


def colors_from_hex(hexes):
    """Three #RRGGBB strings -> {"MC_R": n, "MC_G": n, "MC_B": n}."""
    if len(hexes) != 3:
        raise SystemExit("Give three colors.")
    return {k: hex_to_argb(h) for k, h in zip(COLOR_KEYS, hexes)}


def _clean_colors(c):
    try:
        out = {k: int(c[k]) for k in COLOR_KEYS}
    except (KeyError, TypeError, ValueError):
        raise SystemExit("A color set needs MC_R, MC_G and MC_B numbers.")
    if any(not 0 <= v <= 0xFFFFFFFF for v in out.values()):
        raise SystemExit("A color value is out of range.")
    return out


def creature_colors(progression):
    """The three stored colors of a creature's progression record, or None."""
    if all(k in progression for k in COLOR_KEYS):
        return {k: progression[k] for k in COLOR_KEYS}
    return None


def set_creature_color(text, cid, colors):
    """Set a companion's three colors ({"MC_R","MC_G","MC_B"} numbers), or give None
    to remove them (default look). Only that creature's progression record changes."""
    comp = _find(text, cid)
    cols = None if colors is None else _clean_colors(colors)

    def fix(obj):
        for k in COLOR_KEYS:
            obj = _obj_del(obj, k) if cols is None else _obj_set(obj, k, str(cols[k]))
        return obj

    out = _edit_records(text, comp, fix_progress=fix)
    json.loads(out)
    return out


def add_companion(text, cls, level=None, nickname="", info=None, destination=None,
                  color=None, base=0, quality=0):
    """Add a new tamed creature. Returns (new_text, where, notes).

    destination: "party", "stable", or None (party if there is room, else stable).
    color: None, a key of CREATURE_COLORS, or {"MC_R": n, "MC_G": n, "MC_B": n}.
    level: current level; None or "" means base + 1, like a new hatchling.
    """
    cls = (cls or "").strip()
    info = info or KNOWN_SPECIES.get(cls) or species_in_save(text).get(cls)
    unverified = False
    if not info:
        if not valid_class_path(cls):
            raise SystemExit(
                "That doesn't look like a creature's internal name. It should look "
                "like /Game/Pawns/Animals/Gecko/BP_Gecko.BP_Gecko_C")
        info, unverified = dict(CUSTOM_INFO), True
    base = _whole(base, "Base level")
    quality = _parse_quality(quality)
    lvl = base + 1 if level in (None, "") else _whole(level, "Level")
    top = max_level(base, quality)
    if not base + 1 <= lvl <= top:
        raise SystemExit(f"Level must be from {base + 1} (base level + 1) to {top} "
                         "(the maximum).")
    owner = _player_owner(text)
    if not owner:
        raise SystemExit("Couldn't find your player record in this save.")
    found = _scan(text)
    party_n = sum(1 for f in found if f["where"] == "party")
    where = destination or ("party" if party_n < MAX_PARTY else "stable")
    if where == "party" and party_n >= MAX_PARTY:
        raise SystemExit(
            f"You already have {MAX_PARTY} active companions, the most that can "
            "follow you. Add this one to a stable instead.")
    cid, pid, sid = _next_ids(text, 3)
    prog = {"Attributes": {}, "Traits": [], "OR": START_BOND, "Bred": True}
    for key, value, default in (("NLevel", base, 0), ("Level", lvl - base, 1),
                                ("LQ", quality, 0)):
        if value != default:
            prog[key] = value
    nick = (nickname or "").strip()
    if nick:
        prog["Name"] = nick
    if color:
        if isinstance(color, str):
            spec = CREATURE_COLORS.get(color)
            if not spec:
                raise SystemExit("Unknown color. Choices: " + ", ".join(CREATURE_COLORS))
            if spec.get("only") and cls != spec["only"]:
                raise SystemExit(f"The {spec['label']} preset is only for "
                                 f"{pretty_creature(spec['only'])}s.")
            color = {k: spec[k] for k in COLOR_KEYS}
        prog.update(_clean_colors(color))
    dump = lambda o: json.dumps(o, separators=(",", ":"), ensure_ascii=False)
    notes = []
    if base > MAX_NATURAL_BASE:
        notes.append(BASE_LEVEL_HINT)
    if lvl > FULL_LEVEL:
        notes.append(LEVEL_HINT)

    if where == "party":
        if text.count('"StoredTamedCreatures":') != 1:
            raise SystemExit("This save has no companion section yet. Tame a creature "
                             "in-game first, then try again.")
        vs, ve = _tamed_span(text)
        m = _abs_members(text, vs, ve)
        pa, pb = m["PreSerializeCreatures"]
        entry = {"Class": cls, "Id": cid}
        recs = "," + dump({str(cid): {"Health": REVIVE_HEALTH, "OwningPlayer": owner}})[1:-1]
        if info.get("subobject"):
            entry["Subobject0"] = {"Id": sid, "InventoryItems": []}
            recs += "," + dump({str(sid): {"InventoryItems": []}})[1:-1]
        entry["CharProgression"] = {"Id": pid}
        recs += "," + dump({str(pid): prog})[1:-1]
        text = text[:ve - 1] + recs + text[ve - 1:]            # records first (later offset)
        sep = "" if text[pa:pb] == "[]" else ","
        text = text[:pb - 1] + sep + dump(entry) + text[pb - 1:]
        notes.append(f"Added to your party ({party_n + 1}/{MAX_PARTY}).")
    else:
        if info.get("subobject"):
            raise SystemExit("This creature type carries an inventory, and I haven't "
                             "seen how a stabled one is saved, so it can't be added to "
                             "a stable yet. Free up a party slot instead.")
        sp = _stable_span(text)
        if not sp:
            raise SystemExit("This save has no stable section. Claim a tree and build "
                             "a stable in-game first.")
        vs, ve = sp
        zero = {"X": 0, "Y": 0, "Z": 0}
        entry = {"SerializedAnimal": {"Version": 2, "CreatureEntry": {
            "SpawnInfo": {"Class": cls, "Transform": {
                "Loc": zero, "Rot": zero, "Scale": {"X": 1, "Y": 1, "Z": 1}}, "Id": cid},
            "PreSerialize": {"Id": cid, "CharProgression": {"Id": pid}}},
            "Serialize": {str(cid): {"Health": REVIVE_HEALTH, "OwningPlayer": owner},
                          str(pid): prog}}}
        sep = "" if text[vs:ve] == "[]" else ","
        text = text[:ve - 1] + sep + dump(entry) + text[ve - 1:]
        notes.append("Added to a stable.")
    if unverified:
        notes.append(
            "UNVERIFIED creature name: if the game doesn't recognize it, the companion "
            "may not appear or the game may not load the save. Test on a backup.")
    elif info.get("imported"):
        notes.append(
            "UNVERIFIED creature: the name comes from the game, but how this creature "
            "is saved has never been checked. It may not appear, or the game may not "
            "load the save. Test on a backup.")
    if color:
        notes.append("Colors set." + ("" if cls == GECKO_CLASS else
                     " Colors have only been seen on geckos, so this creature may "
                     "ignore them."))
    if species_warning(cls):
        notes.append(species_warning(cls))
    if not prog["Traits"]:
        notes.append("Add at least one trait: " + TRAIT_WARNING)
    return text, where, notes


CREATURE_NAME_RE = re.compile(
    r"/Game/Pawns/(?:Animals/(?:[A-Za-z0-9_]+/)+|Humanoids/WyrdWeaver/)"
    r"BP_([A-Za-z0-9_]+)\.BP_\1_C(?![A-Za-z0-9_])")
ITEM_NAME_RE = re.compile(
    r"/Game/Items/(?:[A-Za-z0-9_]+/)+BPI_([A-Za-z0-9_-]+)\.BPI_\1_C(?![A-Za-z0-9_-])")


# Helper classes that live in the creature folders but are not creatures (effects,
# camera shakes, spawners, NPC riders, base classes...).
CREATURE_JUNK_RE = re.compile(
    r"Trail|FX|Footstep|Zoom|Matinee|Spawner|Manager|Cosmetic|BP_C[SM]_|BP_PM_|"
    r"Shake|Cine|Rider|BaseAnt|Jump|Abilities|Animation")
# Items that are internal to the game (abstract base classes, test items, eggs that
# are being incubated). They are still listed, because you asked for everything,
# but they are labelled and the editor warns before adding one.
ITEM_INTERNAL_RE = re.compile(r"Base|Test|/IncubatedEggs/")


def names_from_text(text):
    """Find creature and item internal names in any text (the SmallandNameDumper
    file, a UE4SS object dump, a list someone shared...).
    Returns (creature_paths, item_paths) as sets."""
    creatures = {m.group(0) for m in CREATURE_NAME_RE.finditer(text)
                 if not CREATURE_JUNK_RE.search(m.group(0).rsplit("/", 1)[-1])}
    items = {m.group(0) for m in ITEM_NAME_RE.finditer(text)}
    return creatures, items


REMOVED_GUESSES = {
    f"/Game/Pawns/Animals/{f}/BP_{n}.BP_{n}_C" for f, n in (
        ("AlbinoScorpion", "AlbinoScorpion"), ("Tarantula", "Tarantula"),
        ("TarantulaHawkWasp", "TarantulaHawkWasp"), ("HawkWasp", "HawkWasp"),
        ("Ghost/Ghost", "Ghost"), ("Ghost/Ghost", "Ghost_Greater"),
        ("ColonySpider", "ColonySpider"), ("Bird", "Bird"),
        ("BlueTit", "BlueTit"), ("Spider", "Spider"), ("Eagle", "Eagle"))}


def species_choices(extra=None):
    """[(label, class path, info)] for every creature type we can add: those seen in
    saves, those named by the game, and any learned or imported."""
    known = dict(GAME_CREATURES)
    builtin = set(known) | set(KNOWN_SPECIES)
    # names that were guessed once, reported as not working, and removed; an old copy
    # in a player's own settings file must not bring them back
    extra = {c: i for c, i in (extra or {}).items() if c not in REMOVED_GUESSES}
    known.update(extra)
    known.update({c: i for c, i in KNOWN_SPECIES.items()
                  if not i.get("assumed") or c not in known})
    out, seen = [], {}
    for c, i in known.items():
        label = pretty_creature(c)
        if label in seen:                       # one entry per name: keep the built-in one
            if c in builtin and seen[label][1] not in builtin:
                out[out.index(seen[label])] = (label, c, i)
                seen[label] = (label, c, i)
            continue
        seen[label] = (label, c, i)
        out.append(seen[label])
    return sorted(out, key=lambda x: x[0].lower())


# ------------------------------------------------------- inventory: add / delete
# Your inventory is a list of up to 40 entries ({"Class": item type, "Id": n})
# under "PlayerInventory". Each entry's details (Quantity or Durability) live in a
# separate record keyed by that Id in the top-level "Serialize" object, and the
# hotbar points at items by Id. An item with no record data is a single, new item:
# stackable items carry {"Quantity": n} only when n is more than 1, and tools,
# weapons and armor carry no Durability until they are damaged.
INVENTORY_SLOTS = 40
STACK_FOLDERS = {"Resources", "Consumables", "Projectiles", "Baits"}   # assumed to stack
ITEM_PATH_RE = re.compile(r"^/Game/Items/(?:[A-Za-z0-9_]+/)+BPI_([A-Za-z0-9_-]+)\.BPI_\1_C$")
ITEM_IN_TEXT_RE = re.compile(r'"(/Game/Items/(?:[A-Za-z0-9_]+/)+BPI_([A-Za-z0-9_-]+)\.BPI_\2_C)"')

# Item types whose exact internal names have been seen in real saves.
KNOWN_ITEMS = (
    "/Game/Items/ArmorSets/AcornSet/BPI_AcornSet_Helmet1.BPI_AcornSet_Helmet1_C",
    "/Game/Items/ArmorSets/AcornSet/BPI_AcornSet_Helmet2.BPI_AcornSet_Helmet2_C",
    "/Game/Items/ArmorSets/BackersSet/Arms/BPI_BackerSet_Arms.BPI_BackerSet_Arms_C",
    "/Game/Items/ArmorSets/BackersSet/Helmet/BPI_BackerSet_Helmet.BPI_BackerSet_Helmet_C",
    "/Game/Items/ArmorSets/BackersSet/Legs/BPI_BackerSet_Legs.BPI_BackerSet_Legs_C",
    "/Game/Items/ArmorSets/BackersSet/Torso/BPI_BackerSet_Torso.BPI_BackerSet_Torso_C",
    "/Game/Items/ArmorSets/BeeArmor2/Arms/BPI_BeeArmor2_Arms.BPI_BeeArmor2_Arms_C",
    "/Game/Items/ArmorSets/BeeArmor2/Arms/Crystallized/BPI_BeeArmor2_ArmsCrystallized_Spring.BPI_BeeArmor2_ArmsCrystallized_Spring_C",
    "/Game/Items/ArmorSets/BeeArmor2/Helmet/BPI_BeeArmor2_Helmet.BPI_BeeArmor2_Helmet_C",
    "/Game/Items/ArmorSets/BeeArmor2/Helmet/Crystallized/BPI_BeeArmor2_HelmetCrystallized_Spring.BPI_BeeArmor2_HelmetCrystallized_Spring_C",
    "/Game/Items/ArmorSets/BeeArmor2/Legs/BPI_BeeArmor2_Legs.BPI_BeeArmor2_Legs_C",
    "/Game/Items/ArmorSets/BeeArmor2/Legs/Crystallized/BPI_BeeArmor2_LegsCrystallized_Spring.BPI_BeeArmor2_LegsCrystallized_Spring_C",
    "/Game/Items/ArmorSets/BeeArmor2/Torso/BPI_BeeArmor2_Torso.BPI_BeeArmor2_Torso_C",
    "/Game/Items/ArmorSets/BeeArmor2/Torso/Crystallized/BPI_BeeArmor2_TorsoCrystallized_Spring.BPI_BeeArmor2_TorsoCrystallized_Spring_C",
    "/Game/Items/ArmorSets/BlackAntSet1/Arms/BPI_BlackAntSet1_Arms.BPI_BlackAntSet1_Arms_C",
    "/Game/Items/ArmorSets/BlackAntSet1/Helmet/BPI_BlackAntSet1_Helmet.BPI_BlackAntSet1_Helmet_C",
    "/Game/Items/ArmorSets/BlackAntSet1/Legs/BPI_BlackAntSet1_Legs.BPI_BlackAntSet1_Legs_C",
    "/Game/Items/ArmorSets/BlackAntSet1/Torso/BPI_BlackAntSet1_Torso.BPI_BlackAntSet1_Torso_C",
    "/Game/Items/ArmorSets/ChitinSet/Arms/BPI_ChitinArmor_Arms.BPI_ChitinArmor_Arms_C",
    "/Game/Items/ArmorSets/ChitinSet/Helmet/BPI_ChitinArmor_Helmet.BPI_ChitinArmor_Helmet_C",
    "/Game/Items/ArmorSets/ChitinSet/Legs/BPI_ChitinArmor_Legs.BPI_ChitinArmor_Legs_C",
    "/Game/Items/ArmorSets/ChitinSet/Torso/BPI_ChitinArmor_Torso.BPI_ChitinArmor_Torso_C",
    "/Game/Items/ArmorSets/DefaultArmor/Arms/BPI_DefaultArmor_Arms.BPI_DefaultArmor_Arms_C",
    "/Game/Items/ArmorSets/DefaultArmor/Helmet/BPI_DefaultArmor_Helmet.BPI_DefaultArmor_Helmet_C",
    "/Game/Items/ArmorSets/DefaultArmor/Legs/BPI_DefaultArmor_Legs.BPI_DefaultArmor_Legs_C",
    "/Game/Items/ArmorSets/DefaultArmor/Torso/BPI_DefaultArmor_Torso.BPI_DefaultArmor_Torso_C",
    "/Game/Items/ArmorSets/DrustanaSet1/Arms/BPI_DrustanaSet1_Arms.BPI_DrustanaSet1_Arms_C",
    "/Game/Items/ArmorSets/DrustanaSet1/Helmet/BPI_DrustanaSet1_Helmet.BPI_DrustanaSet1_Helmet_C",
    "/Game/Items/ArmorSets/DrustanaSet1/Legs/BPI_DrustanaSet1_Legs.BPI_DrustanaSet1_Legs_C",
    "/Game/Items/ArmorSets/DrustanaSet1/Torso/BPI_DrustanaSet1_Torso.BPI_DrustanaSet1_Torso_C",
    "/Game/Items/ArmorSets/EadricusHelmet/BPI_EadricusSet_Helmet.BPI_EadricusSet_Helmet_C",
    "/Game/Items/ArmorSets/GhostAntSet1/Arms/BPI_GhostAntSet1_Arms.BPI_GhostAntSet1_Arms_C",
    "/Game/Items/ArmorSets/GhostAntSet1/Helmet/BPI_GhostAntSet1_Helmet.BPI_GhostAntSet1_Helmet_C",
    "/Game/Items/ArmorSets/GhostAntSet1/Legs/BPI_GhostAntSet1_Legs.BPI_GhostAntSet1_Legs_C",
    "/Game/Items/ArmorSets/GhostAntSet1/Torso/BPI_GhostAntSet1_Torso.BPI_GhostAntSet1_Torso_C",
    "/Game/Items/ArmorSets/IcarusSet1/Arms/BPI_IcarusSet_Arms.BPI_IcarusSet_Arms_C",
    "/Game/Items/ArmorSets/IcarusSet1/Helmet/BPI_IcarusSet_Helmet.BPI_IcarusSet_Helmet_C",
    "/Game/Items/ArmorSets/IcarusSet1/Legs/BPI_IcarusSet_Legs.BPI_IcarusSet_Legs_C",
    "/Game/Items/ArmorSets/IcarusSet1/Torso/BPI_IcarusSet_Torso.BPI_IcarusSet_Torso_C",
    "/Game/Items/ArmorSets/LisandraSet1/Arms/BPI_LisandraSet1_Arms.BPI_LisandraSet1_Arms_C",
    "/Game/Items/ArmorSets/LisandraSet1/Helmet/BPI_LisandraSet1_Helmet.BPI_LisandraSet1_Helmet_C",
    "/Game/Items/ArmorSets/LisandraSet1/Legs/BPI_LisandraSet1_Legs.BPI_LisandraSet1_Legs_C",
    "/Game/Items/ArmorSets/LisandraSet1/Torso/BPI_LisandraSet1_Torso.BPI_LisandraSet1_Torso_C",
    "/Game/Items/ArmorSets/MantisSet/Arms/BPI_MantisSet_Arms.BPI_MantisSet_Arms_C",
    "/Game/Items/ArmorSets/MantisSet/Helmet/BPI_MantisSet_Helmet.BPI_MantisSet_Helmet_C",
    "/Game/Items/ArmorSets/MantisSet/Legs/BPI_MantisSet_Legs.BPI_MantisSet_Legs_C",
    "/Game/Items/ArmorSets/MantisSet/Torso/BPI_MantisSet_Torso.BPI_MantisSet_Torso_C",
    "/Game/Items/ArmorSets/MirmekSet1/Arms/BPI_MirmekSet1_Arms.BPI_MirmekSet1_Arms_C",
    "/Game/Items/ArmorSets/MirmekSet1/Helmet/BPI_MirmekSet1_Helmet.BPI_MirmekSet1_Helmet_C",
    "/Game/Items/ArmorSets/MirmekSet1/Legs/BPI_MirmekSet1_Legs.BPI_MirmekSet1_Legs_C",
    "/Game/Items/ArmorSets/MirmekSet1/Torso/BPI_MirmekSet1_Torso.BPI_MirmekSet1_Torso_C",
    "/Game/Items/ArmorSets/Misc/JumpingLegs/BPI_JumpingBoots.BPI_JumpingBoots_C",
    "/Game/Items/ArmorSets/PrimalSet1/Arms/BPI_PrimalSet1_Arms.BPI_PrimalSet1_Arms_C",
    "/Game/Items/ArmorSets/PrimalSet1/Helmet/BPI_PrimalSet1_Helmet.BPI_PrimalSet1_Helmet_C",
    "/Game/Items/ArmorSets/PrimalSet1/Legs/BPI_PrimalSet1_Legs.BPI_PrimalSet1_Legs_C",
    "/Game/Items/ArmorSets/PrimalSet1/Torso/BPI_PrimalSet1_Torso.BPI_PrimalSet1_Torso_C",
    "/Game/Items/ArmorSets/PyriteSet/Arms/BPI_PyriteSet_Arms.BPI_PyriteSet_Arms_C",
    "/Game/Items/ArmorSets/PyriteSet/Arms/Crystalized/BPI_PyriteSet_ArmsCrystalized_Summer.BPI_PyriteSet_ArmsCrystalized_Summer_C",
    "/Game/Items/ArmorSets/PyriteSet/Helmet/BPI_PyriteSet_Helmet.BPI_PyriteSet_Helmet_C",
    "/Game/Items/ArmorSets/PyriteSet/Helmet/Crystallized/BPI_PyriteSet_HelmetCrystallized_Summer.BPI_PyriteSet_HelmetCrystallized_Summer_C",
    "/Game/Items/ArmorSets/PyriteSet/Legs/BPI_PyriteSet_Legs.BPI_PyriteSet_Legs_C",
    "/Game/Items/ArmorSets/PyriteSet/Legs/Crystallized/BPI_PyriteSet_LegsCrystalized_Summer.BPI_PyriteSet_LegsCrystalized_Summer_C",
    "/Game/Items/ArmorSets/PyriteSet/Torso/BPI_PyriteSet_Torso.BPI_PyriteSet_Torso_C",
    "/Game/Items/ArmorSets/PyriteSet/Torso/Crystallized/BPI_PyriteSet_TorsoCrystallized_Summer.BPI_PyriteSet_TorsoCrystallized_Summer_C",
    "/Game/Items/ArmorSets/RodentSet/Arms/BPI_RodentSet_Arms.BPI_RodentSet_Arms_C",
    "/Game/Items/ArmorSets/RodentSet/Arms/Crystallized/BPI_RodentSet_ArmsCrystalized_Winter.BPI_RodentSet_ArmsCrystalized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet/Helmet/BPI_RodentSet_Helmet.BPI_RodentSet_Helmet_C",
    "/Game/Items/ArmorSets/RodentSet/Helmet/Crystallized/BPI_RodentSet_HelmetCrystalized_Winter.BPI_RodentSet_HelmetCrystalized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet/Legs/BPI_RodentSet_Legs.BPI_RodentSet_Legs_C",
    "/Game/Items/ArmorSets/RodentSet/Legs/Crystallized/BPI_RodentSet_LegsCrystallized_Winter.BPI_RodentSet_LegsCrystallized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet/Torso/BPI_RodentSet_Torso.BPI_RodentSet_Torso_C",
    "/Game/Items/ArmorSets/RodentSet/Torso/Crystallized/BPI_RodentSet_TorsoCrystallized_Winter.BPI_RodentSet_TorsoCrystallized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet2/Arms/BPI_WhiteRodentSet_Arms.BPI_WhiteRodentSet_Arms_C",
    "/Game/Items/ArmorSets/RodentSet2/Arms/Crystallized/BPI_RodentSet2_Arms.BPI_RodentSet2_Arms_C",
    "/Game/Items/ArmorSets/RodentSet2/Arms/Crystallized/BPI_WhiteRodentSet_ArmsCrystallized_Winter.BPI_WhiteRodentSet_ArmsCrystallized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet2/Helmet/BPI_WhiteRodentSet_Helmet.BPI_WhiteRodentSet_Helmet_C",
    "/Game/Items/ArmorSets/RodentSet2/Helmet/Crystallized/BPI_WhiteRodentSetCrystallized_Helmet_Winter.BPI_WhiteRodentSetCrystallized_Helmet_Winter_C",
    "/Game/Items/ArmorSets/RodentSet2/Legs/BPI_WhiteRodentSet_Legs.BPI_WhiteRodentSet_Legs_C",
    "/Game/Items/ArmorSets/RodentSet2/Legs/Crystallized/BPI_WhiteRodentSet_LegsCrystallized_Winter.BPI_WhiteRodentSet_LegsCrystallized_Winter_C",
    "/Game/Items/ArmorSets/RodentSet2/Torso/BPI_WhiteRodentSet_Torso.BPI_WhiteRodentSet_Torso_C",
    "/Game/Items/ArmorSets/RodentSet2/Torso/Crystallized/BPI_WhiteRodentSet_TorsoCrystallized_Winter.BPI_WhiteRodentSet_TorsoCrystallized_Winter_C",
    "/Game/Items/ArmorSets/RoyalBeeSet2/Arms/BPI_RoyalBeeSet2_Arms.BPI_RoyalBeeSet2_Arms_C",
    "/Game/Items/ArmorSets/RoyalBeeSet2/Helmet/BPI_RoyalBeeSet2_Helmet.BPI_RoyalBeeSet2_Helmet_C",
    "/Game/Items/ArmorSets/RoyalBeeSet2/Legs/BPI_RoyalBeeSet2_Legs.BPI_RoyalBeeSet2_Legs_C",
    "/Game/Items/ArmorSets/RoyalBeeSet2/Torso/BPI_RoyalBeeSet2_Torso.BPI_RoyalBeeSet2_Torso_C",
    "/Game/Items/ArmorSets/RufousMask/BPI_RufousSet_Helmet.BPI_RufousSet_Helmet_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Arms/BPI_ScorpiolaminateSet_Arms.BPI_ScorpiolaminateSet_Arms_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Arms/Crystallized/BPI_ScorpiolaminateSet_ArmsCrystallized_Autumn.BPI_ScorpiolaminateSet_ArmsCrystallized_Autumn_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Helmet/BPI_ScorpiolaminateSet_Helmet.BPI_ScorpiolaminateSet_Helmet_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Helmet/Crystallized/BPI_ScorpiolaminateSet_HelmetCrystallized_Autumn.BPI_ScorpiolaminateSet_HelmetCrystallized_Autumn_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Legs/BPI_ScorpiolaminateSet_Legs.BPI_ScorpiolaminateSet_Legs_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Legs/Crystallized/BPI_ScorpiolaminateSet_LegsCrystallized_Autumn.BPI_ScorpiolaminateSet_LegsCrystallized_Autumn_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Torso/BPI_ScorpiolaminateSet_Torso.BPI_ScorpiolaminateSet_Torso_C",
    "/Game/Items/ArmorSets/ScorpiolaminateSet/Torso/Crystallized/BPI_ScorpiolaminateSet_TorsoCrystallized_Autumn.BPI_ScorpiolaminateSet_TorsoCrystallized_Autumn_C",
    "/Game/Items/ArmorSets/SkadiSet1/Arms/BPI_SkadiSet1_Arms.BPI_SkadiSet1_Arms_C",
    "/Game/Items/ArmorSets/SkadiSet1/Helmet/BPI_SkadiSet1_Helmet.BPI_SkadiSet1_Helmet_C",
    "/Game/Items/ArmorSets/SkadiSet1/Legs/BPI_SkadiSet1_Legs.BPI_SkadiSet1_Legs_C",
    "/Game/Items/ArmorSets/SkadiSet1/Torso/BPI_SkadiSet1_Torso.BPI_SkadiSet1_Torso_C",
    "/Game/Items/ArmorSets/SpiderSet1/Arms/BPI_SpiderSet1_Arms.BPI_SpiderSet1_Arms_C",
    "/Game/Items/ArmorSets/SpiderSet1/Helmet/BPI_SpiderSet1_Helmet.BPI_SpiderSet1_Helmet_C",
    "/Game/Items/ArmorSets/SpiderSet1/Legs/BPI_SpiderSet1_Legs.BPI_SpiderSet1_Legs_C",
    "/Game/Items/ArmorSets/SpiderSet1/Torso/BPI_SpiderSet1_Torso.BPI_SpiderSet1_Torso_C",
    "/Game/Items/ArmorSets/StoneSet1/Arms/BPI_SentinelSet1_Arms.BPI_SentinelSet1_Arms_C",
    "/Game/Items/ArmorSets/StoneSet1/Helmet/BPI_SentinelSet1_Helmet.BPI_SentinelSet1_Helmet_C",
    "/Game/Items/ArmorSets/StoneSet1/Legs/BPI_SentinelSet1_Legs.BPI_SentinelSet1_Legs_C",
    "/Game/Items/ArmorSets/StoneSet1/Torso/BPI_SentinelSet1_Torso.BPI_SentinelSet1_Torso_C",
    "/Game/Items/ArmorSets/TravelerSet/Arms/BPI_TravelerSet_Arms.BPI_TravelerSet_Arms_C",
    "/Game/Items/ArmorSets/TravelerSet/Legs/BPI_TravelerSet_Legs.BPI_TravelerSet_Legs_C",
    "/Game/Items/ArmorSets/TravelerSet/Torso/BPI_TravelerSet_Torso.BPI_TravelerSet_Torso_C",
    "/Game/Items/ArmorSets/VanguardColdSet/Arms/BPI_VanguardCold_Arms.BPI_VanguardCold_Arms_C",
    "/Game/Items/ArmorSets/VanguardColdSet/Legs/BPI_VanguardCold_Legs.BPI_VanguardCold_Legs_C",
    "/Game/Items/ArmorSets/VanguardColdSet/Torso/BPI_VanguardCold_Torso.BPI_VanguardCold_Torso_C",
    "/Game/Items/ArmorSets/VanguardHeatSet/Arms/BPI_VanguardHeat_Arms.BPI_VanguardHeat_Arms_C",
    "/Game/Items/ArmorSets/VanguardHeatSet/Legs/BPI_VanguardHeat_Legs.BPI_VanguardHeat_Legs_C",
    "/Game/Items/ArmorSets/VanguardHeatSet/Torso/BPI_VanguardHeat_Torso.BPI_VanguardHeat_Torso_C",
    "/Game/Items/ArmorSets/WiccanSet1/Arms/BPI_WiccanSet1_Arms.BPI_WiccanSet1_Arms_C",
    "/Game/Items/ArmorSets/WiccanSet1/Helmet/BPI_WiccanSet1_Helmet.BPI_WiccanSet1_Helmet_C",
    "/Game/Items/ArmorSets/WiccanSet1/Legs/BPI_WiccanSet1_Legs.BPI_WiccanSet1_Legs_C",
    "/Game/Items/ArmorSets/WiccanSet1/Torso/BPI_WiccanSet1_Torso.BPI_WiccanSet1_Torso_C",
    "/Game/Items/ArmorSets/WyrdWeaverSet/Arms/BPI_WyrdweaverSet_Arms.BPI_WyrdweaverSet_Arms_C",
    "/Game/Items/ArmorSets/WyrdWeaverSet/Helmet/BPI_WyrdweaverSet_Helmet.BPI_WyrdweaverSet_Helmet_C",
    "/Game/Items/ArmorSets/WyrdWeaverSet/Legs/BPI_WyrdweaverSet_Legs.BPI_WyrdweaverSet_Legs_C",
    "/Game/Items/ArmorSets/WyrdWeaverSet/Torso/BPI_WyrdweaverSet_Torso.BPI_WyrdweaverSet_Torso_C",
    "/Game/Items/Baits/BPI_Bait_Basic.BPI_Bait_Basic_C",
    "/Game/Items/Baits/BPI_Bait_Delicious.BPI_Bait_Delicious_C",
    "/Game/Items/Baits/BPI_Bait_Superb.BPI_Bait_Superb_C",
    "/Game/Items/Baits/BPI_Bait_Tasty.BPI_Bait_Tasty_C",
    "/Game/Items/Baits/Old_Bait/BPI_BlackSpiderBait.BPI_BlackSpiderBait_C",
    "/Game/Items/Baits/Old_Bait/BPI_DamselflyBait.BPI_DamselflyBait_C",
    "/Game/Items/Baits/Old_Bait/BPI_GeckoBait.BPI_GeckoBait_C",
    "/Game/Items/Baits/Old_Bait/BPI_GrasshopperBait.BPI_GrasshopperBait_C",
    "/Game/Items/Baits/Old_Bait/BPI_HornetBait.BPI_HornetBait_C",
    "/Game/Items/Baits/Old_Bait/BPI_LadybugTravelingKit.BPI_LadybugTravelingKit_C",
    "/Game/Items/Baits/Old_Bait/BPI_ScorpionBait.BPI_ScorpionBait_C",
    "/Game/Items/Consumables/AetherinTunnelKey/BPI_AetherinTunnelKey.BPI_AetherinTunnelKey_C",
    "/Game/Items/Consumables/ApotecharyTable/BloodPotion/BPI_Con_BloodPotion.BPI_Con_BloodPotion_C",
    "/Game/Items/Consumables/ApotecharyTable/HealthElixir/BPI_Con_HealthElixir.BPI_Con_HealthElixir_C",
    "/Game/Items/Consumables/ApotecharyTable/HealthElixirGreater/BPI_Con_HealthElixirGreater.BPI_Con_HealthElixirGreater_C",
    "/Game/Items/Consumables/ApotecharyTable/HealthElixirLesser/BPI_Con_HealthElixirLesser.BPI_Con_HealthElixirLesser_C",
    "/Game/Items/Consumables/ApotecharyTable/JesterBrew/BPI_Con_JesterBrew.BPI_Con_JesterBrew_C",
    "/Game/Items/Consumables/ApotecharyTable/LichenElixir/BPI_Con_LichenElixir.BPI_Con_LichenElixir_C",
    "/Game/Items/Consumables/ApotecharyTable/LichenElixirGreater/BPI_Con_LichenElixirGreater.BPI_Con_LichenElixirGreater_C",
    "/Game/Items/Consumables/ApotecharyTable/LichenElixirLesser/BPI_Con_LichenElixirLesser.BPI_Con_LichenElixirLesser_C",
    "/Game/Items/Consumables/ApotecharyTable/PoisonAntidote/BPI_Con_PoisonAntidote.BPI_Con_PoisonAntidote_C",
    "/Game/Items/Consumables/ApotecharyTable/PoisonResistanceBrew/BPI_Con_PoisonResistanceBrew.BPI_Con_PoisonResistanceBrew_C",
    "/Game/Items/Consumables/ApotecharyTable/PoisonResistanceBrewLesser/BPI_Con_PoisonResistanceBrewLesser.BPI_Con_PoisonResistanceBrewLesser_C",
    "/Game/Items/Consumables/ApotecharyTable/RodentBrew/BPI_Con_RodentBrew.BPI_Con_RodentBrew_C",
    "/Game/Items/Consumables/ApotecharyTable/StaminaTonic/BPI_Con_StaminaTonic.BPI_Con_StaminaTonic_C",
    "/Game/Items/Consumables/ApotecharyTable/StaminaTonicGreater/BPI_Con_StaminaTonicGreater.BPI_Con_StaminaTonicGreater_C",
    "/Game/Items/Consumables/ApotecharyTable/StaminaTonicLesser/BPI_Con_StaminaTonicLesser.BPI_Con_StaminaTonicLesser_C",
    "/Game/Items/Consumables/Campfire/AntSkewer/BPI_Con_AntSkewer.BPI_Con_AntSkewer_C",
    "/Game/Items/Consumables/Campfire/BloodSausage/BPI_Con_BloodSausage.BPI_Con_BloodSausage_C",
    "/Game/Items/Consumables/Campfire/GrilledGrasshopperLeg/BPI_Con_GrilledGrasshopperLeg.BPI_Con_GrilledGrasshopperLeg_C",
    "/Game/Items/Consumables/Campfire/LubberRoast/BPI_Con_LubberRoast.BPI_Con_LubberRoast_C",
    "/Game/Items/Consumables/Campfire/MushroomSteak/BPI_Con_MushroomSteak.BPI_Con_MushroomSteak_C",
    "/Game/Items/Consumables/Campfire/PixieOmelette/BPI_Con_PixieOmelette.BPI_Con_PixieOmelette_C",
    "/Game/Items/Consumables/Campfire/RedJerky/BPI_Con_RedJerky.BPI_Con_RedJerky_C",
    "/Game/Items/Consumables/Cauldron/BlackberryJam/BPI_Con_BlackberryJam.BPI_Con_BlackberryJam_C",
    "/Game/Items/Consumables/Cauldron/BloodSoup/BPI_Con_BloodSoup.BPI_Con_BloodSoup_C",
    "/Game/Items/Consumables/Cauldron/BoiledPoisonedMushroom/BPI_Con_BoiledPoisonedMushroom.BPI_Con_BoiledPoisonedMushroom_C",
    "/Game/Items/Consumables/Cauldron/FayChowder/BPI_Con_FayChowder.BPI_Con_FayChowder_C",
    "/Game/Items/Consumables/Cauldron/FireflyBalm/BPI_Con_FireflyBalm.BPI_Con_FireflyBalm_C",
    "/Game/Items/Consumables/Cauldron/ForestDelight/BPI_Con_ForestDelight.BPI_Con_ForestDelight_C",
    "/Game/Items/Consumables/Cauldron/GarlicPudding/BPI_Con_GarlicPudding.BPI_Con_GarlicPudding_C",
    "/Game/Items/Consumables/Cauldron/OffalBroth/BPI_Con_OffalBroth.BPI_Con_OffalBroth_C",
    "/Game/Items/Consumables/Cauldron/ReishiSoup/BPI_Con_ReishiSoup.BPI_Con_ReishiSoup_C",
    "/Game/Items/Consumables/Cauldron/SpiderStew/BPI_Con_SpiderStew.BPI_Con_SpiderStew_C",
    "/Game/Items/Consumables/Cauldron/StrawberryJam/BPI_Con_StrawberryJam.BPI_Con_StrawberryJam_C",
    "/Game/Items/Consumables/Cauldron/WoodlandBroth/BPI_Con_WoodlandBroth.BPI_Con_WoodlandBroth_C",
    "/Game/Items/Consumables/ElixirOfLife/BPI_ElixirOfLife.BPI_ElixirOfLife_C",
    "/Game/Items/Consumables/Halloween/Candy_Corn/BPI_Con_CandyCorn.BPI_Con_CandyCorn_C",
    "/Game/Items/Consumables/Schematic/ArmorSet_Icarus/BPI_Schematic_ArmorSet_Icarus.BPI_Schematic_ArmorSet_Icarus_C",
    "/Game/Items/Consumables/Schematic/ArmorSet_Scorpiolaminate/BPI_Schematic_ArmorSet_Scorpiolaminate.BPI_Schematic_ArmorSet_Scorpiolaminate_C",
    "/Game/Items/Consumables/Schematic/Cosmetic_Flowers/BPI_Schematic_Cosmetic_Flowers.BPI_Schematic_Cosmetic_Flowers_C",
    "/Game/Items/Consumables/Schematic/Cosmetic_Lights/BPI_Schematic_Cosmetic_Trophies.BPI_Schematic_Cosmetic_Trophies_C",
    "/Game/Items/Consumables/Schematic/Cosmetic_Trophies/BPI_Schematic_Cosmetic_Lights.BPI_Schematic_Cosmetic_Lights_C",
    "/Game/Items/Consumables/Schematic/Cosmetic_Vines/BPI_Schematic_Cosmetic_Vines.BPI_Schematic_Cosmetic_Vines_C",
    "/Game/Items/Consumables/Schematic/Gear_IcarusWings/BPI_Schematic_Gear_IcarusWings.BPI_Schematic_Gear_IcarusWings_C",
    "/Game/Items/Consumables/Schematic/MetalTier/BPI_Schematic_MetalTier.BPI_Schematic_MetalTier_C",
    "/Game/Items/Consumables/Schematic/Rugs/BPI_Schematic_Rugs.BPI_Schematic_Rugs_C",
    "/Game/Items/Consumables/Schematic/ScorpionBait/BPI_Schematic_ScorpionBait.BPI_Schematic_ScorpionBait_C",
    "/Game/Items/Consumables/Schematic/TelsonHammer/BPI_Schematic_TelsonHammer.BPI_Schematic_TelsonHammer_C",
    "/Game/Items/Consumables/StoneOven/BlackberryCake/BPI_Con_BlackberryCake.BPI_Con_BlackberryCake_C",
    "/Game/Items/Consumables/StoneOven/CaramelizedAntHead/BPI_Con_CaramelizedAntHead.BPI_Con_CaramelizedAntHead_C",
    "/Game/Items/Consumables/StoneOven/CaramelizedBeeHead/BPI_Con_CaramelizedBeeHead.BPI_Con_CaramelizedBeeHead_C",
    "/Game/Items/Consumables/StoneOven/CaramelizedSpiderHead/BPI_Con_CaramelizedSpiderHead.BPI_Con_CaramelizedSpiderHead_C",
    "/Game/Items/Consumables/StoneOven/Caramelized_MantisHead/BPI_Con_CaramelizedMantisHead.BPI_Con_CaramelizedMantisHead_C",
    "/Game/Items/Consumables/StoneOven/HerptileRoulade/BPI_Con_HerptileRoulade.BPI_Con_HerptileRoulade_C",
    "/Game/Items/Consumables/StoneOven/HoneyBiscuits/BPI_Con_HoneyBiscuits.BPI_Con_HoneyBiscuits_C",
    "/Game/Items/Consumables/StoneOven/Rodent_Dumpling/BPI_Con_RodentDumpling.BPI_Con_RodentDumpling_C",
    "/Game/Items/Consumables/StoneOven/SeedPie/BPI_Con_SeedPie.BPI_Con_SeedPie_C",
    "/Game/Items/Consumables/StoneOven/SmallfolkCasserole/BPI_Con_SmallfolkCasserole.BPI_Con_SmallfolkCasserole_C",
    "/Game/Items/Consumables/StoneOven/StrawberryCake/BPI_Con_StrawberryCake.BPI_Con_StrawberryCake_C",
    "/Game/Items/Consumables/Uncooked/BeetleHeart/BPI_BeetleHeart.BPI_BeetleHeart_C",
    "/Game/Items/Consumables/Uncooked/Blackberry/BPI_Blackberry.BPI_Blackberry_C",
    "/Game/Items/Consumables/Uncooked/BugLymph/BPI_BugLymph.BPI_BugLymph_C",
    "/Game/Items/Consumables/Uncooked/ForestStrawberry/BPI_ForestStrawberry.BPI_ForestStrawberry_C",
    "/Game/Items/Consumables/Uncooked/HoneyCrumble/BPI_HoneyCrumble.BPI_HoneyCrumble_C",
    "/Game/Items/Consumables/Uncooked/InsectEgg/BPI_InsectEgg.BPI_InsectEgg_C",
    "/Game/Items/Consumables/Uncooked/Lichen/BPI_Lichen.BPI_Lichen_C",
    "/Game/Items/Consumables/Uncooked/MushroomEdible/BPI_MushroomEdible.BPI_MushroomEdible_C",
    "/Game/Items/Consumables/Uncooked/MushroomPoisonous/BPI_MushroomPoisonous.BPI_MushroomPoisonous_C",
    "/Game/Items/Consumables/Uncooked/ReishiMushroom/BPI_ReishiMushroom.BPI_ReishiMushroom_C",
    "/Game/Items/Consumables/Uncooked/RoachMeat/BPI_RoachMeat.BPI_RoachMeat_C",
    "/Game/Items/Consumables/Uncooked/SpiderEye/BPI_SpiderEye.BPI_SpiderEye_C",
    "/Game/Items/Consumables/Uncooked/ToadFlesh/BPI_ToadFlesh.BPI_ToadFlesh_C",
    "/Game/Items/Consumables/Workbench/ClayPatch/BPI_Con_ClayPatch.BPI_Con_ClayPatch_C",
    "/Game/Items/Consumables/Workbench/DroneBandage/BPI_Con_DroneBandage.BPI_Con_DroneBandage_C",
    "/Game/Items/Consumables/Workbench/RepairKit/BPI_Con_RepairKit.BPI_Con_RepairKit_C",
    "/Game/Items/Consumables/Workbench/SimpleBandage/BPI_Con_SimpleBandage.BPI_Con_SimpleBandage_C",
    "/Game/Items/Consumables/WyrdweaverTable/WyrdElixir_Greater/BPI_Con_WyrdElixir_Greater.BPI_Con_WyrdElixir_Greater_C",
    "/Game/Items/Consumables/WyrdweaverTable/WyrdElixir_Lesser/BPI_Con_WyrdElixir_Lesser.BPI_Con_WyrdElixir_Lesser_C",
    "/Game/Items/Deployable/Defensive/Bones/BPI_FloorSpikes_BoneBlades.BPI_FloorSpikes_BoneBlades_C",
    "/Game/Items/Deployable/Defensive/Bones/BPI_SpikeWall_X_BoneBlades.BPI_SpikeWall_X_BoneBlades_C",
    "/Game/Items/Deployable/Defensive/Cobwebs/BPI_CobWebWall_X_01.BPI_CobWebWall_X_01_C",
    "/Game/Items/Deployable/Defensive/Cobwebs/BPI_FloorSpikes_Cobwebs.BPI_FloorSpikes_Cobwebs_C",
    "/Game/Items/Deployable/Defensive/Honey/BPI_FloorSpikes_HoneyPuddle.BPI_FloorSpikes_HoneyPuddle_C",
    "/Game/Items/Deployable/Defensive/Metal/BPI_FloorSpikes_Metal.BPI_FloorSpikes_Metal_C",
    "/Game/Items/Deployable/Defensive/Metal/BPI_SpikeWall_X_Metal.BPI_SpikeWall_X_Metal_C",
    "/Game/Items/Deployable/Defensive/Stingers/BPI_FloorSpikes_Stingers.BPI_FloorSpikes_Stingers_C",
    "/Game/Items/Deployable/Defensive/Stingers/BPI_SpikeWall_X_RazorWireMandible.BPI_SpikeWall_X_RazorWireMandible_C",
    "/Game/Items/Deployable/Defensive/Wood/BPI_FloorSpikes_Wood.BPI_FloorSpikes_Wood_C",
    "/Game/Items/Deployable/Defensive/Wood/BPI_SpikeWall_X_Wood.BPI_SpikeWall_X_Wood_C",
    "/Game/Items/Deployable/Landmine/BPI_Landmine_Firesand.BPI_Landmine_Firesand_C",
    "/Game/Items/Deployable/Landmine/BPI_Landmine_Stink.BPI_Landmine_Stink_C",
    "/Game/Items/Deployable/Resonator/BPI_Resonator.BPI_Resonator_C",
    "/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Advanced.BPI_TamingTrap_Advanced_C",
    "/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Basic.BPI_TamingTrap_Basic_C",
    "/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Improved.BPI_TamingTrap_Improved_C",
    "/Game/Items/Deployable/TamingTraps/BPI_TamingTrap_Supreme.BPI_TamingTrap_Supreme_C",
    "/Game/Items/Gear/Wings/DrustanaWings1/BPI_DrustanaWings1.BPI_DrustanaWings1_C",
    "/Game/Items/Gear/Wings/Eadricarus/BPI_EadricusGlidingWings.BPI_EadricusGlidingWings_C",
    "/Game/Items/Gear/Wings/Icarus/BPI_IcarusGlidingWings.BPI_IcarusGlidingWings_C",
    "/Game/Items/Gear/Wings/Sapphire/BPI_SapphireGlidingWings.BPI_SapphireGlidingWings_C",
    "/Game/Items/Gear/Wings/Simple/BPI_SimpleGlidingWings.BPI_SimpleGlidingWings_C",
    "/Game/Items/Gear/Wings/SkadiWings1/BPI_SkadiWings1.BPI_SkadiWings1_C",
    "/Game/Items/Orb/BPI_WyrdOrb.BPI_WyrdOrb_C",
    "/Game/Items/Other/BPI_AncientCloverSeal.BPI_AncientCloverSeal_C",
    "/Game/Items/Other/BPI_CloverLeafJewel_Blue.BPI_CloverLeafJewel_Blue_C",
    "/Game/Items/Other/BPI_CloverLeafJewel_Green.BPI_CloverLeafJewel_Green_C",
    "/Game/Items/Other/BPI_CloverLeafJewel_Red.BPI_CloverLeafJewel_Red_C",
    "/Game/Items/Other/BPI_CloverLeafJewel_Yellow.BPI_CloverLeafJewel_Yellow_C",
    "/Game/Items/Other/BPI_Coin.BPI_Coin_C",
    "/Game/Items/Other/BPI_ContributionPoint.BPI_ContributionPoint_C",
    "/Game/Items/Other/BPI_HealingPotionRecipe_TopHalf.BPI_HealingPotionRecipe_TopHalf_C",
    "/Game/Items/Other/BPI_OldTongueTome.BPI_OldTongueTome_C",
    "/Game/Items/Other/Golfball/BPI_GolfBall.BPI_GolfBall_C",
    "/Game/Items/Other/SummoningPebble/BPI_SummoningPebble.BPI_SummoningPebble_C",
    "/Game/Items/Projectiles/FireArrow/BPI_FireArrow.BPI_FireArrow_C",
    "/Game/Items/Projectiles/FlintArrow/BPI_FlintArrow.BPI_FlintArrow_C",
    "/Game/Items/Projectiles/Hook/BPI_Hook.BPI_Hook_C",
    "/Game/Items/Projectiles/IronAmmo/BPI_IronAmmo.BPI_IronAmmo_C",
    "/Game/Items/Projectiles/LongArrow/BPI_LongArrow.BPI_LongArrow_C",
    "/Game/Items/Projectiles/PoisonArrow/BPI_PoisonArrow.BPI_PoisonArrow_C",
    "/Game/Items/Projectiles/PoisonDart/BPI_PoisonDart.BPI_PoisonDart_C",
    "/Game/Items/Projectiles/PyriteArrow/BPI_PyriteArrow.BPI_PyriteArrow_C",
    "/Game/Items/Projectiles/UrticatingDart/BPI_UrticatingDart.BPI_UrticatingDart_C",
    "/Game/Items/Projectiles/WoodArrow/BPI_WoodArrow.BPI_WoodArrow_C",
    "/Game/Items/RangedWeapons/Blowgun/BPI_Blowgun.BPI_Blowgun_C",
    "/Game/Items/RangedWeapons/Bow/ChitinBow/BPI_ChitinBow.BPI_ChitinBow_C",
    "/Game/Items/RangedWeapons/Bow/CompositeBow/BPI_CompositeBow.BPI_CompositeBow_C",
    "/Game/Items/RangedWeapons/Bow/RecurveBow/BPI_RecurveBow.BPI_RecurveBow_C",
    "/Game/Items/RangedWeapons/Bow/SimpleBow/BPI_SimpleBow.BPI_SimpleBow_C",
    "/Game/Items/RangedWeapons/Bow/YuletideRecurveBow/BPI_YuletideRecurveBow.BPI_YuletideRecurveBow_C",
    "/Game/Items/RangedWeapons/Firearms/HandCannon/BPI_HandCannon.BPI_HandCannon_C",
    "/Game/Items/RangedWeapons/Firearms/Musket/BPI_Musket.BPI_Musket_C",
    "/Game/Items/RangedWeapons/Grenade/Firesand/BPI_FiresandGrenade.BPI_FiresandGrenade_C",
    "/Game/Items/RangedWeapons/Grenade/StinkBomb/BPI_StinkBomb.BPI_StinkBomb_C",
    "/Game/Items/Resources/BPI_Acorn.BPI_Acorn_C",
    "/Game/Items/Resources/BPI_AlbinoSpiderEye.BPI_AlbinoSpiderEye_C",
    "/Game/Items/Resources/BPI_AmphibianHide.BPI_AmphibianHide_C",
    "/Game/Items/Resources/BPI_AmphibianLeather.BPI_AmphibianLeather_C",
    "/Game/Items/Resources/BPI_AntHead.BPI_AntHead_C",
    "/Game/Items/Resources/BPI_AntMandible.BPI_AntMandible_C",
    "/Game/Items/Resources/BPI_Bark.BPI_Bark_C",
    "/Game/Items/Resources/BPI_BeeHead.BPI_BeeHead_C",
    "/Game/Items/Resources/BPI_BloodDrop.BPI_BloodDrop_C",
    "/Game/Items/Resources/BPI_BlueTitEgg.BPI_BlueTitEgg_C",
    "/Game/Items/Resources/BPI_BoneFragments.BPI_BoneFragments_C",
    "/Game/Items/Resources/BPI_Bones.BPI_Bones_C",
    "/Game/Items/Resources/BPI_Bottlecap.BPI_Bottlecap_C",
    "/Game/Items/Resources/BPI_Charcoal.BPI_Charcoal_C",
    "/Game/Items/Resources/BPI_Chitin.BPI_Chitin_C",
    "/Game/Items/Resources/BPI_Clay.BPI_Clay_C",
    "/Game/Items/Resources/BPI_ClayMortar.BPI_ClayMortar_C",
    "/Game/Items/Resources/BPI_ColonySpiderAbdomen.BPI_ColonySpiderAbdomen_C",
    "/Game/Items/Resources/BPI_CrystalByproduct.BPI_CrystalByproduct_C",
    "/Game/Items/Resources/BPI_Ectoplasm.BPI_Ectoplasm_C",
    "/Game/Items/Resources/BPI_Feather.BPI_Feather_C",
    "/Game/Items/Resources/BPI_Fiber.BPI_Fiber_C",
    "/Game/Items/Resources/BPI_FiberString.BPI_FiberString_C",
    "/Game/Items/Resources/BPI_FireflyJuice.BPI_FireflyJuice_C",
    "/Game/Items/Resources/BPI_Flint.BPI_Flint_C",
    "/Game/Items/Resources/BPI_Flour.BPI_Flour_C",
    "/Game/Items/Resources/BPI_GarlicLeaf.BPI_GarlicLeaf_C",
    "/Game/Items/Resources/BPI_GoldBullion.BPI_GoldBullion_C",
    "/Game/Items/Resources/BPI_GoldScrap.BPI_GoldScrap_C",
    "/Game/Items/Resources/BPI_GrasshopperLeg.BPI_GrasshopperLeg_C",
    "/Game/Items/Resources/BPI_Gunpowder.BPI_Gunpowder_C",
    "/Game/Items/Resources/BPI_InsectFat.BPI_InsectFat_C",
    "/Game/Items/Resources/BPI_InsectSting.BPI_InsectSting_C",
    "/Game/Items/Resources/BPI_InsectWings.BPI_InsectWings_C",
    "/Game/Items/Resources/BPI_IronIngot.BPI_IronIngot_C",
    "/Game/Items/Resources/BPI_Ironwood.BPI_Ironwood_C",
    "/Game/Items/Resources/BPI_KingStagPincer.BPI_KingStagPincer_C",
    "/Game/Items/Resources/BPI_LeafBlades.BPI_LeafBlades_C",
    "/Game/Items/Resources/BPI_LichenPulp.BPI_LichenPulp_C",
    "/Game/Items/Resources/BPI_LizardClaw.BPI_LizardClaw_C",
    "/Game/Items/Resources/BPI_LubberFemur.BPI_LubberFemur_C",
    "/Game/Items/Resources/BPI_MantisHead.BPI_MantisHead_C",
    "/Game/Items/Resources/BPI_MetalPiece.BPI_MetalPiece_C",
    "/Game/Items/Resources/BPI_MouseFur.BPI_MouseFur_C",
    "/Game/Items/Resources/BPI_MouseFurWhite.BPI_MouseFurWhite_C",
    "/Game/Items/Resources/BPI_MouseHide.BPI_MouseHide_C",
    "/Game/Items/Resources/BPI_MushyCompound.BPI_MushyCompound_C",
    "/Game/Items/Resources/BPI_Nectar.BPI_Nectar_C",
    "/Game/Items/Resources/BPI_Petal.BPI_Petal_C",
    "/Game/Items/Resources/BPI_PoisonGland.BPI_PoisonGland_C",
    "/Game/Items/Resources/BPI_Pyrite.BPI_Pyrite_C",
    "/Game/Items/Resources/BPI_RefinedChitin.BPI_RefinedChitin_C",
    "/Game/Items/Resources/BPI_RefinedSaltpeter.BPI_RefinedSaltpeter_C",
    "/Game/Items/Resources/BPI_RefinedSulphur.BPI_RefinedSulphur_C",
    "/Game/Items/Resources/BPI_RefinedWood.BPI_RefinedWood_C",
    "/Game/Items/Resources/BPI_ReishiLeather.BPI_ReishiLeather_C",
    "/Game/Items/Resources/BPI_Resin.BPI_Resin_C",
    "/Game/Items/Resources/BPI_RhinoSplitHorn.BPI_RhinoSplitHorn_C",
    "/Game/Items/Resources/BPI_SaltPeter.BPI_SaltPeter_C",
    "/Game/Items/Resources/BPI_SapphireWings.BPI_SapphireWings_C",
    "/Game/Items/Resources/BPI_ScorpionChitin.BPI_ScorpionChitin_C",
    "/Game/Items/Resources/BPI_ScorpionTelson.BPI_ScorpionTelson_C",
    "/Game/Items/Resources/BPI_Screw.BPI_Screw_C",
    "/Game/Items/Resources/BPI_SeedOil.BPI_SeedOil_C",
    "/Game/Items/Resources/BPI_Seeds.BPI_Seeds_C",
    "/Game/Items/Resources/BPI_SerratedChitin.BPI_SerratedChitin_C",
    "/Game/Items/Resources/BPI_Seta.BPI_Seta_C",
    "/Game/Items/Resources/BPI_Silk.BPI_Silk_C",
    "/Game/Items/Resources/BPI_SilkThread.BPI_SilkThread_C",
    "/Game/Items/Resources/BPI_SnakeFang.BPI_SnakeFang_C",
    "/Game/Items/Resources/BPI_SnakeLeather.BPI_SnakeLeather_C",
    "/Game/Items/Resources/BPI_SnakeSkin.BPI_SnakeSkin_C",
    "/Game/Items/Resources/BPI_SorrelLeaf.BPI_SorrelLeaf_C",
    "/Game/Items/Resources/BPI_SpiderHead.BPI_SpiderHead_C",
    "/Game/Items/Resources/BPI_SpiderMatriarchFang.BPI_SpiderMatriarchFang_C",
    "/Game/Items/Resources/BPI_StinkGland.BPI_StinkGland_C",
    "/Game/Items/Resources/BPI_Stone.BPI_Stone_C",
    "/Game/Items/Resources/BPI_StoneBrick.BPI_StoneBrick_C",
    "/Game/Items/Resources/BPI_Sulphur.BPI_Sulphur_C",
    "/Game/Items/Resources/BPI_TextilePatch.BPI_TextilePatch_C",
    "/Game/Items/Resources/BPI_TibialSpine.BPI_TibialSpine_C",
    "/Game/Items/Resources/BPI_UrticatingHair.BPI_UrticatingHair_C",
    "/Game/Items/Resources/BPI_WaspQueenHead.BPI_WaspQueenHead_C",
    "/Game/Items/Resources/BPI_Wood.BPI_Wood_C",
    "/Game/Items/Resources/Banners/BPI_DrustanaBanner1.BPI_DrustanaBanner1_C",
    "/Game/Items/Resources/Banners/BPI_DrustanaBanner2.BPI_DrustanaBanner2_C",
    "/Game/Items/Resources/Banners/BPI_LisandraBanner1.BPI_LisandraBanner1_C",
    "/Game/Items/Resources/Banners/BPI_LisandraBanner2.BPI_LisandraBanner2_C",
    "/Game/Items/Resources/Banners/BPI_MirmekBanner1.BPI_MirmekBanner1_C",
    "/Game/Items/Resources/Banners/BPI_MirmekBanner2.BPI_MirmekBanner2_C",
    "/Game/Items/Resources/Banners/BPI_SkadiBanner1.BPI_SkadiBanner1_C",
    "/Game/Items/Resources/Banners/BPI_SkadiBanner2.BPI_SkadiBanner2_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Bishop_Black.BPI_CP_Bishop_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Bishop_White.BPI_CP_Bishop_White_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_King_Black.BPI_CP_King_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_King_White.BPI_CP_King_White_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Knight_Black.BPI_CP_Knight_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Knight_White.BPI_CP_Knight_White_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Pawn_Black.BPI_CP_Pawn_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Pawn_White.BPI_CP_Pawn_White_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Queen_Black.BPI_CP_Queen_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Queen_White.BPI_CP_Queen_White_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Rook_Black.BPI_CP_Rook_Black_C",
    "/Game/Items/Resources/ChessPieces/BPI_CP_Rook_White.BPI_CP_Rook_White_C",
    "/Game/Items/Resources/CrystalShards/BPI_CrystalShard_Autumn.BPI_CrystalShard_Autumn_C",
    "/Game/Items/Resources/CrystalShards/BPI_CrystalShard_Spring.BPI_CrystalShard_Spring_C",
    "/Game/Items/Resources/CrystalShards/BPI_CrystalShard_Summer.BPI_CrystalShard_Summer_C",
    "/Game/Items/Resources/CrystalShards/BPI_CrystalShard_Winter.BPI_CrystalShard_Winter_C",
    "/Game/Items/Resources/Eggs/Bee/BPI_EggBee.BPI_EggBee_C",
    "/Game/Items/Resources/Eggs/BeeDrone/BPI_EggBeeDrone.BPI_EggBeeDrone_C",
    "/Game/Items/Resources/Eggs/BlackAnt_Warrior/BPI_EggBlackAnt_Warrior.BPI_EggBlackAnt_Warrior_C",
    "/Game/Items/Resources/Eggs/BlackAnt_Worker/BPI_EggBlackAnt_Worker.BPI_EggBlackAnt_Worker_C",
    "/Game/Items/Resources/Eggs/BlackWidow/BPI_EggBlackWidow.BPI_EggBlackWidow_C",
    "/Game/Items/Resources/Eggs/BullAnt/BPI_EggBullAnt.BPI_EggBullAnt_C",
    "/Game/Items/Resources/Eggs/Cockroach/BPI_EggCockroach.BPI_EggCockroach_C",
    "/Game/Items/Resources/Eggs/ColonySpider/BPI_EggColonySpider.BPI_EggColonySpider_C",
    "/Game/Items/Resources/Eggs/DawnAnt/BPI_EggDawnAnt.BPI_EggDawnAnt_C",
    "/Game/Items/Resources/Eggs/Dragonfly/BPI_EggDragonfly.BPI_EggDragonfly_C",
    "/Game/Items/Resources/Eggs/Dragonfly_Nocturnal/BPI_EggDragonfly_Nocturnal.BPI_EggDragonfly_Nocturnal_C",
    "/Game/Items/Resources/Eggs/Fly/BPI_EggFly.BPI_EggFly_C",
    "/Game/Items/Resources/Eggs/Gecko/BPI_EggGecko.BPI_EggGecko_C",
    "/Game/Items/Resources/Eggs/Grasshopper/BPI_EggGrasshopper.BPI_EggGrasshopper_C",
    "/Game/Items/Resources/Eggs/Grasshopper_Nocturnal/BPI_EggGrasshopperNocturnal.BPI_EggGrasshopperNocturnal_C",
    "/Game/Items/Resources/Eggs/GreenBeetle/BPI_EggGreenBeetle.BPI_EggGreenBeetle_C",
    "/Game/Items/Resources/Eggs/HornedBeetle/BPI_EggHornedBeetle.BPI_EggHornedBeetle_C",
    "/Game/Items/Resources/Eggs/Hornet/BPI_EggHornet.BPI_EggHornet_C",
    "/Game/Items/Resources/Eggs/JumpingSpider/BPI_EggJumpingSpider.BPI_EggJumpingSpider_C",
    "/Game/Items/Resources/Eggs/Ladybug_Nocturnal/BPI_EggLadybugNocturnal.BPI_EggLadybugNocturnal_C",
    "/Game/Items/Resources/Eggs/Lizard/BPI_EggLizard.BPI_EggLizard_C",
    "/Game/Items/Resources/Eggs/Lubber/BPI_EggLubber.BPI_EggLubber_C",
    "/Game/Items/Resources/Eggs/Mantis/BPI_EggMantis.BPI_EggMantis_C",
    "/Game/Items/Resources/Eggs/Mosquito/BPI_EggMosquito.BPI_EggMosquito_C",
    "/Game/Items/Resources/Eggs/Mouse/BPI_EggMouseInfant.BPI_EggMouseInfant_C",
    "/Game/Items/Resources/Eggs/Sawyer/BPI_EggSawyer.BPI_EggSawyer_C",
    "/Game/Items/Resources/Eggs/Scorpion/BPI_EggScorpion.BPI_EggScorpion_C",
    "/Game/Items/Resources/Eggs/Snake/BPI_EggSnake.BPI_EggSnake_C",
    "/Game/Items/Resources/Eggs/Spider_Nocturnal/BPI_EggSpider_Nocturnal.BPI_EggSpider_Nocturnal_C",
    "/Game/Items/Resources/Eggs/StagBeetle/BPI_EggStagBeetle.BPI_EggStagBeetle_C",
    "/Game/Items/Resources/Eggs/Stinkbug/BPI_EggStinkbug.BPI_EggStinkbug_C",
    "/Game/Items/Resources/Eggs/Tarantula/BPI_EggTarantula.BPI_EggTarantula_C",
    "/Game/Items/Resources/Eggs/TarantulaHawkWasp/BPI_EggTarantulaHawkWasp.BPI_EggTarantulaHawkWasp_C",
    "/Game/Items/Resources/Eggs/Wasp/BPI_EggWasp.BPI_EggWasp_C",
    "/Game/Items/Resources/Eggs/Waterbug/BPI_EggWaterbug.BPI_EggWaterbug_C",
    "/Game/Items/Resources/Eggs/WolfSpider/BPI_EggWolfSpider.BPI_EggWolfSpider_C",
    "/Game/Items/Resources/ToyCubes/BPI_TC_Blue.BPI_TC_Blue_C",
    "/Game/Items/Resources/ToyCubes/BPI_TC_Green.BPI_TC_Green_C",
    "/Game/Items/Resources/ToyCubes/BPI_TC_Orange.BPI_TC_Orange_C",
    "/Game/Items/Resources/ToyCubes/BPI_TC_Red.BPI_TC_Red_C",
    "/Game/Items/Resources/ToyCubes/BPI_TC_Yellow.BPI_TC_Yellow_C",
    "/Game/Items/Resources/ToySoldiers/BPI_TS_01.BPI_TS_01_C",
    "/Game/Items/Resources/ToySoldiers/BPI_TS_02.BPI_TS_02_C",
    "/Game/Items/Resources/ToySoldiers/BPI_TS_03.BPI_TS_03_C",
    "/Game/Items/Resources/ToySoldiers/BPI_TS_04.BPI_TS_04_C",
    "/Game/Items/Resources/ToySoldiers/BPI_TS_05.BPI_TS_05_C",
    "/Game/Items/Staffs/Basic/BPI_Staff_Basic.BPI_Staff_Basic_C",
    "/Game/Items/Staffs/Basic/Summer/BPI_Staff_Basic_Summer.BPI_Staff_Basic_Summer_C",
    "/Game/Items/Staffs/Wyrdweaver/BPI_Staff_Wyrdweaver.BPI_Staff_Wyrdweaver_C",
    "/Game/Items/Tools/BuildersHammer/BPI_BuildersHammer.BPI_BuildersHammer_C",
    "/Game/Items/Tools/CreatureWhistle/BPI_CreatureWhistle.BPI_CreatureWhistle_C",
    "/Game/Items/Tools/CrystalTorches/Autumn/BPI_CrystalTorch_Autumn.BPI_CrystalTorch_Autumn_C",
    "/Game/Items/Tools/CrystalTorches/Spring/BPI_CrystalTorch_Spring.BPI_CrystalTorch_Spring_C",
    "/Game/Items/Tools/CrystalTorches/Summer/BPI_CrystalTorch_Summer.BPI_CrystalTorch_Summer_C",
    "/Game/Items/Tools/CrystalTorches/Winter/BPI_CrystalTorch_Winter.BPI_CrystalTorch_Winter_C",
    "/Game/Items/Tools/FireflyTorch/BPI_FireflyTorch.BPI_FireflyTorch_C",
    "/Game/Items/Tools/FlintHatchet/BPI_FlintHatchet.BPI_FlintHatchet_C",
    "/Game/Items/Tools/FlintPickaxe/BPI_FlintPickaxe.BPI_FlintPickaxe_C",
    "/Game/Items/Tools/GrapplingHook/BPI_GrapplingHook.BPI_GrapplingHook_C",
    "/Game/Items/Tools/IronPickaxe/BPI_IronPickAxe.BPI_IronPickAxe_C",
    "/Game/Items/Tools/MandibularPickAxe/BPI_MandibularPickAxe.BPI_MandibularPickAxe_C",
    "/Game/Items/Tools/PaintBrush/BPI_PaintBrush.BPI_PaintBrush_C",
    "/Game/Items/Tools/PyriteHatchet/BPI_PyriteHatchet.BPI_PyriteHatchet_C",
    "/Game/Items/Tools/PyritePickaxe/BPI_PyritePickaxe.BPI_PyritePickaxe_C",
    "/Game/Items/Tools/RevivalTool/BPI_RevivalTool.BPI_RevivalTool_C",
    "/Game/Items/Tools/RevivalToolGuild/BPI_RevivalToolGuild.BPI_RevivalToolGuild_C",
    "/Game/Items/Tools/ScrapPickaxe/BPI_SpikePickaxe.BPI_SpikePickaxe_C",
    "/Game/Items/Tools/Shears/BPI_Shears.BPI_Shears_C",
    "/Game/Items/Tools/StoneHatchet/BPI_StoneHatchet.BPI_StoneHatchet_C",
    "/Game/Items/Tools/WoodHatchet/BPI_WoodHatchet.BPI_WoodHatchet_C",
    "/Game/Items/Weapons/Axes/ChitinAxe/BPI_ChitinAxe.BPI_ChitinAxe_C",
    "/Game/Items/Weapons/Axes/MetalAxe/BPI_MetalAxe.BPI_MetalAxe_C",
    "/Game/Items/Weapons/Club/Bone_Club/BPI_BoneMace.BPI_BoneMace_C",
    "/Game/Items/Weapons/Club/LubberMace/BPI_LubberMace.BPI_LubberMace_C",
    "/Game/Items/Weapons/Club/Torch/BPI_Torch.BPI_Torch_C",
    "/Game/Items/Weapons/Club/WoodClub/BPI_WoodClub.BPI_WoodClub_C",
    "/Game/Items/Weapons/Hammers/MetalHammer/BPI_MetalHammer.BPI_MetalHammer_C",
    "/Game/Items/Weapons/Hammers/Morningstar/BPI_Morningstar.BPI_Morningstar_C",
    "/Game/Items/Weapons/Hammers/PoisonedMace/BPI_PoisonedMace.BPI_PoisonedMace_C",
    "/Game/Items/Weapons/Hammers/PyriteHammer/BPI_PyriteHammer.BPI_PyriteHammer_C",
    "/Game/Items/Weapons/Hammers/Stonehammer/BPI_StoneHammer.BPI_StoneHammer_C",
    "/Game/Items/Weapons/Hammers/YuletideMetalHammer/BPI_YuletideMetalHammer.BPI_YuletideMetalHammer_C",
    "/Game/Items/Weapons/Sabres/GrasshopperScythe/BPI_GrasshopperScythe.BPI_GrasshopperScythe_C",
    "/Game/Items/Weapons/Sabres/LisandraWeapon1/BPI_LisandraWeapon1.BPI_LisandraWeapon1_C",
    "/Game/Items/Weapons/Sabres/MetalScythe/BPI_MetalScythe.BPI_MetalScythe_C",
    "/Game/Items/Weapons/Spears/ChitinSpear/BPI_ChitinSpear.BPI_ChitinSpear_C",
    "/Game/Items/Weapons/Spears/FlintSpear/BPI_FlintSpear.BPI_FlintSpear_C",
    "/Game/Items/Weapons/Spears/RodentSpear/BPI_RodentSpear.BPI_RodentSpear_C",
    "/Game/Items/Weapons/Spears/StingerLance/BPI_StingerLance.BPI_StingerLance_C",
    "/Game/Items/Weapons/Spears/StoneSpear/BPI_StoneSpear.BPI_StoneSpear_C",
    "/Game/Items/Weapons/Swords/FangSabre/BPI_FangSabre.BPI_FangSabre_C",
    "/Game/Items/Weapons/Swords/FlintSword/BPI_FlintSword.BPI_FlintSword_C",
    "/Game/Items/Weapons/Swords/MantisSabre/BPI_MantisSabre.BPI_MantisSabre_C",
    "/Game/Items/Weapons/Swords/MetalSword/BPI_MetalSword.BPI_MetalSword_C",
    "/Game/Items/Weapons/Swords/SharpenedWood/BPI_SharpenedWood.BPI_SharpenedWood_C",
    "/Game/Items/Weapons/Swords/YuletideMetalSword/BPI_YuletideMetalSword.BPI_YuletideMetalSword_C",
    "/Game/Items/Weapons/Swords/YuletideWoodSword/BPI_YuletideSharpenedWood.BPI_YuletideSharpenedWood_C",
    "/Game/Items/Weapons/TwoHandedAxes/AntGreataxe/BPI_MyrmekWeapon1.BPI_MyrmekWeapon1_C",
    "/Game/Items/Weapons/TwoHandedAxes/PyriteGreataxe/BPI_PyriteGreataxe.BPI_PyriteGreataxe_C",
    "/Game/Items/Weapons/TwoHandedHammers/TelsonHammer/BPI_TelsonHammer.BPI_TelsonHammer_C",
    "/Game/Items/Weapons/TwoHandedSwords/ChampionGreatsword/BPI_ChampionGreatsword.BPI_ChampionGreatsword_C",
    "/Game/Items/Weapons/TwoHandedSwords/PyriteGreatsword/BPI_PyriteGreatsword.BPI_PyriteGreatsword_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Bonniedel.BPI_Charm_Bonniedel_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Drustana.BPI_Charm_Drustana_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Elder.BPI_Charm_Elder_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Herne.BPI_Charm_Herne_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Lisandra.BPI_Charm_Lisandra_C",
    "/Game/Items/Yuletide/Charms/BPI_Charm_Myrmek.BPI_Charm_Myrmek_C",
)

# Every item the game's own data files describe is offered too.
KNOWN_ITEMS = tuple(dict.fromkeys(KNOWN_ITEMS + tuple(ITEM_INFO)))

# Everything else the running game has reported that isn't in the list above: eggs
# being incubated, internal base classes, test items and a few odd names. Real names,
# but several are not meant to be held in an inventory (see item_internal).
EXTRA_ITEMS = (
    "/Game/Items/ArmorSets/Common/BPI_BaseClothing_HelmetWithHead.BPI_BaseClothing_HelmetWithHead_C",
    "/Game/Items/Consumables/Uncooked/CupLichen/BPI_CupLichen_pick-up.BPI_CupLichen_pick-up_C",
    "/Game/Items/Deployable/BPI_Deployable_Base.BPI_Deployable_Base_C",
    "/Game/Items/Deployable/DeployableTest/BPI_DeployableTest.BPI_DeployableTest_C",
    "/Game/Items/Gear/Wings/BPI_WingsBase.BPI_WingsBase_C",
    "/Game/Items/IncubatedEggs/BPI_IncubatedEgg_Base.BPI_IncubatedEgg_Base_C",
    "/Game/Items/IncubatedEggs/Bee/BPI_IncubatedEgg_Bee.BPI_IncubatedEgg_Bee_C",
    "/Game/Items/IncubatedEggs/BeeDrone/BPI_IncubatedEgg_BeeDrone.BPI_IncubatedEgg_BeeDrone_C",
    "/Game/Items/IncubatedEggs/BlackAnt_Warrior/BPI_IncubatedEgg_BlackAnt_Warrior.BPI_IncubatedEgg_BlackAnt_Warrior_C",
    "/Game/Items/IncubatedEggs/BlackAnt_Worker/BPI_IncubatedEgg_BlackAnt_Worker.BPI_IncubatedEgg_BlackAnt_Worker_C",
    "/Game/Items/IncubatedEggs/BlackWidow/BPI_IncubatedEgg_BlackWidow.BPI_IncubatedEgg_BlackWidow_C",
    "/Game/Items/IncubatedEggs/BullAnt/BPI_IncubatedEgg_BullAnt.BPI_IncubatedEgg_BullAnt_C",
    "/Game/Items/IncubatedEggs/Cockroach/BPI_IncubatedEgg_Cockroach.BPI_IncubatedEgg_Cockroach_C",
    "/Game/Items/IncubatedEggs/ColonySpider/BPI_IncubatedEgg_ColonySpider.BPI_IncubatedEgg_ColonySpider_C",
    "/Game/Items/IncubatedEggs/DawnAnt/BPI_IncubatedEgg_DawnAnt.BPI_IncubatedEgg_DawnAnt_C",
    "/Game/Items/IncubatedEggs/Dragonfly/BPI_IncubatedEgg_Dragonfly.BPI_IncubatedEgg_Dragonfly_C",
    "/Game/Items/IncubatedEggs/Dragonfly_Nocturnal/BPI_IncubatedEgg_Dragonfly_Nocturnal.BPI_IncubatedEgg_Dragonfly_Nocturnal_C",
    "/Game/Items/IncubatedEggs/Fly/BPI_IncubatedEgg_Fly.BPI_IncubatedEgg_Fly_C",
    "/Game/Items/IncubatedEggs/Gecko/BPI_IncubatedEgg_Gecko.BPI_IncubatedEgg_Gecko_C",
    "/Game/Items/IncubatedEggs/Ghost/Greater/BPI_IncubatedEgg_Ghost_Greater.BPI_IncubatedEgg_Ghost_Greater_C",
    "/Game/Items/IncubatedEggs/Ghost/Lesser/BPI_IncubatedEgg_Ghost_Lesser.BPI_IncubatedEgg_Ghost_Lesser_C",
    "/Game/Items/IncubatedEggs/Grasshopper/BPI_IncubatedEgg_Grasshopper.BPI_IncubatedEgg_Grasshopper_C",
    "/Game/Items/IncubatedEggs/Grasshopper_Nocturnal/BPI_IncubatedEgg_GrasshopperNocturnal.BPI_IncubatedEgg_GrasshopperNocturnal_C",
    "/Game/Items/IncubatedEggs/GreenBeetle/BPI_IncubatedEgg_GreenBeetle.BPI_IncubatedEgg_GreenBeetle_C",
    "/Game/Items/IncubatedEggs/HornedBeetle/BPI_IncubatedEgg_HornedBeetle.BPI_IncubatedEgg_HornedBeetle_C",
    "/Game/Items/IncubatedEggs/Hornet/BPI_IncubatedEgg_Hornet.BPI_IncubatedEgg_Hornet_C",
    "/Game/Items/IncubatedEggs/JumpingSpider/BPI_IncubatedEgg_JumpingSpider.BPI_IncubatedEgg_JumpingSpider_C",
    "/Game/Items/IncubatedEggs/Ladybug_Nocturnal/BPI_IncubatedEgg_LadybugNocturnal.BPI_IncubatedEgg_LadybugNocturnal_C",
    "/Game/Items/IncubatedEggs/Lizard/BPI_IncubatedEgg_Lizard.BPI_IncubatedEgg_Lizard_C",
    "/Game/Items/IncubatedEggs/Lubber/BPI_IncubatedEgg_Lubber.BPI_IncubatedEgg_Lubber_C",
    "/Game/Items/IncubatedEggs/Mantis/BPI_IncubatedEgg_Mantis.BPI_IncubatedEgg_Mantis_C",
    "/Game/Items/IncubatedEggs/Mosquito/BPI_IncubatedEgg_Mosquito.BPI_IncubatedEgg_Mosquito_C",
    "/Game/Items/IncubatedEggs/Mouse/BPI_IncubatedEgg_MouseInfant.BPI_IncubatedEgg_MouseInfant_C",
    "/Game/Items/IncubatedEggs/Sawyer/BPI_IncubatedEgg_Sawyer.BPI_IncubatedEgg_Sawyer_C",
    "/Game/Items/IncubatedEggs/Scorpion/BPI_IncubatedEgg_Scorpion.BPI_IncubatedEgg_Scorpion_C",
    "/Game/Items/IncubatedEggs/Snake/BPI_IncubatedEgg_Snake.BPI_IncubatedEgg_Snake_C",
    "/Game/Items/IncubatedEggs/Spider_Nocturnal/BPI_IncubatedEgg_Spider_Nocturnal.BPI_IncubatedEgg_Spider_Nocturnal_C",
    "/Game/Items/IncubatedEggs/StagBeetle/BPI_IncubatedEgg_StagBeetle.BPI_IncubatedEgg_StagBeetle_C",
    "/Game/Items/IncubatedEggs/Stinkbug/BPI_IncubatedEgg_Stinkbug.BPI_IncubatedEgg_Stinkbug_C",
    "/Game/Items/IncubatedEggs/Tarantula/BPI_IncubatedEgg_Tarantula.BPI_IncubatedEgg_Tarantula_C",
    "/Game/Items/IncubatedEggs/TarantulaHawkWasp/BPI_IncubatedEgg_TarantulaHawkWasp.BPI_IncubatedEgg_TarantulaHawkWasp_C",
    "/Game/Items/IncubatedEggs/Wasp/BPI_IncubatedEgg_Wasp.BPI_IncubatedEgg_Wasp_C",
    "/Game/Items/IncubatedEggs/Waterbug/BPI_IncubatedEgg_Waterbug.BPI_IncubatedEgg_Waterbug_C",
    "/Game/Items/IncubatedEggs/WolfSpider/BPI_IncubatedEgg_WolfSpider.BPI_IncubatedEgg_WolfSpider_C",
    "/Game/Items/Projectiles/Common/BPI_Projectile_Base.BPI_Projectile_Base_C",
    "/Game/Items/RangedWeapons/BPI_Ranged_Base.BPI_Ranged_Base_C",
    "/Game/Items/RangedWeapons/Bow/BPI_Base_Bow.BPI_Base_Bow_C",
    "/Game/Items/RangedWeapons/Grenade/BPI_Grenade_Base.BPI_Grenade_Base_C",
    "/Game/Items/Resources/Eggs/BPI_Egg_Base.BPI_Egg_Base_C",
    "/Game/Items/Staffs/BPI_Staff_Base.BPI_Staff_Base_C",
    "/Game/Items/Tools/GrapplingHook/BPI_GrapplingHook_Base.BPI_GrapplingHook_Base_C",
    "/Game/Items/Weapons/BPI_MeleeWeapon_Base.BPI_MeleeWeapon_Base_C",
    "/Game/Items/Weapons/Hammers/Common/BPI_MW_HammerBase.BPI_MW_HammerBase_C",
    "/Game/Items/Weapons/Spears/BPI_Spear_Base.BPI_Spear_Base_C",
)


def valid_item_path(cls):
    return bool(ITEM_PATH_RE.match(cls or ""))


def item_category(cls):
    info = ITEM_INFO.get(cls)
    if info and info[1]:
        return info[1]
    if cls.startswith("/Game/Items/ArmorSets/"):
        return "Clothing"
    return _split_words(cls.split("/")[3]) if cls.count("/") >= 4 else ""


def item_label(cls):
    custom = custom_item_name(cls)
    if custom:
        return custom
    info = ITEM_INFO.get(cls)
    if info and info[0]:
        return info[0]
    base = cls.rsplit(".", 1)[-1]
    base = re.sub(r"^BPI_|_C$", "", base)
    base = re.sub(r"^Con_", "", base).replace("_", " ").replace("-", " ")
    return _split_words(base)


def item_internal(cls):
    """True for items that are internal to the game (abstract base classes, test
    items, eggs being incubated): listed, but not meant to sit in an inventory."""
    return bool(ITEM_INTERNAL_RE.search(cls or ""))


def item_stackable(cls):
    return cls.split("/")[3] in STACK_FOLDERS if cls.count("/") >= 4 else False


def items_in_save(text):
    """Item types mentioned anywhere in a save."""
    return {m.group(1) for m in ITEM_IN_TEXT_RE.finditer(text)}


def item_choices(extra=None):
    """[(label, category, class path)] for every item type we can add."""
    known = set(KNOWN_ITEMS) | set(EXTRA_ITEMS) | set(extra or [])
    return sorted(((item_label(c) + ("  (internal)" if item_internal(c) else ""),
                    item_category(c), c) for c in known),
                  key=lambda x: (x[0].lower(), x[2]))


def _inv_span(text):
    marker = '"PlayerInventory":'
    if text.count(marker) != 1:
        raise SystemExit("Couldn't find your inventory in this save.")
    vs = text.index(marker) + len(marker)
    m = _abs_members(text, vs, _skip_value(text, vs))
    if "InventoryItems" not in m:
        raise SystemExit("Couldn't find your inventory in this save.")
    return m["InventoryItems"]


def inventory_count(text):
    a, b = _inv_span(text)
    return len(_array_elems(text[a:b]))


def _member_removal(text, a, b, key):
    """Absolute (start, end) to cut so member `key` of object text[a:b] disappears."""
    ms = _members(text[a:b])
    for n, (k, ks, vs, ve) in enumerate(ms):
        if k != key:
            continue
        if n > 0:
            return a + ms[n - 1][3], a + ve
        if len(ms) > 1:
            return a + ks, a + ms[1][1]
        return a + ks, a + ve
    return None


def _element_removal(text, a, b, pred):
    """Absolute (start, end) to cut so the first array element matching pred goes."""
    els = _array_elems(text[a:b])
    for n, (ea, eb) in enumerate(els):
        if not pred(json.loads(text[a + ea:a + eb])):
            continue
        if n > 0:
            return a + els[n - 1][1], a + eb
        if len(els) > 1:
            return a + ea, a + els[1][0]
        return a + ea, a + eb
    return None


def _slot_list_span(text):
    """The inventory's slot list: [{"Id": item id, "Idx": slot number}, ...].

    It lives in the inventory's own data record (in the top-level "Serialize"
    object) and mirrors the plain item list under "PlayerInventory". An item that
    is missing from it has no slot, and the game does not show it.
    """
    inv_id = str(json.loads(text)["Preserialize"]["PlayerInventory"]["Id"])
    sa, sb = _abs_members(text, 0, len(text))["Serialize"]
    rec = _abs_members(text, sa, sb).get(inv_id)
    if not rec:
        return None
    return _abs_members(text, *rec).get("InventoryItems")


def _array_insert(text, a, b, pos, piece):
    """Insert piece as element number pos of the JSON array text[a:b]."""
    els = _array_elems(text[a:b])
    if not els:
        return text[:a + 1] + piece + text[a + 1:]
    if pos >= len(els):
        at = a + els[-1][1]
        return text[:at] + "," + piece + text[at:]
    at = a + els[pos][0]
    return text[:at] + piece + "," + text[at:]


def add_item(text, cls, quantity=1):
    """Put a new item in the first free inventory slot.
    Returns (new_text, item_id, notes)."""
    cls = (cls or "").strip()
    if not valid_item_path(cls):
        raise SystemExit("That doesn't look like an item's internal name. It should "
                         "look like /Game/Items/Resources/BPI_Wood.BPI_Wood_C")
    q = _whole(quantity, "Quantity")
    if q < 1:
        raise SystemExit("Quantity must be at least 1.")
    if q > 1 and not item_stackable(cls):
        raise SystemExit("This item doesn't stack, so the quantity must be 1.")
    notes = []
    if q > MAX_STACK:
        q = MAX_STACK
        notes.append(f"One slot holds at most {MAX_STACK}, so the quantity was set to "
                     f"{MAX_STACK}.")
    a, b = _inv_span(text)
    used = len(_array_elems(text[a:b]))
    if used >= INVENTORY_SLOTS:
        raise SystemExit(f"Your inventory is full ({used} of {INVENTORY_SLOTS} slots "
                         "used). Delete an item first.")
    sl = _slot_list_span(text)
    slots = json.loads(text[sl[0]:sl[1]]) if sl else []
    taken = {e["Idx"] for e in slots}
    free = [i for i in range(INVENTORY_SLOTS) if i not in taken]
    if sl and not free:
        raise SystemExit(f"Your inventory is full ({len(taken)} of {INVENTORY_SLOTS} "
                         "slots used). Delete an item first.")
    idx = free[0] if sl else used
    pos = sum(1 for e in slots if e["Idx"] < idx) if sl else used
    (new_id,) = _next_ids(text, 1)

    # 1. the item's record (it lives later in the file than both lists)
    sa, sb = _abs_members(text, 0, len(text))["Serialize"]
    rec = {"Quantity": q} if q > 1 else {}
    piece = json.dumps({str(new_id): rec}, separators=(",", ":"))[1:-1]
    text = text[:sb - 1] + ("" if text[sa:sb] == "{}" else ",") + piece + text[sb - 1:]
    # 2. its slot number
    if sl:
        sl = _slot_list_span(text)
        slot_piece = json.dumps({"Id": new_id, "Idx": idx}, separators=(",", ":"))
        text = _array_insert(text, sl[0], sl[1], pos, slot_piece)
    # 3. the item itself, in the same position in the plain list
    a, b = _inv_span(text)
    entry = json.dumps({"Class": cls, "Id": new_id}, separators=(",", ":"))
    text = _array_insert(text, a, b, pos, entry)
    return text, new_id, notes


def delete_item(text, item_id):
    """Remove an inventory item, its record, its slot, and any hotbar slot using it."""
    iid = str(item_id)
    row = next((r for r in items(text) if r["id"] == iid), None)
    if row is None:
        raise SystemExit("That item wasn't found.")
    if row["where"] != "inventory":
        raise SystemExit("Equipped items can't be deleted here. Unequip it in the "
                         "game first.")
    root = _abs_members(text, 0, len(text))
    # 1. hotbar slots that point at this item
    hid = json.loads(text[root["Preserialize"][0]:root["Preserialize"][1]]).get(
        "Hotbar", {}).get("Id")
    while hid is not None:
        root = _abs_members(text, 0, len(text))
        sa, sb = root["Serialize"]
        rec = _abs_members(text, sa, sb).get(str(hid))
        arr = _abs_members(text, *rec).get("HotbarEntries") if rec else None
        cut = _element_removal(text, arr[0], arr[1],
                               lambda e: str(e.get("Id")) == iid) if arr else None
        if not cut:
            break
        text = text[:cut[0]] + text[cut[1]:]
    # 2. its slot number (the other items keep their slots, leaving a gap)
    sl = _slot_list_span(text)
    if sl:
        cut = _element_removal(text, sl[0], sl[1], lambda e: str(e.get("Id")) == iid)
        if cut:
            text = text[:cut[0]] + text[cut[1]:]
    # 3. the item's own record in Serialize
    sa, sb = _abs_members(text, 0, len(text))["Serialize"]
    cut = _member_removal(text, sa, sb, iid)
    if cut:
        text = text[:cut[0]] + text[cut[1]:]
    # 4. the plain inventory entry
    a, b = _inv_span(text)
    cut = _element_removal(text, a, b, lambda e: str(e.get("Id")) == iid)
    text = text[:cut[0]] + text[cut[1]:]
    return text


# --------------------------------------------------------------------- world files
# A world (.wld) save has a "Preserialize" part (lists of things in the world) and a
# "Serialize" part (one record per thing, keyed by its id). Everything below edits the
# text in place and leaves every other byte of the file untouched.
WORLD_KIND = "SMALLAND_WORLD"
SEASON_PREFIX = "/Game/Environment/Seasons/"
SEASON_NAMES = ("Spring", "Summer", "Autumn", "Winter")
SEASON_SEEN = set(SEASON_NAMES)             # all four are SLSeasonData assets in the game (F7 dump)
WEATHER_PREFIX = "/Game/Environment/Weather/StandardWeather/"
# Weather data assets (SLWeatherData) the game reports, from the mod's F7 dump. A made-up name
# does NOT work: "WD_Standard_Rain" was tried and the game swapped it for Sunny_Initial.
# (folder, asset name, label). What each one looks like in game has not been checked.
WEATHER_ASSETS = (
    ("StandardWeather", "WD_Standard_Sunny", "Sunny"),
    ("StandardWeather", "WD_Standard_Sunny_Initial", "Sunny (initial)"),
    ("StandardWeather", "WD_Standard_Cloudy", "Cloudy"),
    ("StandardWeather", "WD_Standard_Overcast", "Overcast"),
    ("StandardWeather", "WD_Standard_Overcast_LowPrecipitation", "Overcast, low precipitation"),
    ("StandardWeather", "WD_Standard_Overcast_MidPrecipitation", "Overcast, mid precipitation"),
    ("StandardWeather", "WD_Standard_Overcast_HighPrecipitation", "Overcast, high precipitation"),
    ("StandardWeather", "WD_EadricBattleWeather", "Eadric battle weather"),
    ("ExtremeWeather", "WD_PreHeavyPrecipitation", "Extreme: heavy precipitation (build-up)"),
    ("ExtremeWeather", "WD_HeavyPrecipitation", "Extreme: heavy precipitation"),
    ("ExtremeWeather", "WD_PostHeavyPrecipitation", "Extreme: heavy precipitation (after)"),
    ("ExtremeWeather", "WD_PreFreezingWind", "Extreme: freezing wind (build-up)"),
    ("ExtremeWeather", "WD_FreezingWind", "Extreme: freezing wind"),
    ("ExtremeWeather", "WD_PostFreezingWind", "Extreme: freezing wind (after)"),
    ("ExtremeWeather", "WD_PreHeatwave", "Extreme: heatwave (build-up)"),
    ("ExtremeWeather", "WD_Heatwave", "Extreme: heatwave"),
    ("ExtremeWeather", "WD_PostHeatwave", "Extreme: heatwave (after)"),
)
WEATHER_PATHS = {f"/Game/Environment/Weather/{d}/{n}.{n}": lbl for d, n, lbl in WEATHER_ASSETS}
WEATHER_PREFIX = "/Game/Environment/Weather/StandardWeather/"
DEFAULT_DAY_LENGTH = 1200.0                 # seconds per game day: a GUESS (see time_of_day)
ASSET_PATH_RE = re.compile(r"^/Game/[A-Za-z0-9_/]+\.[A-Za-z0-9_]+$")
_RESOURCE_PATH_RE = re.compile(r"\.(?:BP_PA_|BPI_)[A-Za-z0-9_]*$")


def season_path(name):
    return f"{SEASON_PREFIX}SD_{name}.SD_{name}"


def weather_lookup(name):
    """A weather asset path for a label or asset name (any case); the text itself if unknown."""
    key = re.sub(r"[^a-z0-9]", "", name.lower())
    for p, lbl in WEATHER_PATHS.items():
        base = p.rsplit(".", 1)[-1]
        if key in (re.sub(r"[^a-z0-9]", "", lbl.lower()),
                   re.sub(r"[^a-z0-9]", "", base.lower()),
                   re.sub(r"[^a-z0-9]", "", re.sub(r"^WD_(Standard_)?", "", base).lower())):
            return p
    return name


def pretty_world_asset(path):
    base = path.rsplit(".", 1)[-1]
    base = re.sub(r"^(?:SD_|WD_Standard_|WD_)", "", base)
    return _split_words(base.replace("_", " ")).strip() or path


def world_names_from_text(text):
    """Season and weather asset paths found in a names/asset dump: (seasons, weathers)."""
    seasons, weathers = set(), set()
    for m in re.finditer(r"/Game/Environment/(Seasons|Weather)/[A-Za-z0-9_/]+\.[A-Za-z0-9_]+",
                         text):
        p = m.group(0)
        base = p.rsplit(".", 1)[-1]
        if m.group(1) == "Seasons" and base.startswith("SD_"):
            seasons.add(p)
        elif m.group(1) == "Weather" and base.startswith("WD_"):
            weathers.add(p)
    return seasons, weathers


def season_choices(extra=()):
    """[(label, path, seen)]. 'seen' = this name has appeared in a real save."""
    out, have, extra = [], set(), set(extra)
    for n in SEASON_NAMES:
        p = season_path(n)
        ok = n in SEASON_SEEN or p in extra
        out.append((n.replace("_", " ") if ok else n.replace("_", " ") + " (guessed name)", p, ok))
        have.add(p)
    for p in sorted(extra - have):
        out.append((pretty_world_asset(p), p, True))
    return out


def weather_choices(extra=()):
    out = [(lbl, p, True) for p, lbl in WEATHER_PATHS.items()]
    for p in sorted(set(extra) - set(WEATHER_PATHS)):
        out.append((pretty_world_asset(p), p, True))
    return out


def _world_parts(text):
    """(Serialize span, Preserialize-member spans) of a world save."""
    top = _abs_members(text, 0, len(text))
    if "Preserialize" not in top or "Serialize" not in top:
        raise SystemExit("This isn't a world save.")
    pm = _abs_members(text, *top["Preserialize"])
    if "SpawnedWorldActors" not in pm or "PersistentWorldActors" not in pm:
        raise SystemExit("This world save has no actor lists I know how to read.")
    return top["Serialize"], pm


def _manager_span(text, name):
    ser, pm = _world_parts(text)
    if name not in pm:
        raise SystemExit(f"This world has no {name} data.")
    mid = str(json.loads(text[pm[name][0]:pm[name][1]])["Id"])
    sm = _abs_members(text, *ser)
    if mid not in sm:
        raise SystemExit(f"This world has no saved {name} state.")
    return sm[mid]


def _manager(text, name):
    a, b = _manager_span(text, name)
    return json.loads(text[a:b])


def _set_manager(text, name, **vals):
    a, b = _manager_span(text, name)
    rec = text[a:b]
    for k, v in vals.items():
        rec = _obj_set(rec, k, v)
    out = text[:a] + rec + text[b:]
    json.loads(out)
    return out


def _tid(o):
    ids = {str(o["Id"])}
    for k, v in o.items():
        if k.startswith("Subobject") and isinstance(v, dict) and "Id" in v:
            ids.add(str(v["Id"]))
    return ids


def _drop_serialize(text, ids):
    """Remove the records of the given actor ids (and their '<id>BP'-style extras)."""
    if not ids:
        return text
    ser, _pm = _world_parts(text)
    a, b = ser
    s = text[a:b]
    keep = []
    for key, ks, _vs, ve in _members(s):
        m = re.match(r"(\d+)\D*$", key)
        if not (m and m.group(1) in ids):
            keep.append(s[ks:ve])
    return text[:a] + "{" + ",".join(keep) + "}" + text[b:]


def _filter_actor_list(text, member, drop):
    """Remove the elements of Preserialize[member] for which drop(obj) is true.
    Returns (text, ids removed, count)."""
    _ser, pm = _world_parts(text)
    a, b = pm[member]
    arr = text[a:b]
    kept, ids, n = [], set(), 0
    for s0, e0 in _array_elems(arr):
        el = arr[s0:e0]
        o = json.loads(el)
        if drop(o):
            n += 1
            ids |= _tid(o)
        else:
            kept.append(el)
    if not n:
        return text, ids, 0
    return text[:a] + "[" + ",".join(kept) + "]" + text[b:], ids, n


def world_info(text):
    j = json.loads(text)
    P, S = j["Preserialize"], j["Serialize"]
    out = {"name": j.get("WorldName"), "game": j.get("GameVersion"),
           "saved": j.get("TimeSaved"), "created": j.get("TimeCreated")}
    tm = S.get(str(P.get("TimeManager", {}).get("Id")), {})
    wm = S.get(str(P.get("WeatherManager", {}).get("Id")), {})
    pr = S.get(str(P.get("PropManager", {}).get("Id")), {})
    out["season"] = tm.get("ActiveSeason")
    out["day_started"] = tm.get("WorldTimeDayStarted")
    out["season_started"] = tm.get("WorldTimeSeasonStarted")
    out["weather"] = wm.get("CurrentWeather")
    out["weather_ends"] = wm.get("WorldTimeWeatherEnds")
    spawned = P.get("SpawnedWorldActors", [])
    out["dropped"] = sum(1 for a in spawned if str(a.get("Class", "")).startswith("/Game/Items/"))
    out["built"] = len(spawned) - out["dropped"]
    pers = P.get("PersistentWorldActors", [])
    out["resources"] = sum(1 for a in pers if _RESOURCE_PATH_RE.search(a.get("Path", "")))
    out["respawning"] = sum(1 for x in pr.get("RespawningInstances", [])
                            if _RESOURCE_PATH_RE.search(x.get("Path", "")))
    out["destroyed"] = sum(1 for x in pr.get("ActorPathsForLoadDestruction", [])
                           if _RESOURCE_PATH_RE.search(x))
    out["hives"] = sum(1 for a in pers if ".BP_AnimalHive_" in a.get("Path", ""))
    out["containers"] = world_containers(text)
    return out


def world_containers(text):
    """Every inventory-holding record in the world: [{id, owner, items}]."""
    j = json.loads(text)
    P, S = j["Preserialize"], j["Serialize"]
    owners = {}
    for a in P.get("SpawnedWorldActors", []) + P.get("PersistentWorldActors", []):
        nm = (a.get("Class") or a.get("Path") or "?").rsplit("/", 1)[-1].split(":")[-1]
        for i in _tid(a):
            owners[i] = nm
    out = []
    for k, v in S.items():
        if isinstance(v, dict) and isinstance(v.get("InventoryItems"), list):
            out.append({"id": k, "owner": owners.get(k, "unknown"),
                        "items": len(v["InventoryItems"])})
    return out


def set_season(text, path):
    if not ASSET_PATH_RE.match(path or ""):
        raise SystemExit("That isn't a valid season name.")
    cur = _manager(text, "TimeManager")
    if cur.get("ActiveSeason") == path:
        return text
    # a fresh season starts now, and nothing is left fading out
    return _set_manager(text, "TimeManager", ActiveSeason=json.dumps(path),
                        FadingOutSeason='""', WorldTimeSeasonStarted="-60")


def set_weather(text, path, minutes=20):
    if not ASSET_PATH_RE.match(path or ""):
        raise SystemExit("That isn't a valid weather name.")
    minutes = float(minutes)
    if not 1 <= minutes <= 600:
        raise SystemExit("Weather duration must be between 1 and 600 minutes.")
    return _set_manager(text, "WeatherManager", CurrentWeather=json.dumps(path),
                        WorldTimeWeatherEnds=_numtxt(minutes * 60))


def _check_day(day_length):
    if not day_length or float(day_length) <= 0:
        raise SystemExit("Day length must be a positive number of seconds.")
    return float(day_length)


def time_of_day(text, day_length=DEFAULT_DAY_LENGTH, start_hour=0.0):
    """Hour of the day (0-24) the world is at, given the day length and the clock hour
    a day starts at. Both numbers are ASSUMPTIONS until calibrated in game."""
    d = _check_day(day_length)
    since = -float(_manager(text, "TimeManager")["WorldTimeDayStarted"])
    return (float(start_hour) + since / d * 24.0) % 24.0


def set_time_of_day(text, hour, day_length=DEFAULT_DAY_LENGTH, start_hour=0.0):
    d = _check_day(day_length)
    hour = float(hour)
    if not 0 <= hour < 24:
        raise SystemExit("The hour must be from 0 up to (not including) 24.")
    since = ((hour - float(start_hour)) % 24.0) / 24.0 * d
    return _set_manager(text, "TimeManager", WorldTimeDayStarted=_numtxt(-since))


def calibrate_start_hour(text, current_hour, day_length=DEFAULT_DAY_LENGTH):
    """The clock hour a day starts at, if the game clock read `current_hour` when
    this save was made."""
    d = _check_day(day_length)
    since = -float(_manager(text, "TimeManager")["WorldTimeDayStarted"])
    return (float(current_hour) - since / d * 24.0) % 24.0


def parse_hhmm(s):
    m = re.match(r"^\s*(\d{1,2})(?::(\d{2}))?\s*$", s or "")
    if not m:
        raise SystemExit("Type the time like 14:30.")
    h, mi = int(m.group(1)), int(m.group(2) or 0)
    if h > 23 or mi > 59:
        raise SystemExit("Type the time like 14:30 (hours 0-23, minutes 0-59).")
    return h + mi / 60.0


def fmt_hhmm(hour):
    m = int(round((hour % 24) * 60)) % (24 * 60)
    return f"{m // 60:02d}:{m % 60:02d}"


def erase_dropped(text):
    """Remove every item lying on the ground. Buildings are not touched.
    Returns (text, number removed)."""
    text, ids, n = _filter_actor_list(
        text, "SpawnedWorldActors",
        lambda o: str(o.get("Class", "")).startswith("/Game/Items/"))
    if n:
        text = _drop_serialize(text, ids)
    json.loads(text)
    return text, n


def refresh_resources(text):
    """Make harvested plants, flint and berries come back: forget which resource props
    were harvested or are waiting to respawn. Hives, doors and buildings are kept.
    Returns (text, {"resources": n, "timers": n, "destroyed": n})."""
    ser, pm = _world_parts(text)
    counts = {"resources": 0, "timers": 0, "destroyed": 0}
    prop = _manager(text, "PropManager")
    vals = {}
    if "RespawningInstances" in prop:
        keep = [x for x in prop["RespawningInstances"]
                if not _RESOURCE_PATH_RE.search(x.get("Path", ""))]
        counts["timers"] = len(prop["RespawningInstances"]) - len(keep)
        vals["RespawningInstances"] = json.dumps(keep, separators=(",", ":"))
    if "ActorPathsForLoadDestruction" in prop:
        keep = [x for x in prop["ActorPathsForLoadDestruction"]
                if not _RESOURCE_PATH_RE.search(x)]
        counts["destroyed"] = len(prop["ActorPathsForLoadDestruction"]) - len(keep)
        vals["ActorPathsForLoadDestruction"] = json.dumps(keep, separators=(",", ":"))
    if vals:
        text = _set_manager(text, "PropManager", **vals)
    text, ids, n = _filter_actor_list(
        text, "PersistentWorldActors",
        lambda o: bool(re.search(r"\.BP_PA_[A-Za-z0-9_]*$", o.get("Path", ""))))
    counts["resources"] = n
    if n:
        text = _drop_serialize(text, ids)
    json.loads(text)
    return text, counts


# ------------------------------------------------------------------- factions
# The player's faction lives in one small record (the one "PlayerFactionRelations" points
# to): {"CP": contribution points, "FactionRelations": [...], "ActiveFaction": path}.
# Seen in real saves: Drustana, Lisandra, Mirmek and Skadi. What a filled "FactionRelations" list looks like
# is not known (it was empty in every save), so it is left alone.
FACTION_DIR = "/Game/Factions"
KNOWN_FACTIONS = ("Drustana", "Lisandra", "Mirmek", "Skadi")
FACTION_PATH_RE = re.compile(r"^/Game/Factions/([A-Za-z0-9_]+)/FD_\1\.FD_\1$")
FACTION_IN_TEXT_RE = re.compile(r'"(/Game/Factions/([A-Za-z0-9_]+)/FD_\2\.FD_\2)"')
MAX_CP = 1000000


def faction_path(name):
    return f"{FACTION_DIR}/{name}/FD_{name}.FD_{name}"


def pretty_faction(path):
    m = FACTION_PATH_RE.match(path or "")
    return _split_words(m.group(1)) if m else (path or "")


def factions_in_save(text):
    return {m.group(1) for m in FACTION_IN_TEXT_RE.finditer(text)}


def faction_choices(extra=None):
    """[(label, path, verified)]: the factions seen in real saves, then any others found."""
    seen = {faction_path(n) for n in KNOWN_FACTIONS}
    paths = seen | {p for p in (extra or []) if FACTION_PATH_RE.match(p)}
    return sorted(((pretty_faction(p) + ("" if p in seen else "  (found in a save)"), p,
                    p in seen) for p in paths), key=lambda r: r[0].lower())


def _faction_span(text):
    m = re.search(r'"PlayerFactionRelations":\{"Id":(\d+)', text)
    if not m:
        raise SystemExit("This save has no faction data.")
    sa, sb = _abs_members(text, 0, len(text))["Serialize"]
    rec = _abs_members(text, sa, sb).get(m.group(1))
    if rec is None:
        raise SystemExit("This save has no faction record yet (you may not have "
                         "joined a faction).")
    return rec


def faction_info(text):
    """{'cp', 'faction' (path or ''), 'name', 'relations'}, or None without a record."""
    try:
        a, b = _faction_span(text)
    except SystemExit:
        return None
    d = json.loads(text[a:b])
    path = d.get("ActiveFaction") or ""
    cp = d.get("CP", 0)
    return {"cp": int(cp) if isinstance(cp, (int, float)) else 0, "faction": path,
            "name": pretty_faction(path) if path else "(none)",
            "relations": d.get("FactionRelations", [])}


def parse_cp(value):
    try:
        f = float(str(value).strip())
    except ValueError:
        raise SystemExit("Contribution points must be a whole number.")
    if f != int(f) or f < 0:
        raise SystemExit("Contribution points must be a whole number, 0 or more.")
    if f > MAX_CP:
        raise SystemExit(f"Contribution points can't be above {MAX_CP:,} here.")
    return int(f)


def set_cp(text, value):
    n = parse_cp(value)
    a, b = _faction_span(text)
    return text[:a] + _obj_set(text[a:b], "CP", str(n)) + text[b:]


def set_faction(text, path):
    if not FACTION_PATH_RE.match(path or ""):
        raise SystemExit("That doesn't look like a faction's internal name. It should "
                         "look like " + faction_path("Mirmek"))
    a, b = _faction_span(text)
    return text[:a] + _obj_set(text[a:b], "ActiveFaction", json.dumps(path)) + text[b:]


# Tiers. Seen in real saves: before any tier is bought, "FactionRelations" is an empty
# list (tier 1). Buying Drustana tier 2 gave
#   {"Faction": <path>, "XP": 0, "LVL": 1}
# and tier 3 gave the same with "LVL": 2, so LVL is the tier minus one. Tier 3 is the
# highest. What XP counts is unknown (it stayed 0).
MAX_TIER = 3


def tier_name(entry):
    """Tier shown for a standing entry, or None without one."""
    if entry is None:
        return None
    lvl = entry.get("LVL", 0)
    return int(lvl) + 1 if isinstance(lvl, (int, float)) else None


def faction_standings(text):
    """[(path, entry or None, active)] for every known faction (seen + in the save)."""
    info = faction_info(text)
    active = info["faction"] if info else ""
    rel = {e.get("Faction"): e for e in (info["relations"] if info else [])
           if isinstance(e, dict)}
    paths = {faction_path(n) for n in KNOWN_FACTIONS} | set(rel) | \
        {p for p in factions_in_save(text) if FACTION_PATH_RE.match(p)}
    return sorted(((p, rel.get(p), p == active) for p in paths),
                  key=lambda r: pretty_faction(r[0]).lower())


def faction_tier(text, path):
    """The tier (1 to 3) a faction is at; 1 when it has no standing entry."""
    info = faction_info(text)
    for e in (info["relations"] if info else []):
        if isinstance(e, dict) and e.get("Faction") == path:
            return tier_name(e) or 1
    return 1


def unlock_tier(text, path, tier):
    """Put a faction at tier 2 or 3 (no points are taken). Returns the new text.

    Raises SystemExit if it is already at that tier or higher."""
    if tier not in (2, MAX_TIER):
        raise SystemExit(f"Only tiers 2 and {MAX_TIER} can be unlocked.")
    if not FACTION_PATH_RE.match(path or ""):
        raise SystemExit("That doesn't look like a faction's internal name.")
    a, b = _faction_span(text)
    rec = json.loads(text[a:b])
    rel = rec.get("FactionRelations")
    if not isinstance(rel, list):
        rel = []
    lvl = tier - 1
    for e in rel:
        if isinstance(e, dict) and e.get("Faction") == path:
            have = tier_name(e) or 1
            if have >= tier:
                raise SystemExit(f"{pretty_faction(path)} is already at tier {have}"
                                 + (" (the highest)." if have >= MAX_TIER else "."))
            e["LVL"] = lvl
            e.setdefault("XP", 0)
            break
    else:
        rel.append({"Faction": path, "XP": 0, "LVL": lvl})
    val = json.dumps(rel, separators=(",", ":"), ensure_ascii=False)
    return text[:a] + _obj_set(text[a:b], "FactionRelations", val) + text[b:]


# ------------------------------------------------------------------- spells
# A character save keeps a story log ("NarrativeSaveGame": the bytes of a UE save, each
# stored one higher, as text). Inside it is a map "MasterTaskList" of text -> number.
# The game's spell files (SLMagicSpellData, read with FModel) each list one requirement
# for learning the spell: a dialogue line played ("playdialoguenode_<line>") or an item
# owned once ("item_slitem:<item>", used by Frost Shard). A spell counts as learned when
# its entry is in that map, so unlocking a spell adds its entry. Entries are lower case.
# Whether the game gives the spell on loading the save is not tested.
SPELLS = (
    ("Fire Shard", "playdialoguenode_smallfolkcorspe_spellboltfire_dialoguenode_npc_5"),
    ("Frost Shard", "item_slitem:bpi_staff_basic"),
    ("Poison Shard", "playdialoguenode_smallfolkcorspe_spellboltpoison_dialoguenode_npc_4"),
    ("Poison Aura", "playdialoguenode_smallfolkcorpse_spellaurapoison_dialoguenode_player_4"),
    ("Shockwave", "playdialoguenode_smallfolkcorpse_spellshockwave_dialoguenode_player_3"),
    ("Meteor Storm", "playdialoguenode_smallfolkcorpse_spellmeteorstorm_dialoguenode_player_4"),
    ("Wyrd-induced Frenzy", "playdialoguenode_smallfolkcorpse_spellfrenzy_dialoguenode_player_3"),
    ("Heal (self)", "playdialoguenode_smallfolkcorspe_spellhealing_dialoguenode_npc_4"),
    ("Greater Heal", "playdialoguenode_smallfolkcorpse_spellgreaterheal_dialoguenode_player_3"),
    ("Nourish (self)", "playdialoguenode_talkingjackolantern_spell_nourishment_dialoguenode_player_8"),
    ("Shelter (self)", "playdialoguenode_talkingjackolantern_spell_shelter_dialoguenode_player_7"),
    ("Homecoming", "playdialoguenode_talkingjackolantern_spellhomecoming_dialoguenode_player_8"),
    ("Wyrd Greathammer", "playdialoguenode_smallfolkcorpse_wyrdgreathammer_dialoguenode_player_3"),
    ("Wyrd Greatsword", "playdialoguenode_smallfolkcorpse_spellwyrdgreatsword_dialoguenode_player_3"),
)
_NARR_RE = re.compile(r'"NarrativeSaveGame":"((?:[^"\\]|\\.)*)"')


def _narrative(text):
    """(start, end, bytes) of the story log string in a character save, or None."""
    m = _NARR_RE.search(text)
    if not m:
        return None
    s = json.loads('"' + m.group(1) + '"')
    return m.start(1), m.end(1), bytes((ord(c) - 1) & 0xFF for c in s)


def _fstr(b, p):
    n = struct.unpack_from("<i", b, p)[0]
    return b[p + 4:p + 4 + n - 1].decode("utf-8", "replace"), p + 4 + n


def _task_map(b):
    """Locate MasterTaskList: (keys, size_pos, count_pos, end_of_entries)."""
    i = b.find(b"MasterTaskList\0")
    if i < 4:
        raise SystemExit("This save has no story log entries to change.")
    _n, p = _fstr(b, i - 4)
    typ, p = _fstr(b, p)
    size_pos = p
    kt, p = _fstr(b, p + 8)
    vt, p = _fstr(b, p)
    if typ != "MapProperty" or kt != "StrProperty" or vt != "IntProperty":
        raise SystemExit("The story log is not in the expected format.")
    p += 1
    start = p
    size = struct.unpack_from("<q", b, size_pos)[0]
    rem, cnt = struct.unpack_from("<ii", b, p)
    p += 8
    keys = set()
    for _ in range(cnt):
        k, p = _fstr(b, p)
        keys.add(k)
        p += 4
    if rem != 0 or p - start != size:
        raise SystemExit("The story log is not in the expected format.")
    return keys, size_pos, start + 4, p


def spells_status(text):
    """[(name, learned)] for every spell; all False when the save has no story log."""
    nar = _narrative(text)
    keys = _task_map(nar[2])[0] if nar else set()
    return [(n, k in keys) for n, k in SPELLS]


def unlock_spells(text, names=None):
    """Add the story-log entries that make spells learned. names: spell names (default all).

    Returns (new text, how many spells were added)."""
    return _add_story_keys(text, [(n, k) for n, k in SPELLS if names is None or n in names],
                           "spells")


# Items whose story-log entry ("you have found this item") shows its crafting recipe.
# Built from the game's item files plus the item entries seen in real saves.
SCHEMATIC_ITEMS = (
    "reishimushroom", "ironwood", "bluetitegg", "cp_bishop_black", "cp_knight_white", "cp_pawn_black", "cp_bishop_white", "cp_knight_black", "cp_king_white", "cp_queen_white", "cp_pawn_white", "cp_queen_black", "cp_rook_white", "cp_king_black", "cp_rook_black", "ts_03", "ts_01", "ts_02", "ts_05", "ts_04", "crystalshard_winter", "crystalshard_summer", "crystalshard_autumn", "crystalshard_spring", "tc_yellow", "tc_blue", "tc_orange", "tc_red", "tc_green",
    "bonefragments", "waspqueenhead", "serratedchitin", "mousefurwhite", "mousefur",
    "blooddrop", "lichenpulp", "lichen",
    "acornset_helmet1", "acornset_helmet2", "aetherintunnelkey", "albinospidereye",
    "amphibianhide", "amphibianleather", "anthead", "antmandible", "bait_basic",
    "bait_delicious", "bait_superb", "bait_tasty", "bark", "beearmor2_arms", "beearmor2_helmet",
    "beearmor2_legs", "beearmor2_torso", "beehead", "beetleheart", "blackantset1_arms",
    "blackantset1_helmet", "blackantset1_legs", "blackantset1_torso", "blackberry",
    "blackspiderbait", "bonemace", "bones", "bottlecap", "buglymph", "buildershammer", "chitin",
    "chitinarmor_arms", "chitinarmor_helmet", "chitinarmor_legs", "chitinarmor_torso",
    "chitinaxe", "colonyspiderabdomen", "con_antskewer", "con_bloodpotion", "con_bloodsausage",
    "con_boiledpoisonedmushroom", "con_dronebandage", "con_healthelixir",
    "con_healthelixirgreater", "con_healthelixirlesser", "con_jesterbrew", "con_lichenelixir",
    "con_lichenelixirgreater", "con_lichenelixirlesser", "con_mushroomsteak",
    "con_poisonantidote", "con_poisonresistancebrew", "con_poisonresistancebrewlesser",
    "con_redjerky", "con_repairkit", "con_rodentbrew", "con_simplebandage", "con_staminatonic",
    "con_staminatonicgreater", "con_staminatoniclesser", "con_woodlandbroth", "creaturewhistle",
    "damselflybait", "drustanaset1_arms", "drustanaset1_helmet", "drustanaset1_legs",
    "drustanaset1_torso", "eadricusset_helmet", "eggbeedrone", "eggblackant_warrior",
    "eggblackant_worker", "eggblackwidow", "eggbullant", "eggcockroach", "eggcolonyspider",
    "egggecko", "egggreenbeetle", "egghornet", "eggjumpingspider", "eggladybugnocturnal",
    "eggsawyer", "eggspider_nocturnal", "elixiroflife", "fiber", "fiberstring", "fireflyjuice",
    "flint", "flintarrow", "flinthatchet", "flintpickaxe", "flintspear", "flintsword",
    "foreststrawberry", "garlicleaf", "geckobait", "ghostantset1_arms", "ghostantset1_helmet",
    "ghostantset1_legs", "ghostantset1_torso", "grasshopperbait", "grasshopperleg",
    "grasshopperscythe", "honeycrumble", "hornetbait", "icarusset_arms", "icarusset_helmet",
    "icarusset_legs", "icarusset_torso", "incubatedegg_beedrone",
    "incubatedegg_blackant_warrior", "incubatedegg_blackwidow", "incubatedegg_bullant",
    "incubatedegg_gecko", "insectegg", "insectfat", "insectsting", "insectwings", "ironingot",
    "jumpingboots", "ladybugtravelingkit", "lisandraset1_arms", "lisandraset1_helmet",
    "lisandraset1_legs", "lisandraset1_torso", "lizardclaw", "lubberfemur", "mandibularpickaxe",
    "mantisset_arms", "mantisset_helmet", "mantisset_legs", "mantisset_torso", "metalpiece",
    "mirmekset1_arms", "mirmekset1_helmet", "mirmekset1_legs", "mirmekset1_torso",
    "mushroomedible", "mushroompoisonous", "nectar", "petal", "poisongland", "primalset1_arms",
    "primalset1_helmet", "primalset1_legs", "primalset1_torso", "pyriteset_arms",
    "pyriteset_helmet", "pyriteset_legs", "pyriteset_torso", "refinedchitin", "refinedwood",
    "resin", "revivaltool", "rhinosplithorn", "roachmeat", "rodentset_arms", "rodentset_helmet",
    "rodentset_legs", "rodentset_torso", "royalbeeset2_arms", "royalbeeset2_helmet",
    "royalbeeset2_legs", "royalbeeset2_torso", "rufousset_helmet", "scorpiolaminateset_arms",
    "scorpiolaminateset_helmet", "scorpiolaminateset_legs", "scorpiolaminateset_torso",
    "scorpionbait", "screw", "seedoil", "seeds", "sentinelset1_arms", "sentinelset1_helmet",
    "sentinelset1_legs", "sentinelset1_torso", "seta", "sharpenedwood", "shears", "silk",
    "silkthread", "simplebow", "simpleglidingwings", "skadiset1_arms", "skadiset1_helmet",
    "skadiset1_legs", "skadiset1_torso", "sorrelleaf", "spidereye", "spiderhead",
    "spidermatriarchfang", "spiderset1_arms", "spiderset1_helmet", "spiderset1_legs",
    "spiderset1_torso", "spikewall_x_wood", "stone", "stonebrick", "stonehatchet", "stonespear",
    "summoningpebble", "tamingtrap_basic", "tamingtrap_improved", "textilepatch",
    "travelerset_arms", "travelerset_legs", "travelerset_torso", "vanguardcold_arms",
    "vanguardcold_legs", "vanguardcold_torso", "vanguardheat_arms", "vanguardheat_legs",
    "vanguardheat_torso", "whiterodentset_arms", "whiterodentset_helmet", "whiterodentset_legs",
    "whiterodentset_torso", "wiccanset1_arms", "wiccanset1_helmet", "wiccanset1_legs",
    "wiccanset1_torso", "wood", "woodarrow", "woodclub", "woodhatchet", "wyrdweaverset_arms",
    "wyrdweaverset_helmet", "wyrdweaverset_legs", "wyrdweaverset_torso",
)


# The game's real schematic items (Items/Consumables/Schematic). Using one records a
# "consumeditem" step (name confirmed from a save where schematics were used in the game),
# and recipes such as the Icarus armor require exactly that step.
SCHEMATIC_CONSUMED = ("armorset_icarus", "armorset_scorpiolaminate", "cosmetic_flowers",
                      "cosmetic_lights", "cosmetic_trophies", "cosmetic_vines",
                      "gear_icaruswings", "metaltier", "rugs", "scorpionbait", "telsonhammer")


# Other steps the game's recipes and building parts ask for (read from the game files):
# talking to an NPC (dialogue steps), having placed another part, and a few named unlocks.
UNLOCK_DIALOGUES = (
    "Yuletide_Santa_DialogueNode_NPC_12", "Lisandra_DialogueNode_Player_33", "Geologist_DialogueNode_Player_59", "Herne_Onboarding_DialogueNode_Player_3", "Drustana_DialogueNode_Player_25", "Mirmek_DialogueNode_Player_18", "Ludvig_DialogueNode_Player_30", "Totem_Stone_DialogueNode_Player_0", "Totem_Twigs_DialogueNode_Player_0",
    "HangingSkeleton_DialogueNode_NPC_2", "Tuhala_DialogueNode_NPC_25", "Granger_DialogueNode_Player_27",
    "Drustana_DialogueNode_Player_18", "Herne_DialogueNode_Player_9", "Kalev_DialogueNode_Player_23",
    "Lisandra_DialogueNode_NPC_3", "Lisandra_DialogueNode_Player_16",
    "Lore_LabArmor_DialogueNode_NPC_2", "Mirmek_DialogueNode_Player_13",
    "Nok_DialogueNode_Quest_Deliver", "Skadi_DialogueNode_Player_8", "Skadi_Unlock_Gecko_Bait",
    "Teodrik_DialogueNode_NPC_6", "Teodrik_DialogueNode_Player_14", "Tuhala_DialogueNode_NPC_6",
    "Tuhala_Quest_Delivered", "Unlock_Spider_Bait",
    "CoffinBed_DialogueNode_NPC_5", "LabWyrdweaver_DialogueNode_Player_1",
    "Nok_DialogueNode_Player_1", "Totem_Metal_DialogueNode_Player_0",
    "Totem_Wood_DialogueNode_Player_0", "Tuhala_DialogueNode_Player_56")
PLACED_PARTS = ("forge", "furnace", "loom", "stonecutter", "tannery", "windmill", "workbench")
NAMED_UNLOCKS = ("drustanabanner1", "drustanabanner2", "lisandrabanner1",
                 "lamppost_yuletide_pole", "lamppost_yuletide_base", "lamppost_yuletide_lamp", "lamppost_pole2", "lamppost_pole3", "lisandrabanner2", "woventwigsbat", "mirmekbanner2", "mirmekbanner1", "toycar_a", "toycar_f", "toycar_b", "statue_mirmek", "statue_skadi", "statue_drustana", "statue_lisandra", "skadibanner1", "skadibanner2")
UNLOCK_EXTRA_ITEMS = ("acorn", "clay", "fiberstring", "stone", "wood", "bark", "ironingot", "buildershammer")


def schematic_keys():
    out = [("schematic " + n, "consumeditem_slitem:bpi_schematic_" + n) for n in SCHEMATIC_CONSUMED]
    out += [("schematic item " + n, "item_slitem:bpi_schematic_" + n) for n in SCHEMATIC_CONSUMED]
    out += [("item " + n, "item_slitem:bpi_" + n) for n in SCHEMATIC_ITEMS]
    out += [("item " + n, "item_slitem:bpi_" + n) for n in UNLOCK_EXTRA_ITEMS if n not in SCHEMATIC_ITEMS]
    out += [("item enchantingtable part %d" % i, "item_slitem:bp_enchantingtable_part%d" % i)
            for i in range(1, 5)]
    out += [("talk " + d, "playdialoguenode_" + d.lower()) for d in UNLOCK_DIALOGUES]
    out += [("placed " + p, "placeable_slbuildingpart:bp_" + p) for p in PLACED_PARTS]
    out += [("unlock " + p, "unlock_slbuildingpart:bp_" + p) for p in NAMED_UNLOCKS]
    seen, res = set(), []
    for n, k in out:
        if k not in seen:
            seen.add(k); res.append((n, k))
    return res


def schematics_status(text):
    """(learned, total) schematic entries present in the save's story log."""
    nar = _narrative(text)
    if not nar:
        return 0, len(schematic_keys())
    keys = _task_map(nar[2])[0]
    return sum(1 for _n, k in schematic_keys() if k in keys), len(schematic_keys())


def unlock_schematics(text):
    """Add the item entries that unlock every crafting recipe. Returns (new text, added)."""
    return _add_story_keys(text, schematic_keys(), "schematics")


def _add_story_keys(text, want, what):
    nar = _narrative(text)
    if not nar:
        raise SystemExit(f"This save has no story log, so {what} can't be unlocked in it.")
    a, z, b = nar
    keys, size_pos, count_pos, end = _task_map(b)
    add = [(n, k) for n, k in want if k not in keys]
    if not add:
        return text, 0
    blob = b"".join(struct.pack("<i", len(k) + 1) + k.encode() + b"\0" + struct.pack("<i", 1)
                    for _n, k in add)
    nb = bytearray(b[:end] + blob + b[end:])
    struct.pack_into("<q", nb, size_pos, struct.unpack_from("<q", nb, size_pos)[0] + len(blob))
    struct.pack_into("<i", nb, count_pos, struct.unpack_from("<i", nb, count_pos)[0] + len(add))
    s = "".join(chr(x + 1) for x in nb)
    return text[:a] + json.dumps(s, ensure_ascii=False)[1:-1] + text[z:], len(add)


def resolve_faction(name, extra=None):
    if (name or "").startswith("/Game/"):
        return name
    key = re.sub(r"[^a-z0-9]", "", (name or "").lower())
    hit = [r for r in faction_choices(extra)
           if re.sub(r"[^a-z0-9]", "", pretty_faction(r[1]).lower()) == key]
    if len(hit) != 1:
        raise SystemExit("Faction must be one of: " + ", ".join(
            pretty_faction(r[1]) for r in faction_choices(extra)))
    return hit[0][1]


# --------------------------------------------------------------------- main
def cmd_worldinfo(text):
    w = world_info(text)
    print(f"World: {w['name']}   game {w['game']}   saved {w['saved']}")
    print(f"Season:  {pretty_world_asset(w['season'] or '?')}")
    print(f"Weather: {pretty_world_asset(w['weather'] or '?')}")
    if w["day_started"] is not None:
        print(f"Time of day (assuming {DEFAULT_DAY_LENGTH:.0f} s days starting at 00:00): "
              f"{fmt_hhmm(time_of_day(text))}  [guess; see 'settime --help']")
    print(f"Dropped items on the ground: {w['dropped']}")
    print(f"Buildings you placed: {w['built']}")
    print(f"Harvested resources waiting to come back: {w['resources']} "
          f"(+{w['respawning']} timers, {w['destroyed']} berries/pickups)")
    print(f"Hives saved: {w['hives']}")
    full = [c for c in w["containers"] if c["items"]]
    print(f"Containers: {len(w['containers'])} saved, {len(full)} with items")


def cmd_show(kind, text):
    j = json.loads(text)
    print(f"{kind}   game {j.get('GameVersion')}   saved {j.get('TimeSaved')}")
    if kind != "SMALLAND_PLAYER":
        return cmd_worldinfo(text)
    print("Player:", j.get("PlayerName"))
    S = j["Serialize"]
    for v in S.values():
        if isinstance(v, dict) and "Level" in v and "Attributes" in v:
            a = v["Attributes"]
            print(f"Level {v['Level']}  XP {v['XP']}  " + "  ".join(
                f"{k.split('_')[-1][:3]} {x}" for k, x in a.items()))
    for v in j["PlayerCharacter"]["Serialize"].values():
        print(f"Health {v.get('Health')}  Energy {v.get('Energy')}  "
              f"Food {v.get('Food')}")
    fi = faction_info(text)
    if fi:
        act = next((e for p, e, ac in faction_standings(text) if ac), None)
        print(f"Faction: {fi['name']}   Tier: {tier_name(act) or 1}   "
              f"Contribution points: {fi['cp']}")
    print(f"\n{'ID':>8}  {'ITEM':32} {'WHERE':9} VALUE")
    for r in items(text):
        val = (f"x{r['qty']}" if r["qty"] is not None else
               f"durability {r['dur']}" if r["dur"] is not None else "")
        print(f"{r['id']:>8}  {r['name']:32} {r['where']:9} {val}")


def main():
    ap = argparse.ArgumentParser(description="Smalland save editor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name, args in [("show", ["file"]), ("set", ["file", "stat", "value"]),
                       ("qty", ["file", "item", "value"]),
                       ("dur", ["file", "item", "value"]),
                       ("encampment", ["file"]), ("companions", ["file"]),
                       ("revive", ["file", "creature"]), ("delcompanion", ["file", "creature"]),
                       ("dupcompanion", ["file", "creature"]),
                       ("setcolor", ["file", "creature"]),
                       ("addtrait", ["file", "creature", "trait"]),
                       ("worldinfo", ["file"]), ("setseason", ["file", "season"]),
                       ("setweather", ["file", "weather"]), ("settime", ["file", "time"]),
                       ("faction", ["file"]), ("tiers", ["file"]), ("unlocktier2", ["file", "faction"]),
                       ("unlocktier3", ["file", "faction"]),
                       ("setcp", ["file", "points"]),
                       ("spells", ["file"]), ("unlockspells", ["file"]), ("schematics", ["file"]), ("unlockschematics", ["file"]),
                       ("setfaction", ["file", "faction"]),
                       ("erasedrops", ["file"]), ("refreshresources", ["file"]),
                       ("deltrait", ["file", "creature", "trait"]),
                       ("add", ["file", "species"]),
                       ("additem", ["file", "item"]), ("delitem", ["file", "item"]),
                       ("export", ["file", "json"]),
                       ("import", ["file", "json"])]:
        p = sub.add_parser(name)
        for a in args:
            p.add_argument(a)
        if name in ("setseason", "setweather", "settime", "erasedrops", "refreshresources",
                    "setcp", "setfaction", "unlocktier2", "unlocktier3", "unlockspells", "unlockschematics", "set", "qty", "dur", "import", "encampment", "revive", "delcompanion",
                    "dupcompanion", "setcolor", "addtrait", "deltrait", "add",
                    "additem",
                    "delitem"):
            p.add_argument("-o", "--output")
        if name == "setcolor":
            p.add_argument("colors", nargs="+", metavar="COLOR",
                           help="three colors like #CD5129 #FF8566 #FFA891, or 'default'")
        if name == "setweather":
            p.add_argument("--minutes", default="20")
        if name == "settime":
            p.add_argument("--day-length", default=str(DEFAULT_DAY_LENGTH),
                           help="seconds in one game day (a guess by default)")
            p.add_argument("--start-hour", default="0",
                           help="clock hour a day starts at (default 0)")
            p.add_argument("--now", default=None, metavar="HH:MM",
                           help="calibrate: the game clock read this when the save was made")
        if name == "additem":
            p.add_argument("--qty", default="1")
        if name == "add":
            p.add_argument("--level", default=None, help="default: base level + 1")
            p.add_argument("--base", default="0", help="base level")
            p.add_argument("--quality", default="common",
                           help="common, fine, pure or legendary")
            p.add_argument("--name", default="", help="nickname")
            p.add_argument("--to", choices=["party", "stable"], default=None)
            p.add_argument("--color", choices=sorted(CREATURE_COLORS), default=None,
                           help="gecko only: rust")
        if name in ("qty", "dur"):
            p.add_argument("--first", action="store_true",
                           help="only change the first matching stack")
    a = ap.parse_args()

    kind, text = load(a.file)
    out = getattr(a, "output", None) or a.file

    if a.cmd == "show":
        return cmd_show(kind, text)
    world_cmds = ("worldinfo", "setseason", "setweather", "settime", "erasedrops",
                  "refreshresources")
    if a.cmd in world_cmds and kind != WORLD_KIND:
        raise SystemExit("That command is for world (.wld) files.")
    if a.cmd in ("faction", "tiers", "unlocktier2", "unlocktier3", "setcp",
                  "setfaction", "spells", "unlockspells", "schematics", "unlockschematics") \
            and kind != "SMALLAND_PLAYER":
        raise SystemExit("That command is for character (.plr) files.")
    if a.cmd == "spells":
        for n, ok in spells_status(text):
            print(f"{n:22} {'learned' if ok else 'not learned'}")
        return
    if a.cmd == "unlockspells":
        text, n = unlock_spells(text)
        if not n:
            return print("Every spell is already learned; nothing changed.")
        write(a.file, kind, text, out, a.file)
        return print(f"Unlocked {n} spell(s); saved to {out}")
    if a.cmd == "schematics":
        have, tot = schematics_status(text)
        return print(f"Schematic entries in the story log: {have} of {tot}")
    if a.cmd == "unlockschematics":
        text, n = unlock_schematics(text)
        if not n:
            return print("Every schematic is already unlocked; nothing changed.")
        write(a.file, kind, text, out, a.file)
        return print(f"Unlocked {n} schematic entries; saved to {out}")
    if a.cmd == "faction":
        fi = faction_info(text)
        if not fi:
            raise SystemExit("This save has no faction record yet.")
        return print(f"Faction: {fi['name']}   Contribution points: {fi['cp']}")
    if a.cmd == "tiers":
        for p, e, act in faction_standings(text):
            t = tier_name(e)
            print(f"{pretty_faction(p):10} {'(your faction)' if act else '':15} "
                  + (f"tier {t}  xp {e.get('XP')}" if t else
                     ("tier 1" if act else "no record")))
        return
    if a.cmd in ("unlocktier2", "unlocktier3"):
        n = 2 if a.cmd == "unlocktier2" else 3
        path = resolve_faction(a.faction, factions_in_save(text))
        text = unlock_tier(text, path, n)
        write(a.file, kind, text, out, a.file)
        return print(f"{pretty_faction(path)} set to tier {n}; saved to {out}")
    if a.cmd == "setcp":
        text = set_cp(text, a.points)
        write(a.file, kind, text, out, a.file)
        return print(f"Contribution points set to {parse_cp(a.points)}; saved to {out}")
    if a.cmd == "setfaction":
        path = resolve_faction(a.faction, factions_in_save(text))
        text = set_faction(text, path)
        write(a.file, kind, text, out, a.file)
        return print(f"Faction set to {pretty_faction(path)}; saved to {out}")
    if a.cmd == "worldinfo":
        return cmd_worldinfo(text)
    if a.cmd == "setseason":
        names = {n.lower(): season_path(n) for n in SEASON_NAMES}
        path = names.get(a.season.lower(), a.season)
        text = set_season(text, path)
        write(a.file, kind, text, out, a.file)
        return print(f"Season set to {pretty_world_asset(path)}; saved to {out}")
    if a.cmd == "setweather":
        path = weather_lookup(a.weather)
        text = set_weather(text, path, a.minutes)
        write(a.file, kind, text, out, a.file)
        return print(f"Weather set to {pretty_world_asset(path)} for {a.minutes} minutes; "
                     f"saved to {out}")
    if a.cmd == "settime":
        d = float(a.day_length)
        start = float(a.start_hour)
        if a.now:
            start = calibrate_start_hour(text, parse_hhmm(a.now), d)
            print(f"Calibrated: a day starts at {fmt_hhmm(start)} on the game clock "
                  f"(use --start-hour {start:.4f} next time).")
        text = set_time_of_day(text, parse_hhmm(a.time), d, start)
        write(a.file, kind, text, out, a.file)
        return print(f"Time of day set to {fmt_hhmm(parse_hhmm(a.time))} (day length "
                     f"{d:.0f} s, day starts {fmt_hhmm(start)}); saved to {out}")
    if a.cmd == "erasedrops":
        text, n = erase_dropped(text)
        write(a.file, kind, text, out, a.file)
        return print(f"Removed {n} dropped items; saved to {out}")
    if a.cmd == "refreshresources":
        text, c = refresh_resources(text)
        write(a.file, kind, text, out, a.file)
        return print(f"Reset {c['resources']} harvested resources, {c['timers']} respawn "
                     f"timers and {c['destroyed']} pickups; saved to {out}")
    if a.cmd == "companions":
        for c in list_companions(text):
            state = ("DOWN" if c["down"] else "ok") + ", " + c["behaviour"]
            print(f'{c["id"]:>8}  {c["label"]:34} Lv {c["level"]}/{c["max_level"]}  '
                  f'base {c["base"]}  {QUALITY_NAMES[c["quality"]]:9}  {c["origin"]:4} '
                  f'HP {c["health"]}  bond {c["bond"]}  res {c["resilience"]}  [{state}]')
        return
    if a.cmd == "additem":
        if a.item.startswith("/Game/"):
            cls = a.item
        else:
            hit = [c for c in item_choices(items_in_save(text))
                   if a.item.lower() == c[0].lower()] or \
                  [c for c in item_choices(items_in_save(text))
                   if a.item.lower() in c[0].lower()]
            if len(hit) != 1:
                raise SystemExit("Item must match exactly one known item (%d matched). "
                                 "Or give a full /Game/Items/... name." % len(hit))
            cls = hit[0][2]
        text, new_id, notes = add_item(text, cls, a.qty)
        write(a.file, kind, text, out, a.file)
        return print(f"Added {item_label(cls)} (id {new_id}), "
                     f"{inventory_count(text)}/{INVENTORY_SLOTS} slots used. "
                     + " ".join(notes) + f" Saved to {out}")
    if a.cmd == "delitem":
        rows = items(text)
        hit = [r for r in rows if r["id"] == a.item] or \
              [r for r in rows if r["name"].lower() == a.item.lower() and r["where"] == "inventory"]
        if len(hit) != 1:
            raise SystemExit("Item matched %d entries. Use 'show' and pass the item's id." % len(hit))
        text = delete_item(text, hit[0]["id"])
        write(a.file, kind, text, out, a.file)
        return print(f"Deleted {hit[0]['name']} (id {hit[0]['id']}), "
                     f"{inventory_count(text)}/{INVENTORY_SLOTS} slots used. Saved to {out}")
    if a.cmd == "add":
        choices = species_choices(species_in_save(text))
        if a.species.startswith("/Game/"):
            hit = [(a.species.rsplit("/", 1)[-1], a.species, None)]
        else:
            hit = [c for c in choices if a.species.lower() in c[0].lower()]
        if len(hit) != 1:
            raise SystemExit("Species must match exactly one of: " +
                             ", ".join(c[0] for c in choices) +
                             " (or give a full /Game/Pawns/... name)")
        text, where, notes = add_companion(text, hit[0][1], a.level, a.name,
                                           hit[0][2], a.to, a.color, a.base,
                                           a.quality)
        write(a.file, kind, text, out, a.file)
        return print(f"{hit[0][0]}: " + " ".join(notes) + f"  Saved to {out}")
    if a.cmd == "revive":
        hits = [c for c in list_companions(text)
                if c["id"] == a.creature or a.creature.lower() in c["name"].lower()]
        if len(hits) != 1:
            raise SystemExit("Name or id matched %d companions. Use 'companions' to "
                             "see the list." % len(hits))
        text = revive_companion(text, hits[0]["id"])
        write(a.file, kind, text, out, a.file)
        return print(f'Revived {hits[0]["name"]}; saved to {out}')
    if a.cmd in ("addtrait", "deltrait"):
        hits = [c for c in list_companions(text)
                if c["id"] == a.creature or a.creature.lower() in c["name"].lower()
                or a.creature.lower() in c["nickname"].lower()]
        if len(hits) != 1:
            raise SystemExit("Name or id matched %d companions. Use 'companions' to "
                             "see the list." % len(hits))
        tp = resolve_trait(a.trait, traits_in_save(text))
        text = (add_trait if a.cmd == "addtrait" else remove_trait)(text, hits[0]["id"], tp)
        write(a.file, kind, text, out, a.file)
        return print(f'{hits[0]["label"]}: ' + ("added " if a.cmd == "addtrait"
                     else "removed ") + f"{pretty_trait(tp)}; saved to {out}")
    if a.cmd == "setcolor":
        hits = [c for c in list_companions(text)
                if c["id"] == a.creature or a.creature.lower() in c["name"].lower()
                or a.creature.lower() in c["nickname"].lower()]
        if len(hits) != 1:
            raise SystemExit("Name or id matched %d companions. Use 'companions' to "
                             "see the list." % len(hits))
        cols = None if a.colors == ["default"] else colors_from_hex(a.colors)
        text = set_creature_color(text, hits[0]["id"], cols)
        write(a.file, kind, text, out, a.file)
        return print(f'{hits[0]["label"]}: colors ' +
                     ("reset to default" if cols is None else "set") + f"; saved to {out}")
    if a.cmd == "dupcompanion":
        hits = [c for c in list_companions(text)
                if c["id"] == a.creature or a.creature.lower() in c["name"].lower()
                or a.creature.lower() in c["nickname"].lower()]
        if len(hits) != 1:
            raise SystemExit("Name or id matched %d companions. Use 'companions' to "
                             "see the list." % len(hits))
        text, new_id, where, notes = duplicate_companion(text, hits[0]["id"])
        write(a.file, kind, text, out, a.file)
        return print(f'Duplicated {hits[0]["label"]} (new id {new_id}, in your {where}). '
                     + " ".join(notes) + f"  Saved to {out}")
    if a.cmd == "delcompanion":
        hits = [c for c in list_companions(text)
                if c["id"] == a.creature or a.creature.lower() in c["name"].lower()
                or a.creature.lower() in c["nickname"].lower()]
        if len(hits) != 1:
            raise SystemExit("Name or id matched %d companions. Use 'companions' to "
                             "see the list." % len(hits))
        text = delete_companion(text, hits[0]["id"])
        write(a.file, kind, text, out, a.file)
        return print(f'Deleted {hits[0]["label"]}; saved to {out}')
    if a.cmd == "encampment":
        text = send_to_encampment(text)
        write(a.file, kind, text, out, a.file)
        return print("Position set so the game relocates you to your encampment "
                     f"on load. Saved to {out}")
    if a.cmd == "export":
        open(a.json, "w", encoding="utf-8").write(
            json.dumps(json.loads(text), indent=1, ensure_ascii=False))
        return print(f"Exported to {a.json}")
    if a.cmd == "import":
        new = json.dumps(json.load(open(a.json, encoding="utf-8")),
                         separators=(",", ":"), ensure_ascii=False)
        write(a.file, kind, new, out, a.file)
        return print(f"Imported {a.json} -> {out}")

    if a.cmd == "set":
        text, old = set_stat(text, a.stat, a.value)
        print(f"{a.stat}: {old} -> {a.value}")
    else:
        field, as_int = ("Quantity", True) if a.cmd == "qty" else ("Durability", False)
        rows = pick(items(text), a.item, "qty" if a.cmd == "qty" else "dur")
        if len({r["name"] for r in rows}) > 1 and a.item.lower() != "all":
            print("That matches several different items, so be more specific "
                  "(or use an Id):")
            for r in rows:
                print(f"  {r['id']:>8}  {r['name']}")
            sys.exit(1)
        if a.first:
            rows = rows[:1]
        for r in rows:
            text, old = set_item_field(text, r["id"], field, a.value, as_int)
            new = a.value
            if field == "Quantity":
                new, capped = cap_quantity(a.value)
                if capped:
                    new = f"{new} (one slot holds at most {MAX_STACK})"
            print(f"{r['name']} ({r['id']}): {old} -> {new}")

    write(a.file, kind, text, out, a.file)
    print("Saved to", out)


if __name__ == "__main__":
    main()
