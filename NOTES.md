# Pet Collector: developer notes (not for players)

## Layout
- This repo folder is the MASTER copy. The addon is the `WillScarlet_PetCollector/` subfolder; everything else stays outside it so it is not installed. Edit here, then copy the subfolder into the client's AddOns folder.
- `Journal.lua` (window, map marks, minimap button) and `tools/make-data.py` are **the same files** as in `wow-addon-recipecollector`: change both together. The script knows which addon it is by the folder.
- `PetCollector.lua`: what is this addon's own, in `ns.cfg` (texts, options, choices on the left, what is known). SavedVariables `PETM_DB`.
- `Data.lua`: **generated**, never edit by hand. Its format is described inside it.
- `Pictures.lua` and `Pictures/*.blp`: **generated** by `tools/make-pictures.py` (`MASTER_CLIENT_DIR` = the folder with Wow.exe; needs numpy and pillow); run it after `Data.lua` changed. The drawing is Beast Master's.

## Data
- `MASTER_DATA_DIR=<server data folder with dbc/ and maps/> python3 tools/make-data.py`; reads the world database in a local MySQL (`MASTER_MYSQL_*`), read only. Re-run after vendors, loot, quests or spawns changed.
- Only sources that can be reached are listed: spawned NPCs, quests that are not disabled. A drop from more than 12 kinds of creatures is a "world drop" with a level range.
- Boxes and bags are followed one step, to where they come from (`ns.Boxes`).
- Zone and dungeon levels and the short dungeon names are **Lore Master's** (owner rule), read from `../wow-addon-loremaster` (or `MASTER_LORE_DIR`); what it has no level for comes from the dungeon finder (`LFGDungeons.dbc`) and is printed.
- "Hide items above my level" (`e.level`, `SourceLevel` in `Journal.lua`): the easiest source your side can use, by quest level, world drop level or zone level (cities are open to all); recipes also need the level of their profession rank.
- Dalaran is recognised by its height above the Crystalsong Forest; its map bounds are in `DungeonMap.dbc`, not in `WorldMapArea.dbc`.
- What only a script hands out is written by hand in the generator (`BY_HAND`, `BOXES_BY_HAND`).
- 51 of the 162 pets have no source (promotions, trading cards, collector's editions). They are hidden by default.
- Mounts (274, 47 without a source): every item that teaches a mount, and `CLASS_MOUNTS` (only shown to that class). `mount=` in Data.lua says ground / flying / both / swimming; `MOUNT_KIND` in the generator holds those whose speed is in a script. Vendors and chests placed by scripts are in `BY_HAND`.
- One mount has no picture (Headless Horseman's Mount). Three pets have no picture (Mini Diablo and the two Winter helpers): the drawing script finds nothing to draw in their models.

## Seller picture
- `Carrier.tga` is the pet carrier of the game icon `INV_Box_PetCarrier_01` with its black background cut away. The game only finds new picture files after a restart.

## Ironforge, the Undercity, the Exodar (2026-12-26)
The map files only know the ground above these cities, so everybody inside was put in Dun Morogh, Tirisfal Glades or Azuremyst Isle. `BELOW` / `ground_at` in `tools/make-data.py`: who stands far below that ground, within the city's map, is in the city.

## Button on the world map (2026-12-27)
`MakeMapButton`: the same switch as the option in the cog menu; switching off also removes the mark set by hand. The addons share one row at the top left through the global list `WillScarletMapButtons`.
