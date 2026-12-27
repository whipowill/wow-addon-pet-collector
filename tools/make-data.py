#!/usr/bin/env python3
"""Writes the Data.lua of Pet Collector or Recipe Collector: every companion pet and mount, or every profession recipe, and where it comes from.

    MASTER_DATA_DIR=/path/to/server/data python3 tools/make-data.py

Which of the two it makes depends on the addon folder next to tools/. THE SAME FILE is in both repos: change both together.
Everything comes from an AzerothCore server's own data, read only: its world database in a local MySQL and its extracted client data. Settings are
environment variables:

    MASTER_DATA_DIR      the server's data folder, with dbc/ and maps/ in it                              default: ./data next to this folder
    MASTER_MYSQL_USER, MASTER_MYSQL_PASSWORD, MASTER_MYSQL_HOST, MASTER_MYSQL_DB   the world database      default: acore / acore / 127.0.0.1 / acore_world

The zone of a spawn is read from the terrain (zone maps overlap); places on the zone map come from WorldMapArea.dbc.
"""
import collections, os, re, struct, subprocess, sys

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
DATA = os.environ.get("MASTER_DATA_DIR", os.path.join(ROOT, "data"))
PETS = os.path.isdir(os.path.join(ROOT, "WillScarlet_PetCollector"))
OUT = os.path.join(ROOT, "WillScarlet_PetCollector" if PETS else "WillScarlet_RecipeCollector", "Data.lua")
SIZE, MERGE = 533.3333, 3.0         # yards of a terrain file; spawns of one creature closer than this (map units) are one place
CONTINENTS = {1: 1, 0: 2, 530: 3, 571: 4}   # map -> group (Kalimdor, Eastern Kingdoms, Outland, Northrend); 5 = dungeons and raids
WORLD_DROP = 12                     # dropped by more kinds of creatures than this: "world drop" instead of a list
PROFESSIONS = {171: "Alchemy", 164: "Blacksmithing", 333: "Enchanting", 202: "Engineering", 773: "Inscription", 755: "Jewelcrafting", 165: "Leatherworking",
               186: "Mining", 197: "Tailoring", 185: "Cooking", 129: "First Aid"}
STANDING = ["Hated", "Hostile", "Unfriendly", "Neutral", "Friendly", "Honored", "Revered", "Exalted"]
# pets that a script hands out, so no table knows them (as in the original game)
BY_HAND = {27445: "Fish up Mr. Pinchy in the Highland Mixed Schools of Terokkar Forest and make a wish", 33993: "Zul'Aman: use an Amani Hex Stick on the Forest Frogs",
           43952: "The Eye of Eternity: in Alexstrasza's Gift, after Malygos", 43956: "Wintergrasp: Knight Dameron, while the Alliance holds the keep",
           44077: "Wintergrasp: Stone Guard Mukar, while the Horde holds the keep", 49044: "Trial of the Grand Crusader: the tribute chest with 50 attempts left",
           49046: "Trial of the Grand Crusader: the tribute chest with 50 attempts left",
           19450: "Darkmoon Faire: bring Dark Iron Ale to Morja, then wait for the egg to hatch"}
BOXES_BY_HAND = {20393: "Hallow's End: trick or treat at any innkeeper", 54516: "Hallow's End: the Headless Horseman, through the Dungeon Finder",
                 54536: "Midsummer Fire Festival: Ahune, through the Dungeon Finder", 54537: "Love is in the Air: Apothecary Hummel, through the Dungeon Finder",
                 39883: "Hatches in a week from the Mysterious Egg of Geen, Sholazar Basin (Revered with The Oracles)", 54218: "Trading card game",
                 54535: "Brewfest: Coren Direbrew, through the Dungeon Finder"}
CLASS_MOUNTS = {5784: ("WARLOCK", 0, 20, "warlock"), 23161: ("WARLOCK", 0, 40, "warlock"), 13819: ("PALADIN", 1, 20, "paladin"), 23214: ("PALADIN", 1, 40, "paladin"),
                34769: ("PALADIN", 2, 20, "paladin"), 34767: ("PALADIN", 2, 40, "paladin"), 48778: ("DEATHKNIGHT", 0, 55, "")}      # spell: class, side, level, trainer
MOUNT_KIND = {48025: 2, 71342: 2, 72286: 2, 75614: 2, 54729: 1, 74856: 1, 75973: 1, 61442: 1, 61446: 1, 64731: 3}      # their speed is in a script: 1 flying, 2 both, 3 swimming
TEXT_LEVEL = {43952: 80, 43956: 77, 44077: 77, 49044: 80, 49046: 80, 54535: 78, 27445: 62, 33993: 70, 54516: 78, 54536: 78, 54537: 78, 39883: 75}      # from which level the ones above can be had (the bosses: dungeon finder)
JUNK = re.compile(r"\btest\b|\[PH\]|\bPH\b|^(OLD|zzOLD|DEP|NPC EQUIP|Monster -|QA)\b|deprecated|DND|\(old\)|UNUSED|^Test ", re.I)

