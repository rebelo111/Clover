#!/usr/bin/env python3
"""
Smalland Save Editor (GUI)
Needs smalland_edit.py in the same folder. Run:  python smalland_gui.py
Open your .plr (character) file, change values, then press Save.
A .bak backup of the original is made the first time you save.
Close the game before editing.

Tabs:
  Character  - stats, items, and "TP to Encampment"
  Companions - your tamed creatures (level, attributes, resilience, bond, revive)
"""
import json
import os
import re
import sys
import base64
import tkinter as tk
import zipfile
from tkinter import colorchooser, filedialog, messagebox, simpledialog, ttk

import smalland_edit as se

STATS = [("Health", "health"), ("Energy", "energy"), ("Food", "food"),
         ("Level", "level"), ("XP", "xp"),
         ("Strength", "strength"), ("Dexterity", "dexterity"),
         ("Constitution", "constitution"), ("Endurance", "endurance"),
         ("Intelligence", "intelligence")]

# Companion edit fields: (key, label). Attribute keys match se.ANIMAL_ATTRS names.
COMP_FIELDS = [("name", "Nickname"), ("quality", "Quality"), ("base", "Base Level"),
               ("level", "Level"), ("max", "Max Level"),
               ("Health", "Health attribute"), ("Stamina", "Stamina attribute"),
               ("Damage", "Damage attribute"), ("Speed", "Speed attribute"),
               ("available", "Available points"),
               ("resilience", "Resilience (0-100)"), ("bond", "Bond (0-100)"),
               ("health", "Current health")]
ATTR_KEYS = [n for n, _ in se.ANIMAL_ATTRS]


# The clover icon (PNG at several sizes, base64) for the window and taskbar. It is
# embedded here so the one-file exe needs no extra file next to it.
ICON_PNGS = (
    (
    "iVBORw0KGgoAAAANSUhEUgAAABAAAAAQCAYAAAAf8/9hAAAC2ElEQVR42oVSS0hUYRT+zn8f83CcpsypLAzygWhY"
    "GvTyMZLRJmgRKLUQjKBaGLVo0SYv7YJaBwVB4c7ZtMxFCyNoKnRSwpI0GZucapyHM3de9869p4UNaBh9q8Ph+873"
    "ncMhbAYBYM9Qe7e/bU9nbik9K8syPAe2t2fm49Oxx29fVzgVgVwpBsYHpOBg0Np/KzB8qKf5iXeHR8zvjKJgGHD4"
    "XHB4VVv1Bi5HHkw+rXArjgAAZiYaHBTHTvHHkz1tLWW9ZM4urygpPQcCTLnKoeS/r33+9MZ9EOPjNogYAMSmBYJB"
    "K1ssJsKLy5he/CaSySxg2qAKjyiBYNDiDRJRSUFEXH+zuysf05fi0STrpgH6k48kCUaywIWYvlQ7cryL/rgDIIKm"
    "Cdy9i8Y7/U+rm2qGuGyj8EMvs83s9FcpRITCT90EETl3V8nVHjdS8/GxudEXw5qmrbvXXTvR4T+6d5okstliEopE"
    "ZrYEI1UEM8NR44JUpcIlZO5srufVtC5ejL3qXBubDQsAUByKkyQBthkAqKwbABEUrwrZrYCIYGRLcKoyKULAAkO4"
    "HM71G2iaiDyPhHPRtZBQZWFZtm0zQ3bLsMs2g8CSW4EkBNLZvD0TjYm5qa+h1MT7MDRN0Pr9wNyww9s60vW25WB9"
    "ExsWIvEEldIlQQQoXgdsy7Ykh4Lcr+yX+YdvjtFiKsPMJABw72hAxkIyY2RLoZ27fFJTnZ/8dTWipBcj5by5IJwy"
    "SJCQq1WJc2YIC8lM72ivDIAlAIj0RYA+jfLvQ9OW4A5Lge/ncnJ5ZSZ2URjWrORWzzNzohDNvMuEV2/oA1eyETxj"
    "TIKxJQ57agGoANByu7+m5f7ZxL7r3YGtqJs/kUHMTPRBjxPBaNUG1M/3XiYkiSa2HfBdAoAjj44o/x5AYCJiZhAz"
    "aA7BMhhUSBY1gC40aGcap65OmdD+0v0HBAAN2ulzjVpg38YeAPwGIVZJglEBcUwAAAAASUVORK5CYII="
    ),
    (
    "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"
    ),
    (
    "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"
    "ysq4AAAAAElFTkSuQmCC"
    ),
    (
    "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"
    ),
    (
    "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"
    ),
)


def _app_dir():
    """The folder the editor runs from: next to the exe, or next to this script."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def _folder_writable(folder):
    probe = os.path.join(folder, ".smalland_write_test")
    try:
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return True
    except OSError:
        return False


def data_file(name):
    """Where a settings file lives: next to the editor, so it travels with the exe.

    The names have no leading dot, so Windows doesn't hide them. If that folder can't
    be written to (e.g. Program Files), the user folder is used instead. A file from an
    older version (same name with a leading dot, next to the editor or in the user
    folder) is copied to the new name the first time; the old copy is left alone."""
    home_dir = os.path.expanduser("~")
    base = _app_dir()
    if not _folder_writable(base):
        return os.path.join(home_dir, name)
    here = os.path.join(base, name)
    if not os.path.exists(here):
        for old in (os.path.join(base, "." + name), os.path.join(home_dir, "." + name),
                    os.path.join(home_dir, name)):
            if os.path.exists(old):
                try:
                    import shutil
                    shutil.copyfile(old, here)
                except OSError:
                    return old
                break
    return here


SPECIES_FILE = data_file("smalland_editor_species.json")


def load_species():
    try:
        with open(SPECIES_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_species(d):
    try:
        with open(SPECIES_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


COLORS_FILE = data_file("smalland_editor_colors.json")
COLOR_LABELS = [("MC_R", "Color 1"), ("MC_G", "Color 2"), ("MC_B", "Color 3")]


def load_color_presets():
    """Your own saved color presets: {name: {"MC_R": n, "MC_G": n, "MC_B": n}}."""
    try:
        with open(COLORS_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        out = {}
        for name, c in raw.items():
            try:
                out[str(name)] = {k: int(c[k]) for k in se.COLOR_KEYS}
            except (KeyError, TypeError, ValueError):
                pass
        return out
    except Exception:
        return {}


def save_color_presets(d):
    try:
        with open(COLORS_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


TRAITS_FILE = data_file("smalland_editor_traits.json")


def load_traits():
    try:
        with open(TRAITS_FILE, encoding="utf-8") as f:
            return [x for x in json.load(f) if se.valid_trait_path(x)]
    except Exception:
        return []


def save_traits(lst):
    try:
        with open(TRAITS_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(lst), f, indent=1)
    except OSError:
        pass


WORLD_FILE = data_file("smalland_editor_world.json")


def load_world_settings():
    """Day length and clock calibration, plus season/weather names seen in your worlds."""
    d = {"day_length": se.DEFAULT_DAY_LENGTH, "start_hour": 0.0, "calibrated": False,
         "seasons": [], "weathers": []}
    try:
        with open(WORLD_FILE, encoding="utf-8") as f:
            raw = json.load(f)
        if float(raw.get("day_length", 0)) > 0:
            d["day_length"] = float(raw["day_length"])
        d["start_hour"] = float(raw.get("start_hour", 0.0)) % 24
        d["calibrated"] = bool(raw.get("calibrated", False))
        for k in ("seasons", "weathers"):
            d[k] = [x for x in raw.get(k, [])
                    if isinstance(x, str) and se.ASSET_PATH_RE.match(x)]
    except Exception:
        pass
    return d


def save_world_settings(d):
    try:
        with open(WORLD_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1)
    except OSError:
        pass


ITEMS_FILE = data_file("smalland_editor_items.json")


def load_items():
    try:
        with open(ITEMS_FILE, encoding="utf-8") as f:
            return [x for x in json.load(f) if se.valid_item_path(x)]
    except Exception:
        return []


def save_items(lst):
    try:
        with open(ITEMS_FILE, "w", encoding="utf-8") as f:
            json.dump(sorted(lst), f, indent=1)
    except OSError:
        pass


ITEMNAMES_FILE = data_file("smalland_editor_itemnames.json")


def load_item_names():
    try:
        with open(ITEMNAMES_FILE, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def save_item_names(d):
    try:
        with open(ITEMNAMES_FILE, "w", encoding="utf-8") as f:
            json.dump(d, f, indent=1, sort_keys=True, ensure_ascii=False)
        return True
    except OSError:
        return False


def read_stats(text):
    j = json.loads(text)
    out = {}
    for v in j["Serialize"].values():
        if isinstance(v, dict) and "Level" in v and "Attributes" in v:
            out["level"], out["xp"] = v["Level"], v.get("XP")
            for k, x in v["Attributes"].items():
                out[k.split("_")[-1].lower()] = x
    for v in j["PlayerCharacter"]["Serialize"].values():
        out["health"] = v.get("Health")
        out["energy"] = v.get("Energy")
        out["food"] = v.get("Food")
    return out


def show_num(v):
    if v is None:
        return ""
    if isinstance(v, float) and v != int(v):
        return f"{v:.2f}"
    return str(int(v))


# ------------------------------------------------------------------ look
# Dark wood, moss green and gold, like the forest the game is set in.
PALETTE = {"bg": "#2a1d12", "panel": "#3a2819", "card": "#1f150d", "text": "#f1e3c6",
           "muted": "#b9a37c", "accent": "#6fa83a", "accent_dark": "#4f8a2a",
           "gold": "#e3b95b", "line": "#6a4c2e", "header": "#1b120a", "plank": "#4a3320",
           "plank_hi": "#5d4229", "bad": "#ff8a78", "good": "#97d86a"}


def apply_theme(root):
    """Give the plain ttk widgets a wood-and-moss look. If anything about it fails (an old
    Tk, a missing theme) the editor simply keeps its normal look."""
    p = PALETTE
    try:
        st = ttk.Style(root)
        st.theme_use("clam")
        root.configure(bg=p["bg"])
        for pat, opts in (("*Listbox", {"background": p["card"], "foreground": p["text"],
                                        "selectBackground": p["accent_dark"],
                                        "selectForeground": "#ffffff"}),
                          ("*Text", {"background": p["card"], "foreground": p["text"]}),
                          ("*TCombobox*Listbox", {"background": p["card"], "foreground": p["text"],
                                                  "selectBackground": p["accent_dark"]})):
            for k, v in opts.items():
                root.option_add(pat + "." + k, v)
        base, bold = ("Segoe UI", 10), ("Segoe UI Semibold", 10)
        st.configure(".", background=p["bg"], foreground=p["text"], font=base,
                     bordercolor=p["line"], lightcolor=p["bg"], darkcolor=p["bg"],
                     focuscolor=p["gold"], troughcolor=p["card"], insertcolor=p["text"])
        st.configure("TFrame", background=p["bg"])
        st.configure("TLabel", background=p["bg"], foreground=p["text"])
        st.configure("TLabelframe", background=p["bg"], bordercolor=p["line"], relief="solid",
                     borderwidth=1)
        st.configure("TLabelframe.Label", background=p["bg"], foreground=p["gold"],
                     font=("Georgia", 11, "bold"))
        st.configure("TButton", padding=(12, 5), background=p["plank"], foreground=p["text"],
                     borderwidth=1, relief="flat", bordercolor=p["line"])
        st.map("TButton", background=[("disabled", "#2f2216"), ("pressed", p["accent_dark"]),
                                      ("active", p["plank_hi"])],
               foreground=[("disabled", "#7d6b50")])
        st.configure("Accent.TButton", background=p["accent_dark"], foreground="#ffffff",
                     font=bold, padding=(18, 5), bordercolor=p["accent"])
        st.map("Accent.TButton", background=[("disabled", "#3b4a2a"), ("pressed", "#3d6f20"),
                                             ("active", p["accent"])],
               foreground=[("disabled", "#8c977c")])
        st.configure("Nav.TButton", background=p["plank"], foreground=p["text"], anchor="w",
                     padding=(16, 11), font=("Georgia", 11, "bold"), bordercolor=p["line"])
        st.map("Nav.TButton", background=[("disabled", "#2f2216"), ("active", p["plank_hi"])],
               foreground=[("disabled", "#7d6b50")])
        st.configure("NavOn.TButton", background="#3f5a24", foreground="#ffffff", anchor="w",
                     padding=(16, 11), font=("Georgia", 11, "bold"), bordercolor=p["accent"])
        st.map("NavOn.TButton", background=[("active", "#4a6a2a")])
        st.configure("Nav.TFrame", background=p["panel"])
        st.configure("TEntry", fieldbackground=p["card"], foreground=p["text"], padding=3,
                     bordercolor=p["line"], insertcolor=p["text"])
        st.map("TEntry", fieldbackground=[("disabled", "#2a1f15")],
               foreground=[("disabled", "#7d6b50")])
        st.configure("TCombobox", fieldbackground=p["card"], foreground=p["text"], padding=3,
                     arrowcolor=p["gold"], background=p["plank"], selectbackground=p["card"],
                     selectforeground=p["text"])
        st.map("TCombobox", fieldbackground=[("readonly", p["card"]), ("disabled", "#2a1f15")],
               foreground=[("disabled", "#7d6b50")])
        st.configure("TSpinbox", fieldbackground=p["card"], foreground=p["text"],
                     arrowcolor=p["gold"])
        st.configure("TCheckbutton", background=p["bg"], foreground=p["text"])
        st.configure("TRadiobutton", background=p["bg"], foreground=p["text"])
        st.map("TCheckbutton", background=[("active", p["bg"])])
        st.map("TRadiobutton", background=[("active", p["bg"])])
        st.configure("TScrollbar", background=p["plank"], troughcolor=p["card"],
                     arrowcolor=p["gold"], bordercolor=p["line"])
        st.configure("TNotebook", background=p["bg"], borderwidth=0)
        st.configure("Hidden.TNotebook", background=p["bg"], borderwidth=0, tabmargins=0)
        st.layout("Hidden.TNotebook.Tab", [])          # the side menu replaces the tabs
        st.configure("TNotebook.Tab", padding=(16, 7), background=p["plank"],
                     foreground=p["muted"], font=bold, borderwidth=0)
        st.map("TNotebook.Tab", background=[("selected", p["panel"]), ("active", p["plank_hi"])],
               foreground=[("selected", p["gold"])])
        st.configure("Treeview", background=p["card"], fieldbackground=p["card"],
                     foreground=p["text"], rowheight=26, bordercolor=p["line"], borderwidth=1)
        st.map("Treeview", background=[("selected", p["accent_dark"])],
               foreground=[("selected", "#ffffff")])
        st.configure("Treeview.Heading", background=p["plank"], foreground=p["gold"],
                     font=("Georgia", 10, "bold"), relief="flat", padding=(6, 5))
        st.configure("Status.TLabel", background=p["header"], foreground=p["good"],
                     padding=(12, 6))
        st.configure("Header.TFrame", background=p["header"])
        st.configure("Title.TLabel", background=p["header"], foreground=p["gold"],
                     font=("Georgia", 26, "bold"))
        st.configure("Subtitle.TLabel", background=p["header"], foreground=p["muted"],
                     font=("Georgia", 11, "italic"))
        st.configure("Chip.TLabel", background=p["panel"], foreground=p["good"],
                     font=bold, padding=(12, 5))
        return True
    except Exception:
        return False


ICON_ZIP = "clover_icons.zip"       # item pictures, next to the editor (optional)


def _norm_name(text):
    return re.sub(r"[^a-z0-9]", "", text.lower())


ICON_ALIASES = {"grenadebase": "stinkbomb"}        # Grenade Base uses the Stink Bomb data/icon


class IconStore:
    """Item pictures from clover_icons.zip. Everything about it is optional: with no zip
    (or a broken one) the grid shows coloured tiles with the item's initials instead."""

    def __init__(self):
        self.index = {}
        self.names = {}
        self.zf = None
        self.cache = {}
        try:
            cands = []
            mp = getattr(sys, "_MEIPASS", None)
            if mp:
                cands.append(os.path.join(mp, ICON_ZIP))
            base = _app_dir()
            cands += [os.path.join(base, ICON_ZIP), os.path.join(base, "_internal", ICON_ZIP)]
            for c in cands:
                if os.path.isfile(c):
                    self.zf = zipfile.ZipFile(c)
                    self.index = json.loads(self.zf.read("index.json").decode("utf-8"))
                    for n in self.zf.namelist():
                        if n.endswith(".png"):
                            self.names[_norm_name(n[:-4])] = n[:-4]
                    break
        except Exception:
            self.zf = None
            self.index = {}

    def key_for(self, cls):
        if cls in self.index:
            return self.index[cls]
        base = re.sub(r"^BPI_|_C$", "", cls.rsplit(".", 1)[-1])
        n = _norm_name(base)
        n = ICON_ALIASES.get(n, n)                      # items that borrow another item's icon
        egg = re.match(r"^Egg_?(\w+)$", base)          # Egg_Gecko -> IncubatedEgg_Gecko
        extra = (_norm_name("IncubatedEgg_" + egg.group(1)),) if egg else ()
        for cand in (n, _norm_name(re.sub(r"^Con_", "", base))) + extra + (
                     n.replace("crystallized", "crystalized"),
                     n.replace("crystalized", "crystallized")):
            for tail in ("", "1", "2", "3"):          # some icon files end in _1, _2...
                if cand + tail in self.names:
                    return self.names[cand + tail]
        return None

    def get(self, cls):
        """A tk.PhotoImage for the item type, or None."""
        key = self.key_for(cls)
        if not key or self.zf is None:
            return None
        if key not in self.cache:
            try:
                data = base64.b64encode(self.zf.read(key + ".png")).decode("ascii")
                self.cache[key] = tk.PhotoImage(data=data)
            except Exception:
                self.cache[key] = None
        return self.cache[key]