def dbc(name):
    d = open(os.path.join(DATA, "dbc", name + ".dbc"), "rb").read()
    n, f, r, _ = struct.unpack("<4I", d[4:20])
    s = d[20 + n * r:]
    return ([struct.unpack_from("<%di" % f, d, 20 + i * r) for i in range(n)], lambda o: s[o:s.index(b"\0", o)].decode("utf8"),
            [struct.unpack_from("<%df" % f, d, 20 + i * r) for i in range(n)])

def sql(q):
    env = os.environ.get
    r = subprocess.run(["mysql", "-u" + env("MASTER_MYSQL_USER", "acore"), "-p" + env("MASTER_MYSQL_PASSWORD", "acore"), "-h" + env("MASTER_MYSQL_HOST", "127.0.0.1"),
                        env("MASTER_MYSQL_DB", "acore_world"), "-N", "-B", "-e", q], capture_output=True, text=True)
    if r.returncode:
        sys.exit("mysql failed: " + r.stderr)
    return [l.split("\t") for l in r.stdout.split("\n") if l]

def lua(s):
    return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'

# ------------------------------------------------------------------------------------------------ places
grids = {}
def area_at(m, x, y):
    gx, gy = 32 - x / SIZE, 32 - y / SIZE
    key = (m, int(gx), int(gy))
    if key not in grids:
        grids[key] = None
        fn = os.path.join(DATA, "maps", "%03d%02d%02d.map" % key)
        if os.path.exists(fn):
            d = open(fn, "rb").read()
            off = struct.unpack_from("<I", d, 12)[0]
            flags, whole = struct.unpack_from("<HH", d, off + 4)
            grids[key] = [whole] * 256 if flags & 1 else struct.unpack_from("<256H", d, off + 8)
    g = grids[key]
    return g[(int(16 * gx) & 15) * 16 + (int(16 * gy) & 15)] if g else 0

# Three cities lie inside a mountain, under a ruin or in a ship. The map files only know the ground above them, which belongs to the zone around: who stands
# this far below that ground, within the map of the city, is in the city. (Those at the gates of Ironforge stand on the ground and stay in Dun Morogh.)
BELOW = {0: ((1537, 90), (1497, 51)), 530: ((3557, 90),)}         # map -> (city, how far below)
grounds = {}
def ground_at(m, x, y):
    """height of the open ground, or None"""
    gx, gy = 32 - x / SIZE, 32 - y / SIZE
    key = (m, int(gx), int(gy))
    if key not in grounds:
        grounds[key] = None
        fn = os.path.join(DATA, "maps", "%03d%02d%02d.map" % key)
        if os.path.exists(fn):
            d = open(fn, "rb").read()
            off = struct.unpack_from("<I", d, 20)[0]
            flags, low, high = struct.unpack_from("<Iff", d, off + 4)
            n = 129 * 129                   # no heights: flat; else as 16 bit, 8 bit or plain numbers
            grounds[key] = ([low] * n if flags & 1 else [low + v * (high - low) / 65535 for v in struct.unpack_from("<%dH" % n, d, off + 16)] if flags & 2 else
                            [low + v * (high - low) / 255 for v in struct.unpack_from("<%dB" % n, d, off + 16)] if flags & 4 else struct.unpack_from("<%df" % n, d, off + 16))
    g = grounds[key]
    return g[round(gx % 1 * 128) * 129 + round(gy % 1 * 128)] if g else None

rows, st, _ = dbc("AreaTable")
parent, area_name = {r[0]: r[2] for r in rows}, {r[0]: st(r[11]) for r in rows}
def zone_of(a):
    while parent.get(a):
        a = parent[a]
    return a
rows, st, fl = dbc("WorldMapArea")
wma = {(r[1], r[2]): f[4:8] for r, f in zip(rows, fl) if r[2]}      # left, right (world y), top, bottom (world x)
rows, st, _ = dbc("Map")
instance = {r[0]: st(r[5]) for r in rows if r[2] in (1, 2)}

rows, st, _ = dbc("LFGDungeons")    # the levels of the dungeon finder: zones by name, dungeons by map (normal ones, not the holiday bosses)
zone_level, map_level = {"Deadwind Pass": 56, "Crystalsong Forest": 78}, {}
for r in rows:
    if r[26] == 4:
        zone_level[st(r[1])] = zone_level["The " + st(r[1])] = (r[18] + r[19]) // 2 - 1        # its range is 2 wider below and 4 above than what lives there
    elif r[26] in (1, 2) and r[24] == 0 and r[25] != 15:
        map_level[r[23]] = min(map_level.get(r[23], 99), r[20])
# Lore Master's levels come first (owner rule: they are the authority); the dungeon finder is only for what it does not have
LORE = os.environ.get("MASTER_LORE_DIR", os.path.join(ROOT, "..", "wow-addon-loremaster", "WillScarlet_LoreMaster"))
lore_level = {}                     # area id, or minus a map id -> level
lore_name = {}                      # map id -> (expansion, its short name of the dungeon)
if os.path.isdir(LORE):
    for i, l in re.findall(r'^\{id=(\d+),name="[^\n]*?,lvl=(\d+),', open(os.path.join(LORE, "Zones.lua"), encoding="utf8").read(), re.M):
        lore_level[int(i)] = int(l)
    for l in open(os.path.join(LORE, "Data.lua"), encoding="utf8"):
        m = re.match(r"\{map=(\d+),name=", l)
        if m:
            v = {k: int(x) for k, x in re.findall(r"\b(lvl|rec)=(\d+)", l[:200])}
            lore_level[-int(m[1])] = max(lore_level.get(-int(m[1]), 0), v.get("lvl") or v.get("rec", 0))      # Naxxramas and Onyxia: as they are now
            short, exp = re.match(r'\{map=\d+,name="([^"]*)"', l)[1], int(re.search(r"\bexp=(\d)", l)[1])
            lore_name[int(m[1])] = max(lore_name.get(int(m[1]), (0, "")), (exp, short))
else:
    print("no Lore Master beside this folder: the levels come from the dungeon finder")
zones, zone_index = [], {}          # [(name, group)], key -> index from 1
def zone_id(key, name, group):
    if key not in zone_index:
        zones.append((name, group))
        zone_index[key] = len(zones)
    return zone_index[key]

def place(m, x, y, height=0):
    """(zone index, (x, y) on its map or None), or None"""
    if m in instance:
        return zone_id(-m, instance[m], 5), None
    if m not in CONTINENTS:
        return None
    if m == 571 and height > 560 and 5513.33 < x < 6066.67 and 222.495 < y < 1052.51:      # Dalaran hangs over the Crystalsong Forest; its map is in DungeonMap.dbc
        return zone_id(4395, "Dalaran", 4), ((1052.51 - y) / 830.015 * 100, (6066.67 - x) / 553.34 * 100)
    z = zone_of(area_at(m, x, y))
    for city, deep in BELOW.get(m, ()):
        left, right, top, bottom = wma[(m, city)]
        if right < y < left and bottom < x < top and height and (ground_at(m, x, y) or height) - height > deep:
            z = city
    if (m, z) not in wma:           # open sea and the like: the smallest zone map around it
        around = [((l - r) * (t - b), zz) for (mm, zz), (l, r, t, b) in wma.items() if mm == m and r < y < l and b < x < t]
        z = min(around)[1] if around else z
    if (m, z) not in wma:
        return None
    left, right, top, bottom = wma[(m, z)]
    at = ((left - y) / (left - right) * 100, (top - x) / (top - bottom) * 100)
    # the blood elf and draenei zones are on Outland's map but belong to the old continents
    group = 2 if area_name[z] in ("Eversong Woods", "Ghostlands", "Silvermoon City", "Isle of Quel'Danas") else 1 if area_name[z] in (
        "Azuremyst Isle", "Bloodmyst Isle", "The Exodar") else CONTINENTS[m]
    return zone_id(z, area_name[z], group), at if 0 <= at[0] <= 100 and 0 <= at[1] <= 100 else None

rows, _, _ = dbc("FactionTemplate")
fac = {r[0]: r for r in rows}
def friendly(template, player):
    c, p = fac.get(template), fac[player]
    return bool(c) and p[1] not in c[6:10] and (p[1] in c[10:14] or bool(c[4] & p[3]))
def hostile(template, player):
    c, p = fac.get(template), fac[player]
    return bool(c) and p[1] not in c[10:14] and (p[1] in c[6:10] or bool(c[5] & p[3]))
def side_of(template):              # who can deal with this NPC: 0 both, 1 Alliance, 2 Horde
    a, h = hostile(template, 1), hostile(template, 2)
    return 2 if a and not h else 1 if h and not a else 0
rows, st, _ = dbc("Faction")
faction_name = {r[0]: st(r[23]) for r in rows}

HOLIDAY = "holiday<>0 AND holiday NOT IN (283,284,285,353,400,420)"      # not the battleground weekends
holidays = {int(e): re.sub(r" (Building )?\(.*|: Gifts", "", d) for e, d in sql("SELECT eventEntry,description FROM game_event WHERE %s OR eventEntry IN (6,52)" % HOLIDAY)}

npc = {}                            # id (creature entry, or minus a game object entry) -> dict
def spawns(kind):
    creature = kind == "creature"
    ev = {int(g): int(e) for e, g in sql("SELECT eventEntry,guid FROM game_event_%s WHERE eventEntry>0" % kind)}
    q = "SELECT guid,id,map,position_x,position_y,position_z FROM %s WHERE spawnMask<>0" % kind
    found = sql(q)
    if creature:
        found += sql("SELECT c.guid,m.entry,c.map,c.position_x,c.position_y,c.position_z FROM creature_multispawn m JOIN creature c ON c.guid=m.spawnId WHERE c.spawnMask<>0")
    at = collections.defaultdict(list)
    for g, e, m, x, y, h in found:
        e = int(e) if creature else -int(e)
        at[e].append((int(m), float(x), float(y), float(h), ev.get(int(g))))
    return at