GRID_COLS = 8
SLOT = 64
VIEW_H = 300             # the grid is as tall as its slots, up to this; it scrolls past that


class InventoryGrid:
    """The inventory as a grid of item pictures. Click a slot to select it (the quantity
    box, Delete and Rename work on it); click an empty slot to add an item."""

    def __init__(self, app, parent):
        self.app = app
        self.icons = IconStore()
        self.rows = {}              # item id -> row dict
        self.hit = []               # (x0, y0, x1, y1, item id or None)
        self.selected = None
        self.hover = tk.StringVar(value="")
        self.wrap = ttk.Frame(parent)
        self.slot = SLOT
        self.last_rows = []
        self.canvas = tk.Canvas(self.wrap, width=GRID_COLS * SLOT + 8, height=VIEW_H,
                                bg=PALETTE["card"], highlightthickness=1,
                                highlightbackground=PALETTE["line"], takefocus=1)
        self.bar = ttk.Scrollbar(self.wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=self.bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.bar.pack(side="left", fill="y")
        self.canvas.bind("<Configure>", self.on_size)
        self.canvas.bind("<MouseWheel>", lambda e: self.canvas.yview_scroll(
            -1 if e.delta > 0 else 1, "units"))
        self.canvas.bind("<Button-1>", self.on_click)
        self.canvas.bind("<Double-Button-1>", self.on_double)
        self.canvas.bind("<Motion>", self.on_motion)
        self.canvas.bind("<Leave>", lambda e: self.hover.set(""))
        self.canvas.bind("<Delete>", lambda e: self.app.delete_selected_item())

    def fit(self, width, height, rows):
        """Slot size that makes the whole grid fit the panel."""
        n_inv = max(se.INVENTORY_SLOTS, len([r for r in rows if r["where"] == "inventory"]))
        n_eq = len([r for r in rows if r["where"] == "equipped"])
        need = (n_inv + GRID_COLS - 1) // GRID_COLS + 0.7
        if n_eq:
            need += (n_eq + GRID_COLS - 1) // GRID_COLS + 0.4
        w = max(1, width - 8)
        return max(48, min(int(min(w // GRID_COLS, (height - 10) // need)), 120))

    def on_size(self, e):
        """Grow or shrink the slots so the whole grid fills the panel."""
        try:
            new = self.fit(e.width, e.height, self.last_rows)
            if new != self.slot:
                self.slot = new
                self.draw(self.last_rows, self.selected)
        except Exception:
            pass

    def slot_at(self, x, y):
        for x0, y0, x1, y1, iid in self.hit:
            if x0 <= x < x1 and y0 <= y < y1:
                return iid, (x0, y0, x1, y1)
        return None, None

    def _y(self, e):
        try:
            return self.canvas.canvasy(e.y)       # the grid may be scrolled
        except Exception:
            return e.y

    def on_click(self, e):
        try:
            self.canvas.focus_set()
        except Exception:
            pass
        iid, box = self.slot_at(e.x, self._y(e))
        if box is None:
            return
        if iid is None:
            if self.app.add_item_btn.cget("state") != "disabled":
                self.app.add_item_dialog()
            return
        self.app.select_item(iid)

    def on_double(self, e):
        iid, _ = self.slot_at(e.x, self._y(e))
        if iid is not None:
            self.app.val_entry.focus_set()

    def on_motion(self, e):
        iid, box = self.slot_at(e.x, self._y(e))
        r = self.rows.get(iid)
        if r is None:
            self.hover.set("Empty slot - click to add an item" if box else "")
            return
        bits = [r["name"]]
        if r["qty"] is not None:
            bits.append("x" + show_num(r["qty"]))
        if r["dur"] is not None:
            bits.append("durability " + show_num(r["dur"]))
        bits.append("(equipped)" if r["where"] == "equipped" else "")
        self.hover.set("   ".join(b for b in bits if b))

    def draw(self, rows, selected=None):
        c = self.canvas
        p = PALETTE
        c.delete("all")
        self.hit = []
        self.last_rows = rows
        try:
            if c.winfo_height() > 50:
                self.slot = self.fit(c.winfo_width(), c.winfo_height(), rows)
        except Exception:
            pass
        self.rows = {r["id"]: r for r in rows}
        self.selected = selected if selected in self.rows else None
        inv = [r for r in rows if r["where"] == "inventory"]
        eq = [r for r in rows if r["where"] == "equipped"]
        total = max(se.INVENTORY_SLOTS, len(inv))
        y = 4
        c.create_text(6, y + 6, anchor="w", fill=p["gold"], font=("Georgia", 10, "bold"),
                      text="Inventory")
        y += 18
        y = self._block(inv, total, y)
        if eq:
            y += 6
            c.create_text(6, y + 6, anchor="w", fill=p["gold"], font=("Georgia", 10, "bold"),
                          text="Equipped")
            y += 18
            y = self._block(eq, len(eq), y, empty_adds=False)
        c.configure(scrollregion=(0, 0, GRID_COLS * self.slot + 8, y + 6))

    def _block(self, rows, total, y, empty_adds=True):
        c = self.canvas
        p = PALETTE
        for n in range(total):
            rr, cc = divmod(n, GRID_COLS)
            x0, y0 = 4 + cc * self.slot, y + rr * self.slot
            x1, y1 = x0 + self.slot - 4, y0 + self.slot - 4
            r = rows[n] if n < len(rows) else None
            on = r is not None and r["id"] == self.selected
            c.create_rectangle(x0, y0, x1, y1, fill=p["panel"] if r else p["card"],
                               outline=p["gold"] if on else p["line"], width=3 if on else 1)
            if r is not None:
                img = self.icons.get(r["class"])
                if img is not None:
                    c.create_image((x0 + x1) // 2, (y0 + y1) // 2 - 2, image=img)
                else:
                    c.create_text((x0 + x1) // 2, (y0 + y1) // 2, fill=p["muted"],
                                  font=("Georgia", 14, "bold"),
                                  text="".join(w[0] for w in r["name"].split()[:2]).upper())
                if r["qty"] is not None:
                    c.create_text(x1 - 3, y1 - 2, anchor="se", fill="#ffffff",
                                  font=("Segoe UI", 9, "bold"), text=show_num(r["qty"]))
                self.hit.append((x0, y0, x1, y1, r["id"]))
            elif empty_adds:
                self.hit.append((x0, y0, x1, y1, None))
        return y + ((total + GRID_COLS - 1) // GRID_COLS) * self.slot



class ScrollFrame(ttk.Frame):
    """A frame that scrolls when its contents are taller than the window, so nothing is
    ever cut off. Put the widgets in .inner."""

    def __init__(self, parent):
        super().__init__(parent)
        try:
            self.canvas = tk.Canvas(self, highlightthickness=0, borderwidth=0,
                                    bg=PALETTE["bg"])
            self.inner = ttk.Frame(self.canvas)      # must be a child of the canvas to show
            self.bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
            self.canvas.configure(yscrollcommand=self.bar.set)
            self.bar.pack(side="right", fill="y")
            self.canvas.pack(side="left", fill="both", expand=True)
            self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
            self.inner.bind("<Configure>", lambda _e: self.canvas.configure(
                scrollregion=self.canvas.bbox("all")))
            self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
                self.win, width=e.width))
            for w in (self.canvas, self.inner):     # the wheel works while the pointer is over it
                w.bind("<Enter>", self._wheel_on)
                w.bind("<Leave>", self._wheel_off)
        except Exception:
            self.inner = ttk.Frame(self)
            self.inner.pack(fill="both", expand=True)

    def _wheel_on(self, _e=None):
        self.canvas.bind_all("<MouseWheel>", self._wheel)

    def _wheel_off(self, _e=None):
        self.canvas.unbind_all("<MouseWheel>")

    def _wheel(self, e):
        try:
            if self.inner.winfo_reqheight() > self.canvas.winfo_height():
                self.canvas.yview_scroll(-1 if e.delta > 0 else 1, "units")
        except Exception:
            pass


def autowrap(label, container, pad=24, low=180):
    """Keep a wrapping label as wide as its container, so its words are never cut off."""
    try:
        container.bind("<Configure>", lambda e: label.configure(
            wraplength=max(low, e.width - pad)), add="+")
    except Exception:
        pass


class App(tk.Tk):
    def __init__(self):
        if sys.platform == "win32":
            try:    # lets the taskbar show this program's own icon, not Python's
                import ctypes
                ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(
                    "SmallandSaveEditor.Clover")
            except Exception:
                pass
        super().__init__()
        self.set_window_icon()
        self.title("Clover - Smalland Save Editor")
        self.geometry(f"{min(1200, self.winfo_screenwidth() - 20)}x"
                      f"{min(1000, self.winfo_screenheight() - 90)}")
        self.minsize(820, 680)
        self.path = None
        self.kind = None
        self.undo_stack, self.redo_stack = [], []   # [[save text, label], ...]
        self._label_pending = None
        self._text = None
        self.saved_text = None
        self.text = None
        self.dirty = False
        self.shown_avail = ""
        self.shown = {}
        self.entries = {}
        self.comps = []
        self.c_entries = {}
        self.c_shown = {}
        self.learned = load_species()
        self.learned_items = load_items()
        self.item_names = load_item_names()
        se.set_user_item_names(self.item_names)
        self.learned_traits = load_traits()
        self.color_presets = load_color_presets()
        self.world_settings = load_world_settings()
        self.world_base = None
        self.themed = apply_theme(self)
        self.build_ui()
        self.protocol("WM_DELETE_WINDOW", self.on_close)

    def set_window_icon(self):
        """The clover in the window's corner and on the taskbar button."""
        try:
            self._icons = [tk.PhotoImage(data="".join(p)) for p in ICON_PNGS]
            self.iconphoto(True, *self._icons)     # keep the references alive
        except Exception:
            pass                                    # a missing icon must never stop the editor

    # -------------------------------------------------------- undo / redo
    MAX_UNDO = 100

    @property
    def text(self):
        return self._text

    @text.setter
    def text(self, value):
        """Every change to the save goes through here, so each one can be undone."""
        old = getattr(self, "_text", None)
        if old is not None and value is not None and value != old:
            entry = [old, None]                      # the label is filled in from the
            self.undo_stack.append(entry)            # status message that follows
            self._label_pending = entry
            del self.undo_stack[:-self.MAX_UNDO]
            self.redo_stack.clear()
            self.update_history_buttons()
        self._text = value

    def load_text(self, value):
        """Start from a freshly opened save: no history, nothing unsaved."""
        self._text = value
        self.saved_text = value
        self.undo_stack.clear()
        self.redo_stack.clear()
        self._label_pending = None
        self.update_history_buttons()

    def status_written(self, *_):
        """The first status message after a change names that change for Undo/Redo."""
        entry = self._label_pending
        if entry is not None:
            self._label_pending = None
            label = re.sub(r"\s*\(press Save[^)]*\)\s*$", "", self.status.get()).strip()
            entry[1] = label or None

    def update_history_buttons(self):
        for btn, stack in ((self.undo_btn, self.undo_stack),
                           (self.redo_btn, self.redo_stack)):
            btn.configure(state="normal" if stack and self._text is not None
                          else "disabled")

    def step_history(self, undo):
        src, dst = ((self.undo_stack, self.redo_stack) if undo
                    else (self.redo_stack, self.undo_stack))
        if not src or self._text is None:
            return
        snapshot, label = src.pop()
        dst.append([self._text, label])
        self._text = snapshot
        self._label_pending = None
        self.refresh()
        self.mark(self._text != self.saved_text)
        self.update_history_buttons()
        what = label or "the last change"
        self.status.set(("Undid: " if undo else "Redid: ") + what)
        self._label_pending = None

    def undo(self, _evt=None):
        self.step_history(True)

    def redo(self, _evt=None):
        self.step_history(False)

    # ------------------------------------------------------------------ UI
    def build_ui(self):
        if self.themed:
            head = ttk.Frame(self, style="Header.TFrame", padding=(20, 10))
            head.pack(fill="x")
            try:                        # the three-leaf clover, to the left of the name
                self._logo = tk.PhotoImage(data="".join(ICON_PNGS[2]))
                ttk.Label(head, image=self._logo, style="Title.TLabel").pack(
                    side="left", padx=(0, 10))
            except Exception:
                pass
            ttk.Label(head, text="Clover", style="Title.TLabel").pack(side="left")
            ttk.Label(head, text="   Smalland save editor", style="Subtitle.TLabel").pack(
                side="left", pady=(10, 0))
            self.chip = ttk.Label(head, text="No save loaded", style="Chip.TLabel")
            self.chip.pack(side="right")
        top = ttk.Frame(self, padding=(12, 10, 12, 6))
        top.pack(fill="x")
        ttk.Button(top, text="Open…", command=self.open_file).pack(side="left")
        self.save_btn = ttk.Button(top, text="Save", command=self.save, state="disabled",
                                   style="Accent.TButton" if self.themed else "TButton")
        self.save_btn.pack(side="left", padx=6)
        self.save_as_btn = ttk.Button(top, text="Save As…", command=self.save_as,
                                      state="disabled")
        self.save_as_btn.pack(side="left")
        self.undo_btn = ttk.Button(top, text="Undo", command=self.undo, state="disabled")
        self.undo_btn.pack(side="left", padx=(12, 0))
        self.redo_btn = ttk.Button(top, text="Redo", command=self.redo, state="disabled")
        self.redo_btn.pack(side="left", padx=6)
        self.bind("<Control-z>", self.undo)
        self.bind("<Control-y>", self.redo)
        self.bind("<Control-Shift-Z>", self.redo)
        self.file_lbl = ttk.Label(top, text="No file open")
        self.file_lbl.pack(side="left", padx=12)

        # status bar first so it always stays visible at the bottom
        self.status = tk.StringVar(
            value="Open a .plr character save or a .wld world save to begin.")
        self.status.trace_add("write", self.status_written)
        if self.themed:
            ttk.Label(self, textvariable=self.status, style="Status.TLabel",
                      anchor="w").pack(fill="x", side="bottom")
        else:
            ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w",
                      padding=4).pack(fill="x", side="bottom")

        body = ttk.Frame(self)
        body.pack(fill="both", expand=True, padx=12, pady=(2, 6))
        self.nav = {}
        if self.themed:
            nav = ttk.Frame(body, style="Nav.TFrame", padding=8)
            nav.pack(side="left", fill="y", padx=(0, 10))
            for i, name in enumerate(("Character", "Companions", "Faction", "Unlocks", "World")):
                b = ttk.Button(nav, text=name, style="Nav.TButton", width=14,
                               command=lambda i=i: self.go_tab(i))
                b.pack(fill="x", pady=3)
                self.nav[i] = b
        self.nb = ttk.Notebook(body, style="Hidden.TNotebook" if self.themed else "TNotebook")
        self.nb.pack(side="left", fill="both", expand=True)
        self.nb.bind("<<NotebookTabChanged>>", lambda _e: self.update_nav())
        char_tab = ttk.Frame(self.nb, padding=4)
        comp_tab = ttk.Frame(self.nb, padding=4)
        self.nb.add(char_tab, text="Character")
        self.nb.add(comp_tab, text="Companions")
        faction_tab = ttk.Frame(self.nb, padding=4)
        self.nb.add(faction_tab, text="Faction")
        unlock_tab = ttk.Frame(self.nb, padding=4)
        self.nb.add(unlock_tab, text="Unlocks")
        world_tab = ttk.Frame(self.nb, padding=4)
        self.nb.add(world_tab, text="World")
        self.build_character_tab(char_tab)
        self.build_companion_tab(comp_tab)
        self.build_faction_tab(faction_tab)
        self.build_unlocks_tab(unlock_tab)
        self.build_world_tab(world_tab)
        self.show_tabs(False)

    def build_character_tab(self, tab):
        stats = ttk.LabelFrame(tab, text="Character", padding=8)
        stats.pack(fill="x", pady=4)
        for i, (label, key) in enumerate(STATS):
            r, c = divmod(i, 5)
            f = ttk.Frame(stats)
            f.grid(row=r, column=c, padx=6, pady=3, sticky="w")
            ttk.Label(f, text=label).pack(anchor="w")
            e = ttk.Entry(f, width=11)
            e.pack()
            self.entries[key] = e
        self.p_points = tk.StringVar(value="")
        self.p_points_lbl = ttk.Label(stats, textvariable=self.p_points)
        self.p_points_lbl.grid(row=2, column=0, columnspan=5, sticky="w", padx=6,
                               pady=(8, 0))
        pf = ttk.Frame(stats)
        pf.grid(row=3, column=0, columnspan=5, sticky="w", padx=6, pady=(4, 0))
        ttk.Label(pf, text="Available points:").pack(side="left")
        self.avail_entry = ttk.Entry(pf, width=8)
        self.avail_entry.pack(side="left", padx=6)
        self.avail_entry.bind("<Return>", lambda e: self.apply_stats())
        ttk.Label(pf, foreground=PALETTE["muted"], text=(
            "Type a higher number to get more points; the level is raised as needed "
            "(3 points per level)")).pack(side="left")
        self.apply_btn = ttk.Button(stats, text="Apply character changes",
                                    command=self.apply_stats, state="disabled")
        self.apply_btn.grid(row=4, column=0, columnspan=2, pady=(8, 0), sticky="w")
        ttk.Label(stats, foreground=PALETTE["muted"], wraplength=520, justify="left", text=(
            "Points come from level (3 per level above level 1, estimated). An "
            "attribute can't be higher than your level, and you can't spend more "
            "points than you have.")).grid(row=4, column=2, columnspan=3,
                                           pady=(8, 0), sticky="w")

        trav = ttk.LabelFrame(tab, text="Teleport", padding=8)
        trav.pack(fill="x", pady=4)
        self.enc_btn = ttk.Button(trav, text="TP to Encampment",
                                  command=self.move_to_encampment, state="disabled")
        self.enc_btn.pack(side="left")
        ttk.Label(trav, foreground=PALETTE["muted"], wraplength=520, justify="left", text=(
            "Writes a position the game rejects, so when you load it relocates you "
            "to your claimed great-tree encampment (\"You have been moved!\"). "
            "Press Save afterward. Back up your save first; you lose your current "
            "spot.")).pack(side="left", padx=12)


        inv = ttk.LabelFrame(tab, text="Inventory",
                             padding=8)
        inv.pack(fill="both", expand=True, pady=4)
        view = ttk.Frame(inv)
        view.pack(fill="x")
        self.view_mode = "grid"
        self.grid_btn = ttk.Button(view, text="Grid", command=lambda: self.set_view("grid"))
        self.grid_btn.pack(side="left")
        self.list_btn = ttk.Button(view, text="List", command=lambda: self.set_view("list"))
        self.list_btn.pack(side="left", padx=4)
        self.grid = InventoryGrid(self, inv)
        ttk.Label(view, textvariable=self.grid.hover, foreground=PALETTE["gold"]).pack(
            side="left", padx=12)
        self.list_box = ttk.Frame(inv)
        self.grid.wrap.pack(pady=(6, 0), fill="both", expand=True)
        cols = ("id", "item", "where", "qty", "dur")
        self.tree = ttk.Treeview(self.list_box, columns=cols, show="headings", height=8,
                                 selectmode="browse")
        for col, text, w in [("id", "ID", 70), ("item", "Item", 280),
                             ("where", "Location", 80), ("qty", "Quantity", 80),
                             ("dur", "Durability", 90)]:
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor="w" if col == "item" else "center")
        sb = ttk.Scrollbar(self.list_box, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self.on_select)
        self.tree.bind("<Double-1>", lambda e: self.val_entry.focus_set())

        bar = ttk.Frame(tab, padding=(0, 2))
        bar.pack(fill="x")
        self.sel_lbl = ttk.Label(bar, text="Selected: (none)", width=34)
        self.sel_lbl.pack(side="left")
        ttk.Label(bar, text="New value:").pack(side="left")
        self.val_entry = ttk.Entry(bar, width=10)
        self.val_entry.pack(side="left", padx=4)
        self.val_entry.bind("<Return>", lambda e: self.set_selected())
        self.set_btn = ttk.Button(bar, text="Set", command=self.set_selected,
                                  state="disabled")
        self.set_btn.pack(side="left")

        bulk = ttk.Frame(tab, padding=(0, 2, 0, 6))
        bulk.pack(fill="x")
        ttk.Label(bulk, text="All items:").pack(side="left")
        self.bulk_entry = ttk.Entry(bulk, width=8)
        self.bulk_entry.pack(side="left", padx=4)
        self.bulk_q = ttk.Button(bulk, text="Set every quantity",
                                 command=lambda: self.set_all("qty"),
                                 state="disabled")
        self.bulk_q.pack(side="left", padx=2)
        self.bulk_d = ttk.Button(bulk, text="Set every durability",
                                 command=lambda: self.set_all("dur"),
                                 state="disabled")
        self.bulk_d.pack(side="left", padx=2)

        acts = ttk.Frame(tab, padding=(0, 2, 0, 6))
        acts.pack(fill="x")
        self.slots_var = tk.StringVar(value="")
        self.slots_lbl = ttk.Label(acts, textvariable=self.slots_var)
        self.slots_lbl.pack(side="left")
        self.add_item_btn = ttk.Button(acts, text="Add Item…", command=self.add_item_dialog,
                                       state="disabled")
        self.add_item_btn.pack(side="left", padx=(16, 4))
        self.del_item_btn = ttk.Button(acts, text="Delete Item",
                                       command=self.delete_selected_item,
                                       state="disabled")
        self.del_item_btn.pack(side="left")
        self.rename_item_btn = ttk.Button(acts, text="Rename Item…",
                                          command=self.rename_item, state="disabled")
        self.rename_item_btn.pack(side="left", padx=(8, 0))

    def build_companion_tab(self, tab):
        left = ttk.LabelFrame(tab, text="Tamed creatures", padding=8)
        left.pack(side="left", fill="y", padx=(0, 6), pady=4)
        self.ctree = ttk.Treeview(left, columns=("name", "level", "pts", "origin", "state"),
                                  show="headings", height=16, selectmode="browse")
        for col, text, w, anchor in [("name", "Creature", 170, "w"),
                                     ("level", "Level", 66, "center"),
                                     ("pts", "Points", 74, "center"),
                                     ("origin", "Origin", 70, "center"),
                                     ("state", "State", 68, "center")]:
            self.ctree.heading(col, text=text)
            self.ctree.column(col, width=w, minwidth=w if col != "name" else 120,
                              anchor=anchor, stretch=(col == "name"))
        self.ctree.pack(fill="both", expand=True)
        self.ctree.bind("<<TreeviewSelect>>", self.on_comp_select)
        lbtns = ttk.Frame(left)
        lbtns.pack(anchor="w", pady=(8, 0))
        self.add_btn = ttk.Button(lbtns, text="Add Companion…",
                                  command=self.add_companion_dialog, state="disabled")
        self.add_btn.pack(side="left")
        self.revive_all_btn = ttk.Button(lbtns, text="Heal/Revive All",
                                         command=self.revive_all_companions,
                                         state="disabled")
        self.revive_all_btn.pack(side="left", padx=8)
        self.no_comp_lbl = ttk.Label(left, foreground=PALETTE["muted"], wraplength=270,
                                     text="No tamed creatures were found in this save.")

        right_box = ttk.LabelFrame(tab, text="Edit companion", padding=6)
        right_box.pack(side="left", fill="both", expand=True, pady=4)
        scroller = ScrollFrame(right_box)
        scroller.pack(fill="both", expand=True)
        right = scroller.inner
        right.columnconfigure(1, weight=1)
        self.c_title = tk.StringVar(value="Select a creature from the list")
        ttk.Label(right, textvariable=self.c_title, font=("TkDefaultFont", 11, "bold")
                  ).grid(row=0, column=0, columnspan=2, sticky="w")
        self.c_info = tk.StringVar(value="")
        info_lbl = ttk.Label(right, textvariable=self.c_info, foreground=PALETTE["muted"],
                             wraplength=380, justify="left")
        info_lbl.grid(row=1, column=0, columnspan=2, sticky="w", pady=(2, 2))
        autowrap(info_lbl, scroller.canvas if hasattr(scroller, "canvas") else right, pad=30)
        row = 3
        self.c_trait_paths = []
        self.c_trait_lbl = tk.StringVar(value="Traits")
        ttk.Label(right, textvariable=self.c_trait_lbl).grid(row=row, column=0,
                                                              sticky="nw", pady=2)
        tf = ttk.Frame(right)
        tf.grid(row=row, column=1, sticky="w", padx=8, pady=2)
        self.c_trait_list = tk.Listbox(tf, height=3, width=30, exportselection=False)
        self.c_trait_list.pack(anchor="w")
        self.c_trait_list.bind("<<ListboxSelect>>", lambda ev: self.update_trait_buttons())
        tb = ttk.Frame(tf)
        tb.pack(anchor="w", pady=(4, 0))
        self.c_trait_add = ttk.Button(tb, text="Add trait…", state="disabled",
                                      command=self.add_trait_dialog)
        self.c_trait_add.pack(side="left")
        self.c_trait_remove = ttk.Button(tb, text="Remove trait", state="disabled",
                                         command=self.remove_selected_trait)
        self.c_trait_remove.pack(side="left", padx=(6, 0))
        row += 1
        ttk.Separator(right).grid(row=row, column=0, columnspan=2, sticky="we", pady=4)
        row += 1
        for key, label in COMP_FIELDS:
            if key == "Health":
                ttk.Separator(right).grid(row=row, column=0, columnspan=2,
                                          sticky="we", pady=4)
                row += 1
            ttk.Label(right, text=label).grid(row=row, column=0, sticky="w", pady=2)
            if key == "max":
                # not editable: follows base level and quality
                self.c_max = tk.StringVar(value="")
                ttk.Label(right, textvariable=self.c_max,
                          foreground=PALETTE["good"]).grid(
                    row=row, column=1, sticky="w", padx=8, pady=2)
                row += 1
                continue
            if key == "available":
                # not editable: "free / total", worked out from level and attributes
                self.c_points = tk.StringVar(value="")
                self.c_points_lbl = ttk.Label(right, textvariable=self.c_points)
                self.c_points_lbl.grid(row=row, column=1, sticky="w", padx=8, pady=2)
                row += 1
                ttk.Separator(right).grid(row=row, column=0, columnspan=2,
                                          sticky="we", pady=4)
                row += 1
                continue
            if key == "quality":
                e = ttk.Combobox(right, width=12, state="disabled",
                                 values=se.QUALITY_NAMES)
            else:
                e = ttk.Entry(right, width=28 if key == "name" else 12, state="disabled")
            e.grid(row=row, column=1, sticky="w", padx=8, pady=2)
            e.bind("<Return>", lambda ev: self.apply_companion())
            e.bind("<KeyRelease>", lambda ev: self.update_points())
            e.bind("<<ComboboxSelected>>", lambda ev: self.update_points())
            self.c_entries[key] = e
            row += 1
        ttk.Label(right, text="Colors", font=("TkDefaultFont", 10, "bold")
                  ).grid(row=row, column=0, columnspan=2, sticky="w")
        row += 1
        self.c_color_entries, self.c_swatches, self.c_color_widgets = {}, {}, []
        for key, label in COLOR_LABELS:
            ttk.Label(right, text=label).grid(row=row, column=0, sticky="w", pady=2)
            cf = ttk.Frame(right)
            cf.grid(row=row, column=1, sticky="w", padx=8)
            sw = tk.Label(cf, width=3, relief="solid", borderwidth=1, bg="#d9d9d9")
            sw.pack(side="left")
            e = ttk.Entry(cf, width=10, state="disabled")
            e.pack(side="left", padx=6)
            e.bind("<KeyRelease>", lambda ev, k=key: self.update_swatch(k))
            pick = ttk.Button(cf, text="Pick…", width=6, state="disabled",
                              command=lambda k=key: self.pick_color(k))
            pick.pack(side="left")
            self.c_color_entries[key], self.c_swatches[key] = e, sw
            self.c_color_widgets.append(pick)
            row += 1
        prow = ttk.Frame(right)
        prow.grid(row=row, column=0, columnspan=2, sticky="w", pady=(4, 0))
        ttk.Label(prow, text="Preset:").pack(side="left")
        self.c_preset = ttk.Combobox(prow, state="disabled", width=24)
        self.c_preset.pack(side="left", padx=6)
        self.c_preset.bind("<<ComboboxSelected>>", lambda ev: self.apply_color_preset())
        b = ttk.Button(prow, text="Apply preset", state="disabled",
                       command=self.apply_color_preset)
        b.pack(side="left")
        self.c_color_widgets.append(b)
        b = ttk.Button(prow, text="Delete preset", state="disabled",
                       command=self.delete_color_preset)
        b.pack(side="left", padx=6)
        self.c_color_widgets.append(b)
        row += 1
        crow = ttk.Frame(right)
        crow.grid(row=row, column=0, columnspan=2, sticky="w", pady=(4, 0))
        for text, cmd in (("Set colors", self.set_entry_colors),
                          ("Default colors", self.reset_colors),
                          ("Save as preset…", self.save_color_preset)):
            b = ttk.Button(crow, text=text, command=cmd, state="disabled")
            b.pack(side="left", padx=(0, 6))
            self.c_color_widgets.append(b)
        row += 1
        ttk.Separator(right).grid(row=row, column=0, columnspan=2, sticky="we", pady=4)
        row += 1
        btns = ttk.Frame(right)
        btns.grid(row=row, column=0, columnspan=2, sticky="w", pady=(10, 0))
        self.c_apply = ttk.Button(btns, text="Apply Changes",
                                  command=self.apply_companion, state="disabled")
        self.c_apply.pack(side="left")
        self.c_revive = ttk.Button(btns, text="Revive Companion",
                                   command=self.revive_selected, state="disabled")
        self.c_revive.pack(side="left", padx=8)
        self.c_delete = ttk.Button(btns, text="Delete Companion",
                                   command=self.delete_selected_companion,
                                   state="disabled")
        self.c_delete.pack(side="left", padx=8)
        btns2 = ttk.Frame(right)
        btns2.grid(row=row + 1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.c_duplicate = ttk.Button(btns2, text="Duplicate Companion",
                                      command=self.duplicate_selected_companion,
                                      state="disabled")
        self.c_duplicate.pack(side="left")
        self.c_move = ttk.Button(btns2, text="Summon Companion",
                                 command=self.move_selected_companion, state="disabled")
        self.c_move.pack(side="left", padx=8)

    # ---------------------------------------------------------------- state
    def set_enabled(self, on):
        st = "normal" if on else "disabled"
        for b in (self.apply_btn, self.bulk_q, self.bulk_d, self.enc_btn, self.add_btn,
                  self.add_item_btn, self.del_item_btn, self.rename_item_btn):
            b.configure(state=st)
        has = on and se.faction_info(self.text) is not None   # no record: nothing to edit
        for b in (self.f_cp_btn, self.f_fac_btn):
            b.configure(state="normal" if has else "disabled")
        if not on:
            self.sp_all_btn.configure(state="disabled")
            self.revive_all_btn.configure(state="disabled")
            self.sc_btn.configure(state="disabled")
            self.sp_one_btn.configure(state="disabled")
            self.f_tier2_btn.configure(state="disabled")
            self.f_tier3_btn.configure(state="disabled")
        self.f_faction.configure(state="readonly" if has else "disabled")
        self.f_cp.configure(state="normal" if has else "disabled")
        self.set_btn.configure(state="disabled")

    def mark(self, dirty=True):
        self.dirty = dirty
        name = os.path.basename(self.path) if self.path else "No file open"
        self.file_lbl.configure(text=name + (" *" if dirty else ""))
        if getattr(self, "chip", None) is not None:
            self.chip.configure(text=(name + (" (unsaved)" if dirty else "")) if self.path
                                else "No save loaded")
        ok = "normal" if self.path else "disabled"
        self.save_btn.configure(state=ok)
        self.save_as_btn.configure(state=ok)

    def refresh(self):
        if self.kind == se.WORLD_KIND:
            return self.refresh_world()
        stats = read_stats(self.text)
        self.shown = {}
        for _, key in STATS:
            s = show_num(stats.get(key))
            self.shown[key] = s
            e = self.entries[key]
            e.delete(0, "end")
            e.insert(0, s)
        self.refresh_faction()
        pi = se.player_info(self.text)
        self.shown_avail = "" if pi["free"] is None else str(pi["free"])
        self.avail_entry.delete(0, "end")
        self.avail_entry.insert(0, self.shown_avail)
        if pi["free"] is None:
            self.p_points.set("")
        elif pi["free"] < 0:
            self.p_points.set(f"Attribute points: {pi['free']} (over budget by "
                              f"{-pi['free']}; lower an attribute or raise the level)  "
                              "[estimated]")
            self.p_points_lbl.configure(foreground=PALETTE["bad"])
        else:
            self.p_points.set(f"Attribute points: {pi['free']} available "
                              f"({pi['used']} of {pi['budget']} used)  [estimated]")
            self.p_points_lbl.configure(foreground=PALETTE["good"])
        sel = self.tree.selection()
        self.tree.delete(*self.tree.get_children())
        for r in se.items(self.text):
            self.tree.insert("", "end", iid=r["id"], values=(
                r["id"], r["name"], r["where"],
                "" if r["qty"] is None else show_num(r["qty"]),
                "" if r["dur"] is None else show_num(r["dur"])))
        if sel and self.tree.exists(sel[0]):
            self.tree.selection_set(sel[0])
        used = se.inventory_count(self.text)
        self.slots_var.set(f"Inventory: {used} / {se.INVENTORY_SLOTS} slots used")
        self.slots_lbl.configure(foreground=PALETTE["bad"] if used >= se.INVENTORY_SLOTS
                                 else PALETTE["gold"])
        try:
            self.redraw_grid()
        except Exception:
            pass                    # the picture grid must never stop the editor
        self.refresh_companions()

    def learn(self, text):
        """Remember creature and item types found in a save opened from disk."""
        seen = se.species_in_save(text)
        # a real save tells us how a creature is stored; that replaces any guess made
        # when its name was imported from a list
        def guess(k):
            """True if what we hold for this creature is only an assumption."""
            if k in se.KNOWN_SPECIES and not se.KNOWN_SPECIES[k].get("assumed"):
                return False
            return k not in self.learned or self.learned[k].get("imported")

        new = {k: v for k, v in seen.items() if guess(k)}
        if new:
            self.learned.update(new)
            save_species(self.learned)
        newt = (se.traits_in_save(text) - {p for _, p, _ in se.trait_choices()}
                - set(self.learned_traits))
        if newt:                                   # traits we had no name for
            self.learned_traits = sorted(set(self.learned_traits) | newt)
            save_traits(self.learned_traits)
        newi = (se.items_in_save(text) - set(se.KNOWN_ITEMS) - set(se.EXTRA_ITEMS)
                - set(self.learned_items))
        if newi:
            self.learned_items = sorted(set(self.learned_items) | newi)
            save_items(self.learned_items)

    def run(self, fn):
        """Run an edit, turning the editor's error exits into dialogs."""
        try:
            return fn()
        except SystemExit as e:
            messagebox.showerror("Can't do that", str(e))
        except ValueError:
            messagebox.showerror("Invalid number", "Please enter a valid number.")
        return None

    # -------------------------------------------------------------- actions
    def confirm_discard(self):
        if self.dirty:
            return messagebox.askyesno("Unsaved changes",
                                       "You have unsaved changes. Discard them?")
        return True

    def open_file(self):
        if not self.confirm_discard():
            return
        path = filedialog.askopenfilename(
            title="Open Smalland save",
            filetypes=[("Smalland saves", "*.plr *.wld"), ("All files", "*.*")])
        if not path:
            return
        try:
            kind, text = se.load(path)
            json.loads(text)
        except (SystemExit, Exception) as e:
            messagebox.showerror("Couldn't open file",
                                 "This doesn't look like a Smalland save.\n\n" + str(e))
            return
        self.path, self.kind = path, kind
        self.load_text(text)
        if kind not in ("SMALLAND_PLAYER", se.WORLD_KIND):
            self.clear_player_ui()
            self.set_world_enabled(False)
            self.status.set("That file type isn't supported.")
            messagebox.showinfo("Unknown file", "This save type isn't supported.")
            return
        if kind == se.WORLD_KIND:
            self.clear_player_ui()
            self.world_base = text
            self.learn_world(text)
            self.show_tabs(True)
            self.set_world_enabled(True)
            self.refresh_world()
            self.mark(False)
            self.status.set(f"Opened world {path}")
            return
        self.set_world_enabled(False)
        self.show_tabs(False)
        self.learn(text)
        self.refresh()
        self.set_enabled(True)
        self.mark(False)
        self.status.set(f"Opened {path}")

    def save(self, out=None):
        out = out or self.path
        if self.kind != se.WORLD_KIND:
            bare = se.without_traits(self.text)
            if bare and not messagebox.askyesno(
                    "Companion without traits",
                    se.TRAIT_WARNING + "\n\nNo trait:\n" + "\n".join(bare[:10]) +
                    (f"\n… and {len(bare) - 10} more" if len(bare) > 10 else "") +
                    "\n\nSave anyway?", icon="warning", default="no"):
                self.status.set("Not saved. Add a trait to each companion first.")
                return
        try:
            se.write(self.path, self.kind, self.text, out, self.path)
        except Exception as e:
            messagebox.showerror("Save failed", str(e))
            return
        if out == self.path:
            self.saved_text = self.text
            self.mark(False)
        msg = f"Saved to {out}"
        if out == self.path and os.path.exists(self.path + ".bak"):
            msg += "  (backup: " + os.path.basename(self.path) + ".bak)"
        self.status.set(msg)

    def save_as(self):
        world = self.kind == se.WORLD_KIND
        out = filedialog.asksaveasfilename(
            defaultextension=".wld" if world else ".plr",
            initialfile=os.path.basename(self.path),
            filetypes=[("Smalland world", "*.wld") if world
                       else ("Smalland character", "*.plr"), ("All files", "*.*")])
        if out:
            self.save(out)

    # ----- character tab
    def apply_stats(self):
        changes = {}
        for _, key in STATS:
            new = self.entries[key].get().strip()
            if new != self.shown.get(key, ""):
                changes[key] = new
        typed = self.avail_entry.get().strip()
        avail = typed if typed != self.shown_avail else None
        if not changes and avail is None:
            self.status.set("No character changes to apply.")
            return

        def plan():
            for v in changes.values():
                float(v)                       # numbers only
            return se.plan_player_changes(self.text, changes, avail)

        res = self.run(plan)
        if res is None:
            return
        final, notes, raised = res
        if raised and not messagebox.askyesno(
                "Raise level?",
                f"To have {avail} available points, the character's level has to go "
                f"from {raised[0]} to {raised[1]} ({se.PLAYER_POINTS_PER_LEVEL} points "
                "per level).\n\nContinue?"):
            return

        def write():
            text = self.text
            for key, v in final.items():
                text, _old = se.set_stat(text, key, v)
            return text

        text = self.run(write)
        if text is None:
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set("Applied: " + ", ".join(final) + "  " + " ".join(notes) +
                        "  (press Save to write the file)")

    def set_view(self, mode):
        """Show the inventory as the picture grid or as the plain list."""
        self.view_mode = mode
        if mode == "grid":
            self.list_box.pack_forget()
            self.grid.wrap.pack(pady=(6, 0), fill="both", expand=True)
        else:
            self.grid.wrap.pack_forget()
            self.list_box.pack(fill="both", expand=True, pady=(6, 0))

    def select_item(self, iid):
        """Select an item (from the grid) exactly as if it was clicked in the list."""
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
            self.on_select()

    def redraw_grid(self):
        sel = self.tree.selection()
        self.grid.draw(se.items(self.text) if self.text else [], sel[0] if sel else None)

    def on_select(self, _evt=None):
        sel = self.tree.selection()
        try:
            self.redraw_grid()
        except Exception:
            pass
        if not sel:
            self.set_btn.configure(state="disabled")
            return
        v = self.tree.item(sel[0], "values")
        which = "quantity" if v[3] != "" else "durability" if v[4] != "" else None
        if which is None:
            self.sel_lbl.configure(text=f"Selected: {v[1]} (no value to edit)")
            self.set_btn.configure(state="disabled")
            return
        cur = v[3] if v[3] != "" else v[4]
        self.sel_lbl.configure(text=f"Selected: {v[1]} ({which})")
        self.val_entry.delete(0, "end")
        self.val_entry.insert(0, cur)
        self.set_btn.configure(state="normal")

    def set_selected(self):
        sel = self.tree.selection()
        if not sel:
            return
        v = self.tree.item(sel[0], "values")
        field, as_int = ("Quantity", True) if v[3] != "" else ("Durability", False)
        info = {"new": None, "capped": False}

        def go():
            val = float(self.val_entry.get().strip())
            if field == "Quantity":
                val, info["capped"] = se.cap_quantity(val)
            info["new"] = val
            return se.set_item_field(self.text, v[0], field, val, as_int)

        res = self.run(go)
        if res is None:
            return
        self.text, old = res
        self.refresh()
        self.mark(True)
        msg = (f"One slot holds at most {se.MAX_STACK}, so the quantity was set to "
               f"{se.MAX_STACK}.") if info["capped"] else ""
        self.status.set(f"{v[1]}: {old} -> {show_num(info['new'])}  {msg}  "
                        "(press Save to write the file)")
        if msg:
            messagebox.showinfo("Adjusted", msg)

    def set_all(self, key):
        field, as_int = ("Quantity", True) if key == "qty" else ("Durability", False)
        rows = [r for r in se.items(self.text) if r[key] is not None]
        if not rows:
            return
        raw = self.bulk_entry.get().strip()
        try:
            val = float(raw)
        except ValueError:
            messagebox.showerror("Invalid number", "Enter a number in the 'All items' box.")
            return
        capped = False
        if field == "Quantity":
            try:
                val, capped = se.cap_quantity(val)
            except SystemExit as e:
                messagebox.showerror("Can't do that", str(e))
                return
            raw = str(val)
        if not messagebox.askyesno(
                "Confirm", f"Set {len(rows)} {field.lower()} values to {raw}?" +
                (f"\n\n(One slot holds at most {se.MAX_STACK}, so the number was "
                 f"set to {se.MAX_STACK}.)" if capped else "")):
            return

        def go():
            text = self.text
            for r in rows:
                text, _ = se.set_item_field(text, r["id"], field, val, as_int)
            return text

        text = self.run(go)
        if text is None:
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set(f"Set {len(rows)} {field.lower()} values to {raw}  "
                        "(press Save to write the file)")

    def add_item_dialog(self):
        if self.text is None:
            return
        used = se.inventory_count(self.text)
        if used >= se.INVENTORY_SLOTS:
            messagebox.showerror(
                "Inventory full",
                f"Your inventory is full ({used} of {se.INVENTORY_SLOTS} slots used). "
                "Delete an item first.")
            return
        choices = se.item_choices(self.learned_items)
        dlg = tk.Toplevel(self)
        dlg.title("Add Item")
        dlg.transient(self)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"Free slots: {se.INVENTORY_SLOTS - used} of "
                  f"{se.INVENTORY_SLOTS}").grid(row=0, column=0, columnspan=2,
                                                sticky="w")
        ttk.Label(frm, text="Search:").grid(row=1, column=0, sticky="w", pady=(8, 2))
        search = tk.StringVar()
        ttk.Entry(frm, textvariable=search, width=34).grid(row=1, column=1, sticky="w",
                                                           padx=8, pady=(8, 2))
        box = ttk.Frame(frm)
        box.grid(row=2, column=0, columnspan=2, sticky="we", pady=4)
        lb = tk.Listbox(box, height=14, width=64, exportselection=False)
        sbar = ttk.Scrollbar(box, orient="vertical", command=lb.yview)
        lb.configure(yscrollcommand=sbar.set)
        lb.pack(side="left", fill="both", expand=True)
        sbar.pack(side="left", fill="y")
        shown = []

        def refilter(*_):
            q = search.get().strip().lower()
            lb.delete(0, "end")
            shown.clear()
            for i, (label, cat, cls) in enumerate(choices):
                if q in label.lower() or q in cat.lower():
                    shown.append(i)
                    lb.insert("end", f"{label}   [{cat}]")
            if shown:
                lb.selection_set(0)

        search.trace_add("write", refilter)
        refilter()
        ttk.Label(frm, text="Quantity (max 50):").grid(row=3, column=0, sticky="w", pady=4)
        qty = ttk.Entry(frm, width=8)
        qty.grid(row=3, column=1, sticky="w", padx=8)
        qty.insert(0, "1")
        ttk.Label(frm, text="Or internal name:").grid(row=4, column=0, sticky="w", pady=4)
        custom = ttk.Entry(frm, width=40)
        custom.grid(row=4, column=1, sticky="w", padx=8)
        ttk.Label(frm, foreground=PALETTE["muted"], wraplength=420, justify="left", text=(
            "The list holds every item the game has reported, including ones you can't "
            "normally get. Items marked (internal) are game helpers (base classes, test "
            "items, eggs being incubated) and may not work in an inventory. Only "
            "resources and consumables stack, up to 50 per slot. Search by name or by "
            "category. To add an item that isn't listed, type its internal name, e.g. "
            "/Game/Items/Resources/BPI_Wood.BPI_Wood_C. Back up your save first.")
        ).grid(row=5, column=0, columnspan=2, sticky="w", pady=(6, 0))

        def do_add():
            typed = custom.get().strip()
            if typed:
                cls = typed
            else:
                sel = lb.curselection()
                if not sel:
                    messagebox.showerror("Add Item", "Choose an item from the list, or "
                                         "type an internal name.")
                    return
                cls = choices[shown[sel[0]]][2]
            if self.apply_add_item(cls, qty.get().strip()):
                dlg.destroy()

        row = ttk.Frame(frm)
        row.grid(row=6, column=0, columnspan=2, sticky="e", pady=(10, 0))
        ttk.Button(row, text="Add", command=do_add).pack(side="left")
        ttk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        dlg.grab_set()

    def apply_add_item(self, cls, qty):
        known = set(se.KNOWN_ITEMS) | set(se.EXTRA_ITEMS) | set(self.learned_items)
        res = self.run(lambda: se.add_item(self.text, cls, qty))
        if res is None:
            return False
        self.text, new_id, notes = res
        self.refresh()
        self.mark(True)
        iid = str(new_id)
        if self.tree.exists(iid):
            self.tree.selection_set(iid)
            self.tree.see(iid)
        n = se.inventory_count(self.text)
        added = [r for r in se.items(self.text) if r["id"] == iid]
        amount = ""
        if added and added[0]["qty"]:
            amount = f" x{show_num(added[0]['qty'])}"
        self.status.set(f"Added {se.item_label(cls)}{amount}  ({n}/{se.INVENTORY_SLOTS} "
                        "slots used)  " + " ".join(notes) + "  (press Save to write the "
                        "file)")
        if notes:
            messagebox.showinfo("Adjusted", "\n".join(notes))
        if se.item_internal(cls.strip()):
            messagebox.showwarning(
                "Internal item",
                "That item is internal to the game (a base class, test item or egg being "
                "incubated). It is added, but it may not appear or work in your inventory. "
                "If the save misbehaves, delete it again or restore your backup.")
        elif cls.strip() not in known:
            messagebox.showwarning(
                "Unverified item",
                "That item name hasn't been seen in any of your saves, so I can't "
                "confirm it is right. If the game doesn't recognize it, the item may "
                "not appear or the save may not load. Test on a backup.")
        return True

    def delete_selected_item(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Delete Item", "Select an item in the list first.")
            return
        v = self.tree.item(sel[0], "values")      # (id, name, where, qty, durability)
        if v[2] != "inventory":
            messagebox.showerror("Can't delete", "Equipped items can't be deleted here. "
                                 "Unequip it in the game first.")
            return
        if not messagebox.askyesno(
                "Delete Item",
                f"Delete {v[1]} from your inventory?\n\nIt is removed from the save, "
                "and from the hotbar if it's on it. This can't be undone unless you "
                "reopen the original save."):
            return
        res = self.run(lambda: se.delete_item(self.text, v[0]))
        if res is None:
            return
        self.text = res
        self.refresh()
        self.mark(True)
        self.status.set(f"Deleted {v[1]}  ({se.inventory_count(self.text)}/"
                        f"{se.INVENTORY_SLOTS} slots used)  (press Save to write the file)")

    def move_to_encampment(self):
        if not messagebox.askyesno(
                "TP to Encampment",
                "This changes your saved position so the game relocates you to your "
                "claimed great-tree encampment the next time you load.\n\nYou will "
                "lose your current spot. Continue?"):
            return
        res = self.run(lambda: se.send_to_encampment(self.text))
        if res is None:
            return
        self.text = res
        self.mark(True)
        self.status.set("Position changed in memory. Press Save, then load the game; "
                        "it should say 'You have been moved!'")

    # ----- companions tab
    def selected_comp(self):
        sel = self.ctree.selection()
        if not sel:
            return None
        return next((c for c in self.comps if c["id"] == sel[0]), None)

    def refresh_companions(self):
        sel = self.ctree.selection()
        self.comps = se.list_companions(self.text)

        self.ctree.delete(*self.ctree.get_children())
        for c in self.comps:
            pts = str(c["points_free"])
            self.ctree.insert("", "end", iid=c["id"], values=(
                c["label"], f"{c['level']}/{c['max_level']}", pts, c["origin"],
                "Down" if c["down"] else "OK"))
        if self.comps:
            self.no_comp_lbl.pack_forget()
        else:
            self.no_comp_lbl.pack(pady=6)
        if sel and self.ctree.exists(sel[0]):
            self.ctree.selection_set(sel[0])
        self.revive_all_btn.configure(state="normal" if self.comps else "disabled")
        self.fill_comp_form(self.selected_comp())

    def fill_comp_form(self, comp):
        """Show a creature's values in the edit panel (or clear it)."""
        on = comp is not None
        for e in self.c_entries.values():
            e.configure(state="normal")
            e.delete(0, "end")
        self.c_shown = {}
        if on:
            vals = {"name": comp["nickname"], "base": comp["base"], "level": comp["level"],
                    "quality": se.QUALITY_NAMES[comp["quality"]],
                    "resilience": comp["resilience"],
                    "bond": comp["bond"], "health": comp["health"],
                    **comp["attrs"]}
            for key, v in vals.items():
                s = v if key in ("name", "quality") else show_num(v)
                self.c_shown[key] = s
                self.c_entries[key].insert(0, s)
            self.c_title.set(comp["label"] + ("   (DOWN)" if comp["down"] else ""))
            where = "In a stable" if comp["location"] == "stable" else "In your party"
            nick = f"   Nickname: {comp['nickname']}" if comp["nickname"] else ""
            origin = ("Bred (hatched from an incubated egg)" if comp["bred"]
                      else "Wild tamed")
            self.c_info.set(
                f"{where}{nick}\nOrigin: {origin}\nBehaviour: {comp['behaviour']}\n"
                f"Species: {comp['name']}   XP {show_num(comp['xp'])}   "
                f"Energy {show_num(comp['energy'])}" +
                ("" if comp["trait_paths"] else "\nNo trait: add one before saving.") +
                (f"\n{se.species_warning(comp['cls'])}"
                 if se.species_warning(comp["cls"]) else ""))
        else:
            self.c_title.set("Select a creature from the list")
            self.c_info.set("")
        self.update_points(comp)
        st = "normal" if on else "disabled"
        for e in self.c_entries.values():
            # the quality box is a list to pick from, not free text
            e.configure(state="readonly" if on and isinstance(e, ttk.Combobox) else st)
        self.c_apply.configure(state=st)
        self.c_revive.configure(state=st)
        self.c_delete.configure(state=st)
        self.c_duplicate.configure(state=st)
        self.c_move.configure(state=st, text="Send to Stable" if on and
                              comp["location"] == "party" else "Summon Companion")
        self.fill_traits(comp)
        self.fill_colors(comp)

    def update_points(self, comp=None):
        """Show 'free / total' attribute points for what is typed in the panel."""
        comp = comp or self.selected_comp()
        if not comp:
            self.c_points.set("")
            self.c_max.set("")
            return

        def num(key):
            return int(self.c_entries[key].get().strip())

        try:
            self.c_max.set(str(se.max_level(
                num("base"),
                se.QUALITY_NAMES.index(self.c_entries["quality"].get()))))
        except ValueError:
            self.c_max.set("")                     # half-typed number
        try:
            level = num("level")
            if self.c_entries["level"].get().strip() == self.c_shown.get("level"):
                # an untouched level moves with the base level, up to the maximum
                base = num("base")
                quality = se.QUALITY_NAMES.index(self.c_entries["quality"].get())
                if (base, quality) != (comp["base"], comp["quality"]):
                    level = min(base + comp["level"] - comp["base"],
                                se.max_level(base, quality))
            others = comp["points_used"] - sum(comp["attrs"].values())
            used = others + sum(num(n) for n in ATTR_KEYS)
        except ValueError:
            self.c_points.set("")                  # half-typed number
            return
        total = se.CREATURE_POINTS_PER_LEVEL * (level - 1)
        self.c_points.set(f"{total - used} / {total}")
        self.c_points_lbl.configure(
            foreground=PALETTE["bad" if used > total else "good"])

    # ---------------------------------------------------------------- traits
    def fill_traits(self, comp):
        self.c_trait_list.delete(0, "end")
        self.c_trait_paths = list(comp["trait_paths"]) if comp else []
        for p in self.c_trait_paths:
            self.c_trait_list.insert("end", se.pretty_trait(p))
        self.c_trait_lbl.set(f"Traits ({len(self.c_trait_paths)}/{se.MAX_TRAITS})"
                             if comp else "Traits")
        self.update_trait_buttons()

    def update_trait_buttons(self):
        comp = self.selected_comp()
        full = len(self.c_trait_paths) >= se.MAX_TRAITS
        self.c_trait_add.configure(state="normal" if comp and not full else "disabled")
        picked = bool(self.c_trait_list.curselection())
        self.c_trait_remove.configure(state="normal" if comp and picked else "disabled")

    def change_traits(self, make, done):
        comp = self.selected_comp()
        if not comp:
            return False
        res = self.run(lambda: make(self.text, comp["id"]))
        if res is None:
            return False
        self.text = res
        self.refresh_companions()
        self.mark(True)
        self.status.set(f"{comp['name']}: {done}  (press Save to write the file)")
        return True

    def remove_selected_trait(self):
        sel = self.c_trait_list.curselection()
        if not sel:
            return
        path = self.c_trait_paths[int(sel[0])]
        self.change_traits(lambda t, cid: se.remove_trait(t, cid, path),
                           f"removed {se.pretty_trait(path)}.")

    def add_trait_dialog(self):
        comp = self.selected_comp()
        if not comp or len(self.c_trait_paths) >= se.MAX_TRAITS:
            return
        have = set(self.c_trait_paths)
        choices = [c for c in se.trait_choices(self.learned_traits) if c[1] not in have]
        dlg = tk.Toplevel(self)
        dlg.title("Add Trait")
        dlg.transient(self)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text=f"Add a trait to {comp['label']}").grid(
            row=0, column=0, columnspan=2, sticky="w")
        ttk.Label(frm, text="Trait:").grid(row=1, column=0, sticky="w", pady=(8, 4))
        pick = ttk.Combobox(frm, values=[c[0] for c in choices], state="readonly", width=34)
        pick.grid(row=1, column=1, sticky="w", padx=8, pady=(8, 4))
        if choices:
            pick.current(0)
        ttk.Label(frm, text="Or internal name:").grid(row=2, column=0, sticky="w", pady=4)
        custom = ttk.Entry(frm, width=44)
        custom.grid(row=2, column=1, sticky="w", padx=8)
        ttk.Label(frm, foreground=PALETTE["muted"], wraplength=420, justify="left", text=(
            "The list holds all 23 traits found in the game's own files. A creature can have up to "
            f"{se.MAX_TRAITS} traits and no repeats. To add a trait that isn't listed, "
            "type its internal name, e.g. " + se.trait_path("Sturdy") + ". Back up your "
            "save first.")).grid(row=3, column=0, columnspan=2, sticky="w", pady=(8, 0))

        def do_add():
            typed = custom.get().strip()
            if typed:
                path = typed
            else:
                i = pick.current()
                if i < 0:
                    messagebox.showerror("Add Trait", "Choose a trait from the list, or "
                                         "type an internal name.")
                    return
                path = choices[i][1]
            if self.apply_add_trait(path):
                dlg.destroy()

        row = ttk.Frame(frm)
        row.grid(row=4, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(row, text="Add", command=do_add).pack(side="left")
        ttk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        dlg.grab_set()

    def apply_add_trait(self, path):
        ok = self.change_traits(lambda t, cid: se.add_trait(t, cid, path),
                                f"added {se.pretty_trait(path)}.")
        if ok:
            known = {p for _, p, v in se.trait_choices(self.learned_traits) if v}
            if path.strip() not in known:
                messagebox.showwarning(
                    "Untested trait",
                    "That trait name hasn't been seen on a creature in your saves, so I "
                    "can't confirm it is right. If the game doesn't recognize it, it may "
                    "be ignored or the save may not load. Test on a backup.")
        return ok

    # ---------------------------------------------------------------- colors
    def preset_table(self, cls=None):
        """{name: colors} of the presets that apply to creature type `cls`: the built-in
        ones meant for that type (Rust is for geckos only), then the ones you saved.
        With no `cls`, every preset."""
        out = {v["label"]: {k: v[k] for k in se.COLOR_KEYS}
               for v in se.CREATURE_COLORS.values()
               if cls is None or not v.get("only") or v["only"] == cls}
        for name, cols in self.color_presets.items():
            out.setdefault(name, cols)
        return out

    def preset_name_for(self, comp):
        """What the preset box should show for a creature: the preset whose colors it
        has, '(custom)' for colors that match no preset, '(none)' for default colors."""
        if not comp or not comp["colors"]:
            return "(none)"
        for name, cols in self.preset_table(comp["cls"]).items():
            if cols == comp["colors"]:
                return name
        return "(custom)"

    def fill_colors(self, comp):
        cols = comp["colors"] if comp else None
        for key in se.COLOR_KEYS:
            e = self.c_color_entries[key]
            e.configure(state="normal")
            e.delete(0, "end")
            if cols:
                e.insert(0, se.argb_to_hex(cols[key]))
            e.configure(state="normal" if comp else "disabled")
            self.update_swatch(key)
        names = list(self.preset_table(comp["cls"] if comp else None))
        self.c_preset.configure(values=names, state="readonly" if comp else "disabled")
        self.c_preset.set(self.preset_name_for(comp) if comp else "")
        for w in self.c_color_widgets:
            w.configure(state="normal" if comp else "disabled")

    def update_swatch(self, key):
        text = self.c_color_entries[key].get().strip()
        try:
            shade = se.argb_to_hex(se.hex_to_argb(text))
        except SystemExit:
            shade = "#d9d9d9"                        # blank or not a color yet
        self.c_swatches[key].configure(bg=shade)

    def pick_color(self, key):
        text = self.c_color_entries[key].get().strip()
        try:
            start = se.argb_to_hex(se.hex_to_argb(text))
        except SystemExit:
            start = None
        _rgb, chosen = colorchooser.askcolor(color=start, parent=self,
                                             title="Choose a color")
        if chosen:
            e = self.c_color_entries[key]
            e.delete(0, "end")
            e.insert(0, chosen.upper())
            self.update_swatch(key)

    def entry_colors(self):
        """The three colors typed in the panel, as stored numbers."""
        return se.colors_from_hex(
            [self.c_color_entries[k].get() for k in se.COLOR_KEYS])

    def write_colors(self, make, done):
        comp = self.selected_comp()
        if not comp:
            return
        res = self.run(lambda: se.set_creature_color(self.text, comp["id"], make()))
        if res is None:
            return
        self.text = res
        self.refresh_companions()
        self.mark(True)
        extra = "" if comp["cls"] == se.GECKO_CLASS else (
            "  Colors have only been seen on geckos, so this creature may ignore them.")
        self.status.set(f"{comp['name']}: {done}.{extra}  (press Save to write the file)")

    def set_entry_colors(self):
        self.write_colors(self.entry_colors, "colors set")

    def reset_colors(self):
        self.write_colors(lambda: None, "colors reset to default")

    def apply_color_preset(self):
        comp = self.selected_comp()
        name = self.c_preset.get()
        cols = self.preset_table(comp["cls"] if comp else None).get(name)
        if not cols:
            messagebox.showerror("Preset", "Choose a preset from the list first.")
            return
        self.write_colors(lambda: cols, f"preset '{name}' applied")

    def save_color_preset(self):
        try:
            cols = self.entry_colors()
        except SystemExit:
            messagebox.showerror(
                "Save preset", "This creature has no custom colors to save. Enter three "
                "colors like #CD5129 first, or pick a creature that has them.")
            return
        name = (simpledialog.askstring("Save color preset", "Name for this preset:",
                                       parent=self) or "").strip()
        if not name:
            return
        if name in {v["label"] for v in se.CREATURE_COLORS.values()}:
            messagebox.showerror("Save preset", "That name is used by a built-in preset. "
                                 "Choose another name.")
            return
        if name in self.color_presets and not messagebox.askyesno(
                "Replace preset?", f"A preset called '{name}' already exists. Replace it?"):
            return
        self.color_presets[name] = cols
        save_color_presets(self.color_presets)
        # make the creature hold exactly the colors being saved, so the box and the
        # creature agree, then show the new preset
        comp = self.selected_comp()
        res = self.run(lambda: se.set_creature_color(self.text, comp["id"], cols))
        if res is not None:
            if res != self.text:
                self.mark(True)
            self.text = res
        self.refresh_companions()
        self.status.set(f"Saved color preset '{name}'. It is available for every "
                        "creature and in Add Companion.")

    def delete_color_preset(self):
        name = self.c_preset.get()
        if name not in self.color_presets:
            messagebox.showinfo("Delete preset", "Only presets you saved yourself can "
                                "be deleted.")
            return
        if not messagebox.askyesno("Delete preset", f"Delete the preset '{name}'?"):
            return
        del self.color_presets[name]
        save_color_presets(self.color_presets)
        self.refresh_companions()                  # the box re-reads what the creature has
        self.status.set(f"Deleted color preset '{name}'.")

    def on_comp_select(self, _evt=None):
        self.fill_comp_form(self.selected_comp())

    def apply_companion(self):
        comp = self.selected_comp()
        if not comp:
            return

        def changed(key):
            return self.c_entries[key].get().strip() != self.c_shown.get(key, "")

        def val(key):
            return self.c_entries[key].get().strip() if changed(key) else None

        attrs = {n: self.c_entries[n].get().strip() for n in ATTR_KEYS if changed(n)}
        if not any(changed(k) for k, _ in COMP_FIELDS if k in self.c_entries):
            self.status.set("No companion changes to apply.")
            return
        res = self.run(lambda: se.edit_companion(
            self.text, comp["id"], level=val("level"), attrs=attrs or None,
            resilience=val("resilience"), bond=val("bond"), health=val("health"),
            base=val("base"), quality=val("quality"), name=val("name")))
        if res is None:
            return
        new_text, notes = res
        self.text = new_text
        self.refresh_companions()
        self.mark(True)
        self.status.set(f"Updated {comp['name']}.  " + " ".join(notes) +
                        "  (press Save to write the file)")
        if notes:
            messagebox.showinfo("Note", "\n\n".join(notes))

    def add_companion_dialog(self):
        if self.text is None:
            return
        choices = se.species_choices(self.learned)
        party_n = sum(1 for c in self.comps if c["location"] == "party")
        full = party_n >= se.MAX_PARTY
        dlg = tk.Toplevel(self)
        dlg.title("Add Companion")
        dlg.transient(self)
        dlg.resizable(False, False)
        frm = ttk.Frame(dlg, padding=14)
        frm.pack(fill="both", expand=True)
        ttk.Label(frm, text="Creature:").grid(row=0, column=0, sticky="w", pady=4)
        species = ttk.Combobox(frm, values=[c[0] for c in choices], state="readonly",
                               width=46)
        species.grid(row=0, column=1, sticky="w", padx=8)
        species.current(0)
        ttk.Label(frm, text="Or internal name:").grid(row=1, column=0, sticky="w", pady=4)
        custom = ttk.Entry(frm, width=45)
        custom.grid(row=1, column=1, sticky="w", padx=8)
        ttk.Label(frm, foreground=PALETTE["muted"], text=(
            "(optional, overrides the list, e.g. /Game/Pawns/Animals/Gecko/BP_Gecko."
            "BP_Gecko_C)")).grid(row=2, column=1, sticky="w", padx=8)
        warn = tk.StringVar(value="")
        ttk.Label(frm, textvariable=warn, foreground=PALETTE["muted"], wraplength=380,
                  justify="left").grid(row=3, column=1, sticky="w", padx=8)
        ttk.Label(frm, text="Nickname (optional):").grid(row=4, column=0, sticky="w",
                                                         pady=4)
        nick = ttk.Entry(frm, width=26)
        nick.grid(row=4, column=1, sticky="w", padx=8)
        ttk.Label(frm, text="Quality:").grid(row=5, column=0, sticky="w", pady=4)
        quality = ttk.Combobox(frm, values=se.QUALITY_NAMES, state="readonly", width=12)
        quality.grid(row=5, column=1, sticky="w", padx=8)
        quality.current(0)
        ttk.Label(frm, text="Base Level:").grid(row=6, column=0, sticky="w", pady=4)
        base = ttk.Entry(frm, width=8)
        base.grid(row=6, column=1, sticky="w", padx=8)
        base.insert(0, "0")
        ttk.Label(frm, text="Level:").grid(row=7, column=0, sticky="w", pady=4)
        level = ttk.Entry(frm, width=8)          # empty = base level + 1
        level.grid(row=7, column=1, sticky="w", padx=8)
        ttk.Label(frm, foreground=PALETTE["muted"], text="(empty = base + 1)").grid(
            row=7, column=1, sticky="w", padx=(80, 0))
        ttk.Label(frm, text="Color:").grid(row=8, column=0, sticky="w", pady=4)
        colorbox = ttk.Combobox(frm, values=["Default"], state="readonly", width=30)
        colorbox.grid(row=8, column=1, sticky="w", padx=8)
        colorbox.current(0)

        def chosen_class():
            typed = custom.get().strip()
            return typed if typed else choices[species.current()][1]

        def sync_color(*_):
            """Offer only the presets that apply to the chosen creature (Rust: geckos)."""
            warn.set(se.species_warning(chosen_class()))
            names = ["Default"] + list(self.preset_table(chosen_class()))
            colorbox.configure(values=names)
            if colorbox.get() not in names:
                colorbox.current(0)

        species.bind("<<ComboboxSelected>>", sync_color)
        custom.bind("<KeyRelease>", sync_color)
        sync_color()
        ttk.Label(frm, text="Add to:").grid(row=9, column=0, sticky="nw", pady=4)
        dest = tk.StringVar(value="stable" if full else "party")
        box = ttk.Frame(frm)
        box.grid(row=9, column=1, sticky="w", padx=8)
        ttk.Radiobutton(
            box, variable=dest, value="party",
            text=f"Party ({party_n}/{se.MAX_PARTY} active)" + ("  - full" if full else ""),
            state="disabled" if full else "normal").pack(anchor="w")
        ttk.Radiobutton(box, text="Stable", variable=dest, value="stable").pack(anchor="w")
        ttk.Label(frm, foreground=PALETTE["muted"], wraplength=380, justify="left", text=(
            f"Only {se.MAX_PARTY} companions can follow you at once, so extras go in a "
            "stable. The game also limits your party by a 100-point budget (stronger "
            "creatures cost more), so a new companion may not be allowed to follow you "
            "until you free up points. The list holds every creature the game has "
            "reported, including ones you can't normally tame. To add a creature that isn't listed, type its "
            "internal name. Back up your save first.")).grid(row=10, column=0, columnspan=2,
                                                           sticky="w", pady=(10, 0))

        def do_add():
            typed = custom.get().strip()
            if typed:
                cls, info = typed, None
            else:
                _label, cls, info = choices[species.current()]
            picked = colorbox.get()
            if self.apply_add(cls, info, level.get().strip(), nick.get(), dest.get(),
                              self.preset_table(cls).get(picked),
                              base.get().strip(), quality.get()):
                dlg.destroy()

        row = ttk.Frame(frm)
        row.grid(row=11, column=0, columnspan=2, sticky="e", pady=(12, 0))
        ttk.Button(row, text="Add", command=do_add).pack(side="left")
        ttk.Button(row, text="Cancel", command=dlg.destroy).pack(side="left", padx=6)
        dlg.grab_set()

    def apply_add(self, cls, info, level, nickname, destination, color=None,
                  base=0, quality=0):
        before = {c["id"] for c in self.comps}
        res = self.run(lambda: se.add_companion(self.text, cls, level, nickname, info,
                                                destination, color, base, quality))
        if res is None:
            return False
        self.text, where, notes = res
        self.refresh_companions()
        self.mark(True)
        new = [c for c in self.comps if c["id"] not in before]
        if new:
            self.ctree.selection_set(new[0]["id"])
            self.on_comp_select()
        self.status.set(f"Added {new[0]['label'] if new else 'companion'}.  " +
                        " ".join(notes) + "  (press Save to write the file)")
        if any(n.startswith("UNVERIFIED") for n in notes):
            messagebox.showwarning("Unverified creature", "\n".join(
                n for n in notes if n.startswith("UNVERIFIED")))
        hints = [n for n in notes
                 if n in (se.BASE_LEVEL_HINT, se.LEVEL_HINT, se.species_warning(cls))]
        if hints:
            messagebox.showinfo("Note", "\n\n".join(hints))
        return True

    def duplicate_selected_companion(self):
        comp = self.selected_comp()
        if not comp:
            return
        copy_items = False
        if comp["inventory"]:
            copy_items = messagebox.askyesnocancel(
                "Duplicate inventory?",
                f"This companion's inventory holds {comp['inventory']} items. Do you "
                "want to duplicate the inventory as well?\n\nYes: copy the items too\n"
                "No: the copy gets an empty inventory")
            if copy_items is None:
                return
        res = self.run(lambda: se.duplicate_companion(self.text, comp["id"],
                                                      with_inventory=copy_items))
        if res is None:
            return
        self.text, new_id, where, notes = res
        self.refresh_companions()
        self.mark(True)
        if self.ctree.exists(new_id):
            self.ctree.selection_set(new_id)
            self.ctree.see(new_id)
            self.on_comp_select()
        self.status.set(f"Duplicated {comp['label']} into your {where}.  " +
                        " ".join(notes) + "  (press Save to write the file)")
        if notes:
            messagebox.showinfo("Duplicated", "\n".join(notes))

    def delete_selected_companion(self):
        comp = self.selected_comp()
        if not comp:
            return
        if not messagebox.askyesno(
                "Delete companion",
                (f"This companion's inventory holds {comp['inventory']} items. They "
                 "will be deleted with it.\n\n" if comp["inventory"] else "") +
                f"Delete {comp['label']} completely?\n\nIt is removed from the save as "
                "if it had never existed. This can't be undone, except by not saving "
                "(or restoring your backup).", icon="warning", default="no"):
            return
        res = self.run(lambda: se.delete_companion(self.text, comp["id"]))
        if res is None:
            return
        self.text = res
        self.refresh_companions()
        self.mark(True)
        self.status.set(f"Deleted {comp['label']}  (press Save to write the file)")

    def move_selected_companion(self):
        """Summon a stabled companion, or send a summoned one to a stable."""
        comp = self.selected_comp()
        if not comp:
            return
        to = "stable" if comp["location"] == "party" else "party"
        res = self.run(lambda: se.move_companion(self.text, comp["id"], to))
        if res is None:
            return
        self.text = res
        self.refresh_companions()
        self.mark(True)
        if self.ctree.exists(comp["id"]):
            self.ctree.selection_set(comp["id"])
            self.ctree.see(comp["id"])
            self.on_comp_select()
        done = "sent to a stable" if to == "stable" else "summoned into your party"
        self.status.set(f"{comp['label']}: {done}  (press Save to write the file)")

    def revive_selected(self):
        comp = self.selected_comp()
        if not comp:
            return
        res = self.run(lambda: se.revive_companion(self.text, comp["id"]))
        if res is None:
            return
        self.text = res
        self.refresh_companions()
        self.mark(True)
        self.status.set(f"Revived {comp['name']}: health restored, resilience restored  "
                        "(press Save to write the file)")

    def revive_all_companions(self):
        count = len(self.comps)
        if not count or not messagebox.askyesno(
                "Heal/Revive All",
                f"Restore health and resilience of all {count} companions, "
                "in your party and in the stables?"):
            return
        res = self.run(lambda: se.revive_all(self.text))
        if res is None:
            return
        self.text = res
        self.refresh_companions()
        self.mark(True)
        self.status.set(f"Healed/revived {count} companions  (press Save to write the file)")

    # ----- faction tab
    def build_faction_tab(self, tab):
        box = ttk.LabelFrame(tab, text="Faction", padding=8)
        box.pack(fill="x")
        self.f_info = tk.StringVar(value="Open a .plr character save to use this tab.")
        ttk.Label(box, textvariable=self.f_info, justify="left").pack(anchor="w")

        cp = ttk.LabelFrame(tab, text="Contribution points", padding=8)
        cp.pack(fill="x", pady=(8, 0))
        ttk.Label(cp, text="Balance").grid(row=0, column=0, sticky="w")
        self.f_cp = ttk.Entry(cp, width=10)
        self.f_cp.grid(row=0, column=1, padx=6)
        self.f_cp.bind("<Return>", lambda e: self.apply_cp())
        self.f_cp_btn = ttk.Button(cp, text="Set points", command=self.apply_cp,
                                   state="disabled")
        self.f_cp_btn.grid(row=0, column=2)
        ttk.Label(cp, foreground=PALETTE["muted"], wraplength=560, justify="left", text=(
            "The balance you have to spend with your faction (whole numbers, 0 to "
            f"{se.MAX_CP:,}). The game only reads it when you load the save.")
                  ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(6, 0))

        fac = ttk.LabelFrame(tab, text="Current faction", padding=8)
        fac.pack(fill="x", pady=(8, 0))
        self.f_faction = ttk.Combobox(fac, state="disabled", width=30, values=[])
        self.f_faction.grid(row=0, column=0, padx=(0, 6))
        self.f_fac_btn = ttk.Button(fac, text="Change faction",
                                    command=self.apply_faction, state="disabled")
        self.f_fac_btn.grid(row=0, column=1)
        ttk.Label(fac, foreground=PALETTE["muted"], wraplength=560, justify="left", text=(
            "Only the faction you are in is changed. Your standing with each faction "
            "and any faction quests or unlocks are not touched (their format isn't "
            "known), so after switching they may not match. Back up your save first."
            )).grid(row=1, column=0, columnspan=2, sticky="w", pady=(6, 0))
        self.build_tier_box(tab)

    def build_unlocks_tab(self, tab):
        self.build_schematic_box(tab)
        self.build_spell_box(tab)

    def build_spell_box(self, tab):
        box = ttk.LabelFrame(tab, text="Spells", padding=8)
        box.pack(fill="x", pady=4)
        self.sp_tree = ttk.Treeview(box, columns=("spell", "status"), show="headings",
                                    height=14, selectmode="browse")
        for col, text, w in [("spell", "Spell", 200), ("status", "Status", 120)]:
            self.sp_tree.heading(col, text=text)
            self.sp_tree.column(col, width=w, anchor="w")
        self.sp_tree.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        self.sp_all_btn = ttk.Button(row, text="Unlock all spells", state="disabled",
                                     command=lambda: self.apply_unlock_spells(None))
        self.sp_all_btn.pack(side="left")
        self.sp_one_btn = ttk.Button(row, text="Unlock selected", state="disabled",
                                     command=lambda: self.apply_unlock_spells("one"))
        self.sp_one_btn.pack(side="left", padx=(6, 0))
        ttk.Label(row, foreground=PALETTE["muted"], wraplength=440, justify="left", text=(
            "A spell counts as learned when its story step is in your save "
            "(the dialogue that teaches it, or owning a basic staff for Frost Shard). "
            "This adds those steps. Not yet tested in the game; back up first, "
            "and you may need to reload the save.")).pack(side="left", padx=10)

    def refresh_spells(self):
        self.sp_tree.delete(*self.sp_tree.get_children())
        on = getattr(self, "kind", None) == "SMALLAND_PLAYER"
        try:
            rows = se.spells_status(self.text) if on else []
        except SystemExit:
            rows = []
        for n, ok in rows:
            self.sp_tree.insert("", "end", iid=n, values=(n, "learned" if ok else "not learned"))
        missing = any(not ok for _n, ok in rows)
        self.sp_all_btn.configure(state="normal" if missing else "disabled")
        self.sp_one_btn.configure(state="normal" if missing else "disabled")

    def apply_unlock_spells(self, which):
        names = None
        if which == "one":
            sel = self.sp_tree.selection()
            if not sel:
                messagebox.showinfo("Unlock spell", "Select a spell in the list first.")
                return
            names = [sel[0]]
        what = names[0] if names else "every spell"
        if not messagebox.askyesno("Unlock spells", f"Unlock {what}?\n\nThis adds the story "
                                   "steps that teach it to your save. Back up your save first."):
            return
        res = self.run(lambda: se.unlock_spells(self.text, names))
        if res is None:
            return
        text, n = res
        if not n:
            self.status.set("Those spells are already learned.")
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set(f"Unlocked {n} spell(s)  (press Save to write the file)")

    def build_schematic_box(self, tab):
        box = ttk.LabelFrame(tab, text="Recipes and structures", padding=8)
        box.pack(fill="x", pady=4)
        self.sc_label = ttk.Label(box, text="")
        self.sc_label.pack(side="left")
        self.sc_btn = ttk.Button(box, text="Unlock all recipes and structures", state="disabled",
                                 command=self.apply_unlock_schematics)
        self.sc_btn.pack(side="left", padx=10)
        ttk.Label(box, foreground=PALETTE["muted"], wraplength=380, justify="left", text=(
            "Adds every step the game's files list for crafting recipes and building parts: "
            "the 11 schematics, found items, NPC talks, and parts placed. Cosmetic furniture "
            "is only partly covered. Not yet tested in the game; back up first.")).pack(side="left")

    def refresh_schematics(self):
        on = getattr(self, "kind", None) == "SMALLAND_PLAYER"
        try:
            have, tot = se.schematics_status(self.text) if on else (0, 0)
        except SystemExit:
            on, have, tot = False, 0, 0
        self.sc_label.configure(text=f"{have} of {tot} unlocked" if on else "")
        self.sc_btn.configure(state="normal" if on and have < tot else "disabled")

    def apply_unlock_schematics(self):
        if not messagebox.askyesno("Unlock recipes and structures", "Unlock all recipes and structures?\n\nThis adds "
                                   "the story steps that unlock them to your save. "
                                   "Back up your save first."):
            return
        res = self.run(lambda: se.unlock_schematics(self.text))
        if res is None:
            return
        text, n = res
        if not n:
            self.status.set("All schematics are already unlocked.")
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set(f"Unlocked {n} schematic entries  (press Save to write the file)")

    def build_tier_box(self, tab):
        box = ttk.LabelFrame(tab, text="Where you stand with each faction", padding=8)
        box.pack(fill="x", pady=(8, 0))
        cols = ("faction", "status", "tier", "xp")
        self.f_tree = ttk.Treeview(box, columns=cols, show="headings", height=4,
                                   selectmode="browse")
        for col, text, w in [("faction", "Faction", 140), ("status", "Status", 150),
                             ("tier", "Tier", 120), ("xp", "XP", 60)]:
            self.f_tree.heading(col, text=text)
            self.f_tree.column(col, width=w, anchor="w")
        self.f_tree.pack(fill="x")
        row = ttk.Frame(box)
        row.pack(fill="x", pady=(6, 0))
        self.f_tier2_btn = ttk.Button(row, text="Unlock tier 2",
                                      command=lambda: self.apply_unlock_tier(2),
                                      state="disabled")
        self.f_tier2_btn.pack(side="left")
        self.f_tier3_btn = ttk.Button(row, text="Unlock tier 3",
                                      command=lambda: self.apply_unlock_tier(3),
                                      state="disabled")
        self.f_tier3_btn.pack(side="left", padx=(6, 0))
        self.f_tree.bind("<<TreeviewSelect>>", lambda e: self.refresh_tier_buttons())
        ttk.Label(row, foreground=PALETTE["muted"], wraplength=440, justify="left", text=(
            "Select a faction, then press a button. No contribution points are "
            "taken. Tier 3 is the highest, so both buttons are greyed out there. "
            "A faction you haven't joined has not been tested.")).pack(side="left",
                                                                      padx=10)

    def selected_faction(self):
        sel = self.f_tree.selection()
        if sel:
            return sel[0]
        return (se.faction_info(self.text) or {}).get("faction", "")

    def refresh_tier_buttons(self):
        """Grey out a button when the selected faction is already at or above that tier."""
        path = self.selected_faction()
        on = bool(path) and getattr(self, "kind", None) == "SMALLAND_PLAYER" \
            and se.faction_info(self.text) is not None
        tier = se.faction_tier(self.text, path) if on else se.MAX_TIER
        self.f_tier2_btn.configure(state="normal" if on and tier < 2 else "disabled")
        self.f_tier3_btn.configure(state="normal" if on and tier < 3 else "disabled")

    def refresh_tiers(self, has_record):
        # keep the selected row only right after a tier change; a newly opened save,
        # an undo or a redo starts again on your own faction
        keep = self.f_tree.selection() if getattr(self, "_keep_tier_sel", False) else ()
        self._keep_tier_sel = False
        self.f_tree.delete(*self.f_tree.get_children())
        active = ""
        for p, e, act in se.faction_standings(self.text):
            t = se.tier_name(e)
            status = "your faction" if act else ""
            tier = f"Tier {t}" if t else ("Tier 1" if act else "no record")
            self.f_tree.insert("", "end", iid=p, values=(
                se.pretty_faction(p), status, tier, "" if e is None else e.get("XP", "")))
            if act:
                active = p
        if has_record:
            keep = [k for k in keep if self.f_tree.exists(k)] if hasattr(self.f_tree, "exists") \
                else [k for k in keep if k in self.f_tree.get_children()]
            pick = keep[0] if keep else active
            if pick:
                self.f_tree.selection_set(pick)
        self.refresh_tier_buttons()

    def apply_unlock_tier(self, tier):
        path = self.selected_faction()
        if not path:
            messagebox.showinfo(f"Unlock tier {tier}", "Select a faction in the list first.")
            return
        info = se.faction_info(self.text)
        extra = ""
        if info and path != info["faction"]:
            extra = ("\n\nThis is not the faction you are in. Giving a faction you "
                     "haven't joined a tier is untested and may not work.")
        if not messagebox.askyesno(
                f"Unlock tier {tier}",
                f"Set {se.pretty_faction(path)} to tier {tier}?\n\nNo contribution points "
                "are taken. Back up your save first." + extra):
            return
        text = self.run(lambda: se.unlock_tier(self.text, path, tier))
        if text is None:
            return
        self.text = text
        self._keep_tier_sel = True
        self.refresh()
        self.mark(True)
        self.status.set(f"{se.pretty_faction(path)} set to tier {tier}  "
                        "(press Save to write the file)")

    def refresh_faction(self):
        self.refresh_spells()
        self.refresh_schematics()
        fi = se.faction_info(self.text)
        extra = se.factions_in_save(self.text)
        fc = se.faction_choices(extra)
        self.faction_map = {lbl: p for lbl, p, _ in fc}
        self.f_faction.configure(values=[c[0] for c in fc])
        self.f_cp.delete(0, "end")
        self.f_faction.set("")
        if not fi:
            self.f_info.set("This save has no faction record (you haven't joined a "
                            "faction yet), so there is nothing to edit.")
            self.f_cp_btn.configure(state="disabled")
            self.f_fac_btn.configure(state="disabled")
            self.refresh_tiers(False)
            return
        act = next((e for p, e, a in se.faction_standings(self.text) if a), None)
        self.f_info.set(f"Faction: {fi['name']}     Tier: {se.tier_name(act) or 1}     "
                        f"Contribution points: {fi['cp']}")
        self.refresh_tiers(True)
        self.f_cp.insert(0, str(fi["cp"]))
        label = next((lbl for lbl, p in self.faction_map.items() if p == fi["faction"]),
                     fi["name"] if fi["faction"] else "")
        self.f_faction.set(label)
        self.f_cp_btn.configure(state="normal")
        self.f_fac_btn.configure(state="normal")

    def apply_cp(self):
        fi = se.faction_info(self.text)
        typed = self.f_cp.get().strip()
        n = self.run(lambda: se.parse_cp(typed))
        if n is None:
            return
        if fi and n == fi["cp"]:
            self.status.set("Contribution points already at that value.")
            return
        text = self.run(lambda: se.set_cp(self.text, n))
        if text is None:
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set(f"Contribution points set to {n}  (press Save to write the file)")

    def apply_faction(self):
        fi = se.faction_info(self.text)
        label = self.f_faction.get().strip()
        path = getattr(self, "faction_map", {}).get(label)
        if not path:
            messagebox.showerror("Can't do that", "Pick a faction from the list.")
            return
        if fi and path == fi["faction"]:
            self.status.set("You are already in that faction.")
            return
        if not messagebox.askyesno(
                "Change faction",
                f"Change your faction to {se.pretty_faction(path)}?\n\nYour standing "
                "with the factions and any faction quests are not changed, so they may "
                "not match. Back up your save first."):
            return
        text = self.run(lambda: se.set_faction(self.text, path))
        if text is None:
            return
        self.text = text
        self.refresh()
        self.mark(True)
        self.status.set(f"Faction changed to {se.pretty_faction(path)}  "
                        "(press Save to write the file)")

    def rename_item(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Rename Item", "Select an item in the list first.")
            return
        row = next((r for r in se.items(self.text) if r["id"] == sel[0]), None)
        if row is None:
            return
        cls = row["class"]
        new = simpledialog.askstring(
            "Rename item",
            f"Name to show for this item type everywhere in the editor "
            f"(file name: {row['raw']}).\nLeave empty to go back to the default name.",
            initialvalue=row["name"], parent=self)
        if new is None:
            return
        new = new.strip()
        if len(new) > 60:
            messagebox.showerror("Can't do that", "Keep the name to 60 characters or less.")
            return
        if new:
            self.item_names[cls] = new
        else:
            self.item_names.pop(cls, None)
        se.set_user_item_names(self.item_names)
        saved = save_item_names(self.item_names)
        self.refresh()
        self.status.set(
            f"Items of this type are now shown as '{se.item_label(cls)}'. This only "
            "changes the name in this editor, not in the game"
            + ("" if saved else " (couldn't save the name next to the editor)"))

    # ----- world tab
    def clear_player_ui(self):
        """Empty the character and companion tabs (a world file is open, or nothing is)."""
        self.tree.delete(*self.tree.get_children())
        try:
            self.grid.draw([])
        except Exception:
            pass
        for e in self.entries.values():
            e.delete(0, "end")
        self.comps = []
        self.slots_var.set("")
        self.ctree.delete(*self.ctree.get_children())
        self.fill_comp_form(None)
        self.f_info.set("Open a .plr character save to use this tab.")
        self.f_tree.delete(*self.f_tree.get_children())
        self.f_faction.set("")
        self.f_cp.delete(0, "end")
        self.set_enabled(False)
        self.mark(False)
        self.save_btn.configure(state="disabled")
        self.save_as_btn.configure(state="disabled")

    def go_tab(self, i):
        try:
            self.nb.select(i)
        except Exception:
            pass
        self.update_nav()

    def update_nav(self):
        """Light up the side-menu button of the page being shown."""
        try:
            cur = self.nb.index("current")
        except Exception:
            cur = 0
        for i, b in self.nav.items():
            b.configure(style="NavOn.TButton" if i == cur else "Nav.TButton")

    def show_tabs(self, world):
        try:
            for i, on in ((0, not world), (1, not world), (2, not world), (3, not world),
                          (4, world)):
                self.nb.tab(i, state="normal" if on else "disabled")
                if i in self.nav:
                    self.nav[i].configure(state="normal" if on else "disabled")
            self.nb.select(4 if world else 0)
        except Exception:
            pass
        self.update_nav()

    def build_world_tab(self, tab):
        box = ttk.LabelFrame(tab, text="World", padding=8)
        box.pack(fill="x")
        self.w_info = tk.StringVar(value="Open a .wld world save to use this tab.")
        ttk.Label(box, textvariable=self.w_info, justify="left").pack(anchor="w")

        env = ttk.LabelFrame(tab, text="Season, weather and time of day", padding=8)
        env.pack(fill="x", pady=(8, 0))
        ttk.Label(env, text="Season").grid(row=0, column=0, sticky="w", pady=3)
        self.w_season = ttk.Combobox(env, state="readonly", width=26, values=[])
        self.w_season.grid(row=0, column=1, sticky="w", padx=6)
        self.w_season_btn = ttk.Button(env, text="Set season", command=self.apply_season)
        self.w_season_btn.grid(row=0, column=2, sticky="w")

        ttk.Label(env, text="Weather").grid(row=1, column=0, sticky="w", pady=3)
        self.w_weather = ttk.Combobox(env, width=26, values=[])
        self.w_weather.grid(row=1, column=1, sticky="w", padx=6)
        wl = ttk.Frame(env)
        wl.grid(row=1, column=2, sticky="w")
        self.w_weather_btn = ttk.Button(wl, text="Set weather", command=self.apply_weather)
        self.w_weather_btn.pack(side="left")
        ttk.Label(wl, text="  for").pack(side="left")
        self.w_minutes = ttk.Entry(wl, width=5)
        self.w_minutes.pack(side="left", padx=3)
        self.w_minutes.insert(0, "20")
        ttk.Label(wl, text="minutes").pack(side="left")

        ttk.Label(env, text="Time of day").grid(row=2, column=0, sticky="w", pady=3)
        self.w_time = ttk.Entry(env, width=10)
        self.w_time.grid(row=2, column=1, sticky="w", padx=6)
        self.w_time_btn = ttk.Button(env, text="Set time (HH:MM)", command=self.apply_time)
        self.w_time_btn.grid(row=2, column=2, sticky="w")
        self.w_clock_var = tk.StringVar(value="")
        ttk.Label(env, textvariable=self.w_clock_var).grid(
            row=3, column=0, columnspan=3, sticky="w")

        cal = ttk.LabelFrame(tab, text="Clock settings (not confirmed - read this)", padding=8)
        cal.pack(fill="x", pady=(8, 0))
        ttk.Label(cal, justify="left", wraplength=800, text=(
            "The save stores how long ago the current day started, not the clock hour, so "
            "the editor needs two numbers it cannot read from the file. Day length is "
            "guessed; set it to the seconds one full in-game day really takes. To get the "
            "clock right, type the game clock you saw when you saved the file you just "
            "opened, then press Calibrate.")).grid(row=0, column=0, columnspan=4, sticky="w")
        ttk.Label(cal, text="Day length (seconds)").grid(row=1, column=0, sticky="w", pady=3)
        self.w_daylen = ttk.Entry(cal, width=8)
        self.w_daylen.grid(row=1, column=1, sticky="w", padx=6)
        ttk.Label(cal, text="A day starts at (clock)").grid(row=1, column=2, sticky="e")
        self.w_start = ttk.Entry(cal, width=8)
        self.w_start.grid(row=1, column=3, sticky="w", padx=6)
        ttk.Label(cal, text="Game clock when saved").grid(row=2, column=0, sticky="w")
        self.w_clock = ttk.Entry(cal, width=8)
        self.w_clock.grid(row=2, column=1, sticky="w", padx=6)
        self.w_cal_btn = ttk.Button(cal, text="Calibrate", command=self.calibrate_clock)
        self.w_cal_btn.grid(row=2, column=2, sticky="w")
        self.w_daylen.insert(0, f"{self.world_settings['day_length']:g}")
        self.w_start.insert(0, se.fmt_hhmm(self.world_settings["start_hour"]))

        clean = ttk.LabelFrame(tab, text="Clean up", padding=8)
        clean.pack(fill="x", pady=(8, 0))
        self.w_drop_btn = ttk.Button(clean, text="Erase all dropped items",
                                     command=self.erase_drops)
        self.w_drop_btn.grid(row=0, column=0, sticky="w", pady=3)
        ttk.Label(clean, text="Removes every item lying on the ground. Your buildings "
                  "are not touched.").grid(row=0, column=1, sticky="w", padx=8)
        self.w_res_btn = ttk.Button(clean, text="Refresh resources",
                                    command=self.refresh_res)
        self.w_res_btn.grid(row=1, column=0, sticky="w", pady=3)
        ttk.Label(clean, text="Brings back harvested plants, flint and berries. Hives, "
                  "doors and buildings are kept.").grid(row=1, column=1, sticky="w", padx=8)

        ttk.Label(tab, justify="left", wraplength=840, foreground=PALETTE["muted"], text=(
            "All four seasons and the weather names are the game's real ones. Summer was tested in game; what each weather "
            "looks like was not. An unknown typed weather name is replaced by sunny "
            "weather. Close the game and back up your world before saving. Every change can "
            "be undone with Undo.")).pack(
            anchor="w", pady=8)
        self.w_buttons = [self.w_season_btn, self.w_weather_btn, self.w_time_btn,
                          self.w_cal_btn, self.w_drop_btn, self.w_res_btn]
        self.set_world_enabled(False)

    def set_world_enabled(self, on):
        st = "normal" if on else "disabled"
        for b in self.w_buttons:
            b.configure(state=st)
        self.w_season.configure(state="readonly" if on else "disabled")
        self.w_weather.configure(state="normal" if on else "disabled")
        if not on:
            self.w_info.set("Open a .wld world save to use this tab.")
            self.w_clock_var.set("")

    def learn_world(self, text):
        """Remember season/weather names found in a world you open."""
        w = se.world_info(text)
        changed = False
        for key, field, choices in (("seasons", "season", se.season_choices),
                                    ("weathers", "weather", se.weather_choices)):
            p = w.get(field)
            known = {c[1] for c in choices(self.world_settings[key]) if c[2]}
            if p and se.ASSET_PATH_RE.match(p) and p not in known:
                self.world_settings[key].append(p)
                changed = True
        if changed:
            save_world_settings(self.world_settings)

    def read_daylen(self):
        try:
            d = float(self.w_daylen.get().strip())
        except ValueError:
            raise SystemExit("Day length must be a number of seconds.")
        if d <= 0:
            raise SystemExit("Day length must be more than 0 seconds.")
        return d

    def read_start(self):
        return se.parse_hhmm(self.w_start.get())

    def save_world_prefs(self, calibrated=None):
        try:
            self.world_settings["day_length"] = self.read_daylen()
            self.world_settings["start_hour"] = self.read_start()
        except SystemExit:
            return
        if calibrated is not None:
            self.world_settings["calibrated"] = calibrated
        save_world_settings(self.world_settings)

    def refresh_world(self):
        w = se.world_info(self.text)
        full = [c for c in w["containers"] if c["items"]]
        self.w_info.set(
            f"World: {w['name']}    game {w['game']}    saved {w['saved']}\n"
            f"Dropped items on the ground: {w['dropped']}    Buildings you placed: "
            f"{w['built']}    Hives saved: {w['hives']}\n"
            f"Harvested resources waiting to come back: {w['resources']}    Containers "
            f"saved: {len(w['containers'])} ({len(full)} with items)")
        sc = se.season_choices(self.world_settings["seasons"])
        wc = se.weather_choices(self.world_settings["weathers"])
        self.season_map = {lbl: p for lbl, p, _ in sc}
        self.weather_map = {lbl: p for lbl, p, _ in wc}
        self.w_season.configure(values=[c[0] for c in sc])
        self.w_weather.configure(values=[c[0] for c in wc])
        for box, table, cur in ((self.w_season, self.season_map, w["season"]),
                                (self.w_weather, self.weather_map, w["weather"])):
            label = next((lbl for lbl, p in table.items() if p == cur), None)
            box.set(label or (se.pretty_world_asset(cur) if cur else ""))
        try:
            hour = se.time_of_day(self.text, self.read_daylen(), self.read_start())
            self.w_clock_var.set(f"Game clock now: about {se.fmt_hhmm(hour)}"
                                 + ("" if self.world_settings["calibrated"]
                                    else "  (estimate, not calibrated)"))
            self.w_time.delete(0, "end")
            self.w_time.insert(0, se.fmt_hhmm(hour))
        except SystemExit:
            self.w_clock_var.set("Fix the clock settings below to see the time.")
        self.w_drop_btn.configure(
            text=f"Erase all dropped items ({w['dropped']})",
            state="normal" if w["dropped"] else "disabled")
        n = w["resources"] + w["respawning"] + w["destroyed"]
        self.w_res_btn.configure(state="normal" if n else "disabled")

    def world_edit(self, fn, message):
        """Apply a world edit: fn(text) -> new text. Returns True if it changed anything."""
        new = self.run(lambda: fn(self.text))
        if new is None:
            return False
        if new == self.text:
            self.status.set("Nothing to change.")
            return False
        self.text = new
        self.refresh_world()
        self.mark(True)
        self.status.set(message + "  (press Save to write the file)")
        return True

    def _pick(self, box, table, choices_fn, extra, what):
        typed = box.get().strip()
        path = table.get(typed)
        if path is None:
            if se.ASSET_PATH_RE.match(typed):
                path = typed
            else:
                raise SystemExit(f"Pick a {what} from the list, or type a full "
                                 "/Game/... name.")
        seen = {c[1] for c in choices_fn(extra) if c[2]}
        return path, path in seen

    def apply_season(self):
        pick = self.run(lambda: self._pick(
            self.w_season, self.season_map, se.season_choices,
            self.world_settings["seasons"], "season"))
        if pick is None:
            return
        path, seen = pick
        if not seen and not messagebox.askyesno(
                "Untested season name",
                f"'{se.pretty_world_asset(path)}' is a guessed name: it has never been "
                "seen in a real world save. The game may ignore it or fail to load.\n\n"
                "Back up your world first. Continue?"):
            return
        self.world_edit(lambda t: se.set_season(t, path),
                        f"Season set to {se.pretty_world_asset(path)}")

    def apply_weather(self):
        def go():
            path, seen = self._pick(self.w_weather, self.weather_map, se.weather_choices,
                                    self.world_settings["weathers"], "weather")
            return path, seen, float(self.w_minutes.get().strip())
        pick = self.run(go)
        if pick is None:
            return
        path, seen, minutes = pick
        if not seen and not messagebox.askyesno(
                "Untested weather name",
                f"'{se.pretty_world_asset(path)}' has never been seen in a real world save. "
                "When a made-up weather name was tried, the game replaced it with its "
                "default sunny weather. Pick a name from the list for a real one."
                "\n\nContinue anyway?"):
            return
        self.world_edit(lambda t: se.set_weather(t, path, minutes),
                        f"Weather set to {se.pretty_world_asset(path)} for "
                        f"{minutes:g} minutes")

    def apply_time(self):
        def go():
            return se.parse_hhmm(self.w_time.get()), self.read_daylen(), self.read_start()
        pick = self.run(go)
        if pick is None:
            return
        hour, day, start = pick
        if self.world_edit(lambda t: se.set_time_of_day(t, hour, day, start),
                           f"Time of day set to {se.fmt_hhmm(hour)}"):
            self.save_world_prefs()

    def calibrate_clock(self):
        def go():
            return se.calibrate_start_hour(self.world_base, se.parse_hhmm(self.w_clock.get()),
                                           self.read_daylen())
        start = self.run(go)
        if start is None:
            return
        self.w_start.delete(0, "end")
        self.w_start.insert(0, se.fmt_hhmm(start))
        self.save_world_prefs(calibrated=True)
        self.refresh_world()
        self.status.set(f"Calibrated: a day starts at {se.fmt_hhmm(start)} on the game "
                        "clock.")

    def erase_drops(self):
        n = se.world_info(self.text)["dropped"]
        if not messagebox.askyesno(
                "Erase dropped items",
                f"Remove all {n} items lying on the ground?\n\nBuildings are not touched. "
                "You can undo this before saving."):
            return
        counts = {}

        def fn(t):
            out, counts["n"] = se.erase_dropped(t)
            return out
        self.world_edit(fn, f"Erased {n} dropped items")

    def refresh_res(self):
        if not messagebox.askyesno(
                "Refresh resources",
                "Bring back harvested plants, flint and berries?\n\nHives, doors and "
                "buildings are kept. This was never tested in game. You can undo this "
                "before saving."):
            return
        info = {}

        def fn(t):
            out, info["c"] = se.refresh_resources(t)
            return out
        if self.world_edit(fn, "Resources refreshed"):
            c = info["c"]
            self.status.set(f"Refreshed {c['resources']} harvested resources, "
                            f"{c['timers']} respawn timers and {c['destroyed']} pickups"
                            "  (press Save to write the file)")

    def on_close(self):
        if self.confirm_discard():
            self.destroy()


if __name__ == "__main__":
    App().mainloop()