all_spawns = spawns("creature")
all_spawns.update(spawns("gameobject"))
creature = {int(r[0]): r for r in sql("SELECT entry,name,minlevel,maxlevel,`rank`,faction,lootid,pickpocketloot,skinloot,difficulty_entry_1,difficulty_entry_2,difficulty_entry_3 FROM creature_template")}
gobject = {int(r[0]): r for r in sql("SELECT entry,name,type,Data1 FROM gameobject_template")}
base_of = {}                        # heroic version -> the creature that is really spawned
for e, r in creature.items():
    for d in r[9:12]:
        if int(d):
            base_of[int(d)] = e

def use_npc(e):
    """remember an NPC or object as a source; returns its id"""
    if e not in npc:
        name = (creature[e][1] if e > 0 else gobject[-e][1])
        at, events = collections.OrderedDict(), set()
        for m, x, y, h, ev in all_spawns.get(e, []):
            p = place(m, x, y, h)
            if not p:
                continue
            events.add(ev)
            spots = at.setdefault(p[0], [])
            if p[1] and all((p[1][0] - o[0]) ** 2 + (p[1][1] - o[1]) ** 2 >= MERGE ** 2 for o in spots):
                spots.append(p[1])
        names = {holidays.get(ev) for ev in events}                        # by name: the Darkmoon Faire is three events, one for each of its places
        event = names.pop() if len(names) == 1 else None
        npc[e] = dict(name=name, side=side_of(int(creature[e][5])) if e > 0 else 0, event=event, at=at)
    return e

# ------------------------------------------------------------------------------------------------ what to look for
spells, st, _ = dbc("Spell")
spell = {r[0]: r for r in spells}
spell_name = lambda s: st_spell(spell[s][136])
st_spell = st
def taught(row):
    """the spells an item (spell id, trigger)*5 teaches"""
    out = []
    for i in range(0, 10, 2):
        s, trigger = int(row[i]), int(row[i + 1])
        if s <= 0 or s not in spell:
            continue
        if trigger == 6:
            out.append(s)
        out += [spell[s][116 + k] for k in range(3) if spell[s][71 + k] == 36]
    return out
item = {}
cols = ("entry,name,class,subclass,Quality,RequiredSkill,RequiredSkillRank,requiredspell,RequiredReputationFaction,RequiredReputationRank,FlagsExtra,bonding,BuyPrice,BuyCount,"
        "spellid_1,spelltrigger_1,spellid_2,spelltrigger_2,spellid_3,spelltrigger_3,spellid_4,spelltrigger_4,spellid_5,spelltrigger_5,AllowableRace,RequiredLevel")
for r in sql("SELECT %s FROM item_template" % cols):
    item[int(r[0])] = r
item_name = lambda i: item[i][1] if i in item else "item %d" % i

entries = {}                        # spell -> dict(name, items, ...)
items = collections.defaultdict(list)       # item -> the spells it teaches
if PETS:
    for i, r in item.items():
        for s in taught(r[14:24]):
            v = spell.get(s)
            k = next((k for k in range(3) if v and v[71 + k] == 28 and v[113 + k] == 41), None)     # summons a companion
            mount = k is None
            if mount:
                k = next((k for k in range(3) if v and v[71 + k] == 6 and v[95 + k] == 78), None)      # puts you on a mount
            if k is None or JUNK.search(r[1]):
                continue
            e = entries.setdefault(s, dict(name=spell_name(s), creature=v[110 + k], items=[]))
            e["items"].append(i)
            if mount:
                e["mount"] = MOUNT_KIND.get(s, int(207 in v[95:98]))
            items[i].append(s)
    for s, (cls, side, level, trainer) in CLASS_MOUNTS.items():
        entries[s] = dict(name=spell_name(s), creature=next(spell[s][110 + k] for k in range(3) if spell[s][95 + k] == 78), items=[], mount=0, cls=cls, side=side, level=level)
else:
    rows, _, _ = dbc("SkillLineAbility")
    for r in rows:
        v = spell.get(r[2])
        if r[1] not in PROFESSIONS or not v or not v[4] & 0x20 or JUNK.search(spell_name(r[2])):    # 0x20: a recipe
            continue
        makes = next((v[107 + k] for k in range(3) if v[71 + k] in (24, 157) and v[107 + k]), 0)
        if makes and (makes not in item or JUNK.search(item_name(makes))) or not spell_name(r[2]):
            continue
        entries[r[2]] = dict(name=spell_name(r[2]), items=[], skill=r[1], rank=r[7], yellow=r[11], auto=r[9] in (1, 2), makes=makes, need=0)
    for i, r in item.items():
        for s in taught(r[14:24]):
            if s in entries and i not in entries[s]["items"] and not JUNK.search(r[1]):
                entries[s]["items"].append(i)
                items[i].append(s)
print(len(entries), "entries,", len(items), "items that teach one")
def loot_rows(table):
    out = collections.defaultdict(list)
    for e, i, ref, chance, group, most in sql("SELECT Entry,Item,Reference,Chance,GroupId,MaxCount FROM %s_loot_template" % table):
        out[int(e)].append((int(i), abs(int(ref)), abs(float(chance)), int(group), int(most)))
    return out

# ------------------------------------------------------------------------------------------------ where the items come from
source = collections.defaultdict(list)      # item (or minus a spell) -> [tuple]
def add(key, *what):
    if what not in source[key]:
        source[key].append(what)

# --- loot lists, and the boxes and bags that hold an item: where those come from is looked up as well
refs = loot_rows("reference")
ref_cache = {}
def chances(rows, depth=0):
    """item we look for -> chance (0..1) from one loot list"""
    out = collections.defaultdict(float)
    groups = collections.defaultdict(list)
    for r in rows:
        groups[r[3]].append(r)
    for g, rs in groups.items():
        rest = max(0.0, 100 - sum(r[2] for r in rs))
        zero = sum(r[2] == 0 for r in rs)
        for i, ref, chance, _, most in rs:
            p = (chance if chance else rest / zero if g else 100) / 100
            p = min(p, 1.0)
            if ref:
                if depth < 6:
                    if ref not in ref_cache:
                        ref_cache[ref] = {}
                        ref_cache[ref] = chances(refs.get(ref, []), depth + 1)
                    for k, q in ref_cache[ref].items():
                        out[k] = 1 - (1 - out[k]) * (1 - p * (1 - (1 - q) ** max(1, most)))
            elif i in items:
                out[i] = 1 - (1 - out[i]) * (1 - p)
    return out
boxes = {}
for e, r in loot_rows("item").items():
    for i, p in chances(r).items():
        if e in item and not JUNK.search(item_name(e)) and e != i:
            boxes.setdefault(e, []).append((i, p))
ref_cache.clear()
for e, l in boxes.items():
    items.setdefault(e, [])
    for i, p in l:
        add(i, "C", e, float("%.2g" % (p * 100)))

# --- vendors
rows, _, _ = dbc("ItemExtendedCost")
extended = {r[0]: r for r in rows}
def coins(c):
    return " ".join("%d%s" % (n, u) for n, u in ((c // 10000, "g"), (c // 100 % 100, "s"), (c % 100, "c")) if n) or "free"
def price(i, ext):
    x, out = extended.get(ext), []
    if not x:
        return coins(int(item[i][12]))
    if x[1]: out.append("%d honor" % x[1])
    if x[2]: out.append("%d arena points" % x[2])
    out += ["%d %s" % (n, item_name(t)) for t, n in zip(x[4:9], x[9:14]) if t and n]
    if x[14]: out.append("arena rating %d" % x[14])
    return ", ".join(out)
vendor = collections.defaultdict(list)
for e, i, limit, ext in sql("SELECT entry,item,maxcount,ExtendedCost FROM npc_vendor ORDER BY entry,slot"):
    vendor[int(e)].append((int(i), int(limit), int(ext)))
def stock(e, seen=()):
    for i, limit, ext in vendor.get(e, []):
        if i < 0 and -i not in seen:
            yield from stock(-i, seen + (e,))
        elif i > 0:
            yield i, limit, ext
sold = [(e, i, limit, ext, None) for e in list(vendor) for i, limit, ext in stock(e)]
sold += [(int(e), int(i), int(l), int(x), int(ev)) for e, i, l, x, ev in sql(
    "SELECT c.id,v.item,v.maxcount,v.ExtendedCost,v.eventEntry FROM game_event_npc_vendor v JOIN creature c ON c.guid=v.guid")]
for e, i, limit, ext, ev in sold:
    if i in items and e in all_spawns and e in creature:
        add(i, "V", use_npc(e), price(i, ext), int(limit > 0), holidays.get(ev, ""))

# --- loot
dropped = collections.defaultdict(dict)     # item -> {(kind, creature): chance}
for kind, table, col in (("D", "creature", 6), ("P", "pickpocketing", 7), ("S", "skinning", 8)):
    lists = {e: chances(r) for e, r in loot_rows(table).items()}
    for e, r in creature.items():
        for i, p in lists.get(int(r[col]), {}).items():
            who = e if e in all_spawns else base_of.get(e, e)
            dropped[i][(kind, who)] = max(p, dropped[i].get((kind, who), 0))
pct = lambda p: float("%.2g" % (p * 100))
for i, d in dropped.items():
    here = {k: p for k, p in d.items() if k[1] in all_spawns} or {k: p for k, p in d.items() if not JUNK.search(creature[k[1]][1])}
    if len({creature[k[1]][1] for k in here}) > WORLD_DROP:
        lo, hi = min(int(creature[k[1]][2]) for k in here), max(int(creature[k[1]][3]) for k in here)
        add(i, "W", lo, hi, pct(sorted(here.values())[len(here) // 2]))
        best = sorted(here.values())[len(here) // 2]
        here = {k: p for k, p in here.items() if p >= 0.005 and p > 4 * best}      # the few that drop it much more often
        if len(here) > WORLD_DROP:
            here = {}
    for (kind, e), p in sorted(here.items(), key=lambda kv: -kv[1]):
        add(i, kind, use_npc(e), pct(p))
lists = {e: chances(r) for e, r in loot_rows("gameobject").items()}
for e, r in gobject.items():
    if int(r[2]) in (3, 25) and -e in all_spawns:
        for i, p in lists.get(int(r[3]), {}).items():
            add(i, "O", use_npc(-e), pct(p))
for i in list(source):              # an endless list of chests is a "world drop" as well
    chests = [s for s in source[i] if s[0] == "O"]
    if len({npc[s[1]]["name"] for s in chests}) > WORLD_DROP or len(chests) > 25:
        source[i] = [s for s in source[i] if s[0] != "O"] + [("X", "Chests and containers in the world", 1)]
for e, r in loot_rows("fishing").items():
    for i, p in chances(r).items():
        z = zone_of(e)
        m = next((k[0] for k in wma if k[1] == z), None)
        if m in CONTINENTS:
            add(i, "F", zone_id(z, area_name[z], CONTINENTS[m]), pct(p))

# --- quests
ALLIANCE, HORDE = 1101, 690
starter = collections.defaultdict(list)
for kind, sign in (("creature", 1), ("gameobject", -1)):
    for q, e in sql("SELECT quest,id FROM %s_queststarter" % kind):
        if sign * int(e) in all_spawns:
            starter[int(q)].append(sign * int(e))
quest_event = {}
for kind, sign in (("creature", 1), ("gameobject", -1)):
    for ev, q, e in sql("SELECT eventEntry,quest,id FROM game_event_%s_quest" % kind):
        if int(e) in (creature if sign > 0 else gobject):          # the orphans of Children's Week are called with a whistle: no spawn
            starter[int(q)].append(sign * int(e))
            quest_event[int(q)] = holidays.get(int(ev), "")
starts_from = {int(q): int(i) for i, q in sql("SELECT entry,startquest FROM item_template WHERE startquest>0")}
disabled = {int(e) for e, in sql("SELECT entry FROM disables WHERE sourceType=1")}
quest_skill = {}                    # what a quest that teaches a recipe asks for
mails = {e: chances(r) for e, r in loot_rows("mail").items()}
rewards = ["RewardItem%d" % k for k in range(1, 5)] + ["RewardChoiceItemID%d" % k for k in range(1, 7)]
for r in sql("SELECT q.ID,q.LogTitle,q.MinLevel,q.AllowableRaces,q.Flags,IFNULL(a.RewardMailTemplateID,0),q.RewardSpell,q.RewardDisplaySpell,IFNULL(a.RequiredSkillPoints,0),%s FROM quest_template q "
             "LEFT JOIN quest_template_addon a ON a.ID=q.ID" % ",".join("q." + c for c in rewards)):
    q, races = int(r[0]), int(r[3])
    if q in disabled or JUNK.search(r[1]) or r[1] == "Welcome!" or not starter.get(q) and q not in starts_from:
        continue
    side = 1 if races and not races & HORDE else 2 if races and not races & ALLIANCE else 0
    gives = {int(i) for i in r[9:] if int(i) in items} | set(mails.get(int(r[5]), {}))
    for s in {int(r[6]), int(r[7])}:
        gives |= {-t for t in [s] + ([spell[s][116 + k] for k in range(3) if spell[s][71 + k] == 36] if s in spell else []) if t in entries}
    for i in gives:
        who = use_npc(starter[q][0]) if starter.get(q) else 0
        add(i, "Q", q, r[1], side, int(r[2]), who, int(bool(int(r[4]) & 4096)), quest_event.get(q, ""))
        quest_skill[i] = min(quest_skill.get(i, 999), int(r[8]))

# --- achievements
rows, st, _ = dbc("Achievement")
achievement = {r[0]: (st(r[4]), r[1]) for r in rows}
for a, i, m in sql("SELECT ID,ItemID,MailTemplateID FROM achievement_reward"):
    for i in {int(i)} | set(mails.get(int(m), {})):
        if i in items and int(a) in achievement:
            add(i, "A", int(a), achievement[int(a)][0], {0: 2, 1: 1}.get(achievement[int(a)][1], 0))

if PETS:
    for s, (cls, side, level, trainer) in CLASS_MOUNTS.items():
        add(-s, "X", "Taught by %s trainers from level %d" % (trainer, level) if trainer else "Every death knight gets it with the first quests", level)
for i, text in list(BY_HAND.items()) + list(BOXES_BY_HAND.items()):
    if i in items and not source.get(i):
        add(i, "X", text, TEXT_LEVEL.get(i, 1))
for i in list(source):              # boxes nobody can get
    source[i] = [x for x in source[i] if x[0] != "C" or source.get(x[1])]

# --- crafted
rows, _, _ = dbc("SkillLineAbility")
for r in rows:
    v = spell.get(r[2])
    if r[1] in PROFESSIONS and v and v[4] & 0x20:
        for k in range(3):
            if v[71 + k] == 24 and v[107 + k] in items:
                add(v[107 + k], "K", PROFESSIONS[r[1]])

# --- trainers and discoveries (recipes only)
if not PETS:
    who = collections.defaultdict(list)
    for e, t in sql("SELECT CreatureId,TrainerId FROM creature_default_trainer"):
        if int(e) in all_spawns and int(e) in creature:
            who[int(t)].append(int(e))
    lessons = collections.defaultdict(list)
    for t, s, cost, rank, need in sql("SELECT TrainerId,SpellId,MoneyCost,ReqSkillRank,ReqAbility1 FROM trainer_spell"):
        s = int(s)
        for x in [s] + ([spell[s][116 + k] for k in range(3) if spell[s][71 + k] == 36] if s in spell else []):
            if x in entries and who.get(int(t)):
                lessons[x].append((int(t), int(cost), int(rank), int(need)))
    for s, l in lessons.items():
        entries[s]["rank"] = max(1, min(x[2] for x in l))
        if all(x[3] for x in l) and l[0][3] in spell:
            entries[s]["need"] = l[0][3]
        everyone = sorted({e for x in l for e in who[x[0]]})
        cost = coins(min(x[1] for x in l))
        if len(everyone) > 4:
            add(-s, "T", 0, cost, len(everyone))
        else:
            for e in everyone:
                add(-s, "T", use_npc(e), cost)
    user = {}
    for i, x in item.items():           # books that are read for a discovery
        for t in taught(x[14:24]) + [int(v) for v in x[14:24] if int(v) > 0]:
            user.setdefault(t, int(x[6]))
    found = {}
    for s, by, chance, points in sql("SELECT spellId,reqSpell,chance,reqSkillValue FROM skill_discovery_template"):
        if int(s) in entries and "QA VERSION" not in (spell_name(int(by)) if int(by) in spell else ""):
            add(-int(s), "I", spell_name(int(by)) if int(by) in spell else "", float("%.2g" % float(chance)))
            by = int(by)
            found[int(s)] = min(found.get(int(s), 999), max(int(points), entries[by]["rank"] if by in entries else user.get(by, 0) if by else 0))
    for s, e in entries.items():
        if source.get(-s) and s in found and e["rank"] <= 1:
            e["rank"] = found[s] if found[s] > 1 else max(1, e["yellow"])       # nothing says it: from where it gets easier
        elif e["rank"] <= 1 and quest_skill.get(-s, 0) > 1:
            e["rank"] = quest_skill[-s]
        if e["auto"] and not source.get(-s) and not any(source.get(i) for i in e["items"]):
            add(-s, "B")

# ------------------------------------------------------------------------------------------------ write
val = lambda v: lua(v) if isinstance(v, str) else "%g" % v if isinstance(v, float) else str(v)
def requirement(i):
    """extra conditions printed on the item"""
    r = item[i]
    if int(r[8]) and int(r[8]) in faction_name:
        return "%s with %s" % (STANDING[int(r[9])], faction_name[int(r[8])])
out = ["-- GENERATED by tools/make-data.py from the server's own tables and .dbc files. Do not edit by hand.", "local _, ns = ...", ""]
body, used, unknown, used_boxes = [], set(), 0, set()
def where_of(srcs, depth=0):
    """the zones of a list of sources, boxes included"""
    where = set()
    for x in srcs:
        kind, a = x[1], x[2:]
        ids = [a[0]] if kind in "VDPSOT" and a[0] else [a[4]] if kind == "Q" and a[4] else []
        used.update(ids)
        where |= {z for n in ids for z in npc[n]["at"]}
        if kind == "F":
            where.add(a[0])
        if kind == "C" and depth < 1:
            used_boxes.add(a[0])
            where |= where_of([(0,) + y for y in source.get(a[0], []) if y[0] != "C"], 1)
    return where
index_key = {v: k for k, v in zone_index.items()}
for s, e in sorted(entries.items()):
    srcs = [(0,) + x for x in source.get(-s, [])]
    for i in e["items"]:
        srcs += [(i,) + x for x in source.get(i, [])]
    if not PETS and not srcs and not e["items"]:
        unknown += 1                # nothing teaches it: a leftover in the client's data
        continue
    good = [i for i in e["items"] if source.get(i)] or e["items"]
    where = where_of(srcs)
    f = ["n=" + lua(e["name"])]
    if PETS:
        f.append("c=%d" % e["creature"])
        if "mount" in e: f.append("mount=%d" % e["mount"])
        if "cls" in e:
            f += ["cls=" + lua(e["cls"]), "lvl=%d" % e["level"]]
            if e["side"]: f.append("side=%d" % e["side"])
    else:
        rank = max([e["rank"]] + [int(item[i][6]) for i in good[:1]])
        f += ["k=%d" % e["skill"], "r=%d" % rank]
        if e["makes"]: f.append("m=%d" % e["makes"])
        need = e["need"] or next((int(item[i][7]) for i in good if int(item[i][7]) in spell), 0)
        if need: f.append("need=" + lua(spell_name(need)))
    if good:
        i = good[0]
        f += ["i=%d" % i, "q=%d" % int(item[i][4])]
        if len(good) > 1: f.append("also={%s}" % ",".join(map(str, good[1:])))
        if "mount" in e:
            f.append("lvl=%d" % max(1, min(int(item[j][25]) for j in good)))
            if int(item[i][5]) == 762 and int(item[i][6]): f.append("ride=%d" % int(item[i][6]))
        sides = {int(item[j][10]) & 3 for j in good}
        if PETS and sides == {0}:           # some mounts say it by race
            races = [int(item[j][24]) & 1791 for j in good]
            if all(r and not r & HORDE for r in races): sides = {2}
            if all(r and not r & ALLIANCE for r in races): sides = {1}
        if sides == {1}: f.append("side=2")
        if sides == {2}: f.append("side=1")
        if requirement(i): f.append("rep=" + lua(requirement(i)))
        if int(item[i][11]) == 1: f.append("bop=1")
    srcs_text = ",".join("{%s}" % ",".join(val(v) for v in x) for x in srcs)
    f.append("src={%s}" % srcs_text)
    if not srcs:
        unknown += 1
    body.append("[%d]={%s}," % (s, ",".join(f)))
out += ["-- ns.Zones = { { name, group: 1 Kalimdor, 2 Eastern Kingdoms, 3 Outland, 4 Northrend, 5 dungeons and raids, typical level (0: none), full name if the first is a short one } }", "ns.Zones = {"]
for z, (n, g) in enumerate(zones, 1):
    if not lore_level.get(index_key[z]):
        print("no level in Lore Master:", n)
    short = lore_name.get(-index_key[z], (0, n))[1]          # dungeons: Lore Master's short names (owner rule); the full name is what the client says when you are in it
    out.append("{%s,%d,%d%s}," % (lua(short), g, lore_level.get(index_key[z]) or (map_level.get(-index_key[z], 0) if g == 5 else zone_level.get(n, 0)), "," + lua(n) if short != n else ""))
out += ["}", "", "-- ns.Npcs[creature, or minus an object] = { name, who can deal with it (0 all, 1 Alliance, 2 Horde), holiday or false, { [zone] = \"x,y,x,y\" (tenths of a map unit) } }", "ns.Npcs = {"]
for e in sorted(used):
    n = npc[e]
    out.append("[%d]={%s,%d,%s,{%s}}," % (e, lua(n["name"]), n["side"], lua(n["event"]) if n["event"] else "false", ",".join(
        '[%d]="%s"' % (z, ",".join("%d,%d" % (round(x * 10), round(y * 10)) for x, y in at[:12])) for z, at in n["at"].items())))
out += ["}", "", "-- ns.Boxes[item] = { name, sources as in ns.Entries, without the first field }", "ns.Boxes = {"]
for b in sorted(used_boxes):
    out.append("[%d]={%s,{%s}}," % (b, lua(item_name(b)), ",".join("{%s}" % ",".join(val(v) for v in x) for x in source.get(b, []) if x[0] != "C")))
out += ["}", "", "-- ns.Entries[spell] = { n name, i item that teaches it, q its quality, also = other such items, side (1 Alliance, 2 Horde only), rep, bop,",
        "--     pets: c creature; mounts also: mount 0 ground, 1 flying, 2 both, 3 swimming, lvl, ride (riding skill), cls (only for this class); recipes: k skill line, r skill needed, m item it makes, need = other knowledge needed,",
        "--     src = { { item or 0 (taught directly), kind, ... } } }: V vendor npc, price, limited, holiday; D drop / P pickpocket / S skinning npc, %; O object, %;",
        "--     W world drop lowest, highest level, %; X text, level; C container item, %; F fishing zone, %; Q quest, title, side, level, giver, daily, holiday; A achievement, name, side;",
        "--     K made by profession; T trainer npc (0 = any), price; I discovery by, %; B comes with the profession", "ns.Entries = {"] + body + ["}", ""]
open(OUT, "w", encoding="utf8").write("\n".join(out))
kinds = collections.Counter(k for s, e in entries.items() for k in {x[0] for i in [-s] + e["items"] for x in source.get(i, [])})
print("%d entries written, %d without a source, %d NPCs and objects, %d zones, %d KB" % (len(body), unknown, len(used), len(zones), os.path.getsize(OUT) // 1024))
print("entries per kind of source:", dict(kinds))
