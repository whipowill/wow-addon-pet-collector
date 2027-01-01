-- The window, the world map marks and the minimap button of Will Scarlet's Pet Collector, Recipe Collector, Bookworm and Keymaster (WotLK 3.3.5a).
-- THE SAME FILE is in all four addons: change them together. What differs is in ns.cfg, set by the file loaded before this one.
local ADDON, ns = ...
local cfg = ns.cfg
local ROWH, LEFT_ROWS, EROWH, ENTRY_ROWS = 22, 20, 28, 16
local DETAILW, DETAILH = 250, 442
local GOLD, BORDER = { 1, 0.82, 0 }, { 0.65, 0.55, 0.35 }
local GROUPS = { "Kalimdor", "Eastern Kingdoms", "Outland", "Northrend", "Dungeons" }
-- in the order of the year, like Loremaster
local SEASONS = { "Darkmoon Faire", "Lunar Festival", "Love is in the Air", "Noblegarden", "Children's Week", "Midsummer Fire Festival", "Brewfest", "Harvest Festival", "Hallow's End",
    "Day of the Dead", "Pilgrim's Bounty", "Winter Veil" }
local SIDES = { "Alliance", "Horde" }
local CHECK = "Interface\\RaidFrame\\ReadyCheck-Ready"
local UNKNOWN_ICON = "Interface\\Icons\\INV_Misc_QuestionMark"

local f, db
local all, vendors = {}, {}     -- entries; zone -> { [npc] = { { entry, source }, ... } }
local OWN = cfg.modes[2][1]                  -- the addon's own list on the left; the first one is "zones"
local sel = { mode = "zones", choice = {}, entry = nil }
local leftList, entryList, sourceList = {}, {}, {}
local search = ""
local target                                -- what is marked on the map: { zone, npc, entry }
local pins = {}
local Refresh

-- 3.3.5 safe helpers (SetSize / SetShown are newer API)
local function Size(fr, w, h) fr:SetWidth(w); fr:SetHeight(h) end
local function ShowIf(fr, on) if on then fr:Show() else fr:Hide() end end
local function ResetScroll(sc) sc.offset = 0; local sb = _G[sc:GetName() .. "ScrollBar"]; if sb then sb:SetValue(0) end end
local function Print(msg) DEFAULT_CHAT_FRAME:AddMessage("|cffd8a657" .. cfg.title .. ":|r " .. msg) end
local function MySide() return UnitFactionGroup("player") == "Alliance" and 1 or 2 end
local function Percent(p) return string.format(p >= 10 and "%.0f%%" or p >= 0.1 and "%.1f%%" or "%.2g%%", p) end
ns.Size, ns.ShowIf, ns.Print, ns.MySide = Size, ShowIf, Print, MySide

-- ------------------------------------------------------------------------------------------------ data
-- a source is { item, kind, ... }, see Data.lua
local function NpcOf(s)
    local kind = s[2]
    if kind == "Q" then return s[7] ~= 0 and s[7] or nil end
    if kind == "V" or kind == "D" or kind == "P" or kind == "S" or kind == "O" or kind == "T" then return s[3] ~= 0 and s[3] or nil end
end

local function SideOf(s)        -- 0 all, 1 Alliance, 2 Horde
    if s.side then return s.side end
    if s[2] == "Q" then return s[5] end
    if s[2] == "A" then return s[5] end
    if s[2] == "V" or s[2] == "T" then local n = ns.Npcs[NpcOf(s)]; return n and n[2] or 0 end
    return 0
end

local function HolidayOf(s)
    local npc = ns.Npcs[NpcOf(s)]
    if s[2] == "X" then              -- "Hallow's End: trick or treat..."
        local name = s[3]:match("^([^:]+):")
        for _, season in ipairs(SEASONS) do if season == name then return name end end
    end
    local own = s[2] == "V" and s[6] or s[2] == "Q" and s[9]
    return own and own ~= "" and own or npc and npc[3] or nil
end

-- calls fn(source, box) for every source, and for those of the boxes an item is in
local function EachSource(e, fn)
    for _, s in ipairs(e.src) do
        fn(s)
        if s[2] == "C" and ns.Boxes[s[3]] then
            for _, b in ipairs(ns.Boxes[s[3]][2]) do fn({ s[3], unpack(b) }, s[3]) end
        end
    end
end

-- from which level a source is within reach: a quest's own level, else the level of the easiest zone it is in. Cities are open to all
local OPEN = { ["Stormwind City"] = 1, ["Ironforge"] = 1, ["Darnassus"] = 1, ["The Exodar"] = 1, ["Orgrimmar"] = 1, ["Thunder Bluff"] = 1, ["Undercity"] = 1, ["Silvermoon City"] = 1,
    ["Shattrath City"] = 58, ["Dalaran"] = 68 }
local function ZoneLevel(z) return OPEN[ns.Zones[z][1]] or ns.Zones[z][3] end
local function SourceLevel(s)
    local kind, npc, low = s[2], ns.Npcs[NpcOf(s)], nil
    if kind == "Q" and s[6] > 1 then return s[6] end
    if kind == "W" then return s[3] end
    if kind == "X" then return s[4] end
    if kind == "F" then return ZoneLevel(s[3]) end
    if npc then for z in pairs(npc[4]) do low = math.min(low or 99, ZoneLevel(z)) end end
    return low or 1
end

local function Prepare()
    for id, e in pairs(ns.Entries) do
        e.id = id
        e.zones, e.kinds, e.seasons = {}, {}, {}
        local words, mine, other = { e.n:lower() }, false, false
        local low, lowOther        -- the easiest source for your side, and for the other one
        EachSource(e, function(s, box)
            if not box then e.kinds[s[2]] = true end
            local npc = ns.Npcs[NpcOf(s)]
            local season = cfg.seasons and HolidayOf(s)      -- listed under its season, not under the zone
            if season then e.seasons[season] = true end
            if npc then
                words[#words + 1] = npc[1]:lower()
                for z in pairs(npc[4]) do
                    if not season then e.zones[z] = true end
                    if s[2] == "V" and not box then
                        vendors[z] = vendors[z] or {}
                        vendors[z][NpcOf(s)] = vendors[z][NpcOf(s)] or {}
                        table.insert(vendors[z][NpcOf(s)], { e, s })
                    end
                end
            end
            if s[2] == "F" then e.zones[s[3]] = true end
            if s[2] == "Q" then words[#words + 1] = s[4]:lower() end
            if s[2] == "C" then words[#words + 1] = ns.Boxes[s[3]] and ns.Boxes[s[3]][1]:lower() or "" end
            if HolidayOf(s) then e.kinds.E = true; words[#words + 1] = HolidayOf(s):lower() end
            local side = SideOf(s)
            if not (s[2] == "C" and ns.Boxes[s[3]] and #ns.Boxes[s[3]][2] > 0) then       -- a box: what counts is where the box comes from
                local level = SourceLevel(s)
                if side == 0 or side == MySide() then low = math.min(low or 99, level) else lowOther = math.min(lowOther or 99, level) end
            end
            if not box then if side == 0 or side == MySide() then mine = true else other = true end end
        end)
        for _, z in ipairs(e.at or {}) do e.zones[z] = true; words[#words + 1] = ns.Zones[z][1]:lower() end      -- listed there too, wherever it comes from
        e.foreign = e.side and e.side ~= MySide() or not e.side and other and not mine     -- only the other faction can get it
        e.level = math.max(low or lowOther or 1, cfg.Level and cfg.Level(e) or 1)
        e.words = table.concat(words, "\n")
        all[#all + 1] = e
    end
    table.sort(all, function(a, b)
        if (a.r or 0) ~= (b.r or 0) then return (a.r or 0) < (b.r or 0) end
        if a.n ~= b.n then return a.n < b.n end
        return a.id < b.id
    end)
end

local function Icon(e)
    if not e.icon then e.icon = e.m and GetItemIcon(e.m) or not e.k and e.i and GetItemIcon(e.i) or select(3, GetSpellInfo(e.id)) or UNKNOWN_ICON end
    return e.icon
end

local function Color(e)
    local c = ITEM_QUALITY_COLORS[e.q or 1] or ITEM_QUALITY_COLORS[1]
    return c.r, c.g, c.b
end

-- does the entry pass the options; `counting`: for "12 of 50", so known ones and the search do not matter
local function Shown(e, counting)
    if db.hideUnknown and #e.src == 0 and not ns.Known(e) then return false end
    if db.hideForeign and e.foreign and not ns.Known(e) then return false end
    if db.hideHigh and e.level > UnitLevel("player") and not ns.Known(e) then return false end
    if cfg.Hidden and cfg.Hidden(e, db) then return false end
    if counting then return true end
    if db.hideKnown and ns.Known(e) then return false end
    return search == "" or e.words:find(search, 1, true) ~= nil
end

local function InChoice(e, mode, choice)
    if mode == "zones" then return (e.zones[choice] or e.seasons[choice]) and cfg.InZones(e, db) end
    return cfg.InChoice(e, choice)
end

local function Places(npc, zone)
    local t, n = {}, nil
    for v in (npc[4][zone] or ""):gmatch("%d+") do
        if n then t[#t + 1] = { n / 10, v / 10 }; n = nil else n = tonumber(v) end
    end
    return t
end

local function CurrentZone()
    local here, sub, inst = GetRealZoneText(), GetZoneText(), nil
    if IsInInstance() then inst = GetInstanceInfo() end
    for i, z in ipairs(ns.Zones) do
        if (z[4] or z[1]) == inst or z[1] == here or z[1] == sub then return i end
    end
end

-- ------------------------------------------------------------------------------------------------ sources as lines of text
local KIND = { D = "drops", P = "pickpocketed", S = "skinned" }
local function AddSource(e, s, box)
    local kind, id = s[2], NpcOf(s)
    local npc = ns.Npcs[id]
    local title, info = "", {}
    if kind == "V" then
        title = npc[1]
        info[1] = s[4]
        if s[5] == 1 then info[2] = "limited stock" end
    elseif kind == "T" then
        title = npc and npc[1] or "Any " .. (cfg.Trainer and cfg.Trainer(e) or "") .. " trainer"
        info[1] = npc and "trainer, " .. s[4] or s[4]
    elseif KIND[kind] then
        title = s[5] or npc[1]; info[1] = (s[5] and npc[1] .. ", " or "") .. KIND[kind] .. " " .. Percent(s[4])      -- s[5]: what it drops, when that is only a part of the way
    elseif kind == "O" then
        title = s[5] or npc[1]; info[1] = (s[5] and npc[1] .. ", " or "") .. Percent(s[4])
    elseif kind == "W" then
        title = "World drop"; info[1] = "level " .. s[3] .. "-" .. s[4]; info[2] = "about " .. Percent(s[5])
    elseif kind == "X" then
        title = s[3]
    elseif kind == "C" then
        title = "In: " .. (ns.Boxes[s[3]] and ns.Boxes[s[3]][1] or "a container"); info[1] = Percent(s[4])
    elseif kind == "F" then
        title = "Fishing"; info[1] = ns.Zones[s[3]][1]; info[2] = Percent(s[4])
    elseif kind == "Q" then
        title = ((s[10] or 0) > 0 and s[10] .. ". " or "Quest: ") .. s[4]       -- s[10]: the number of the step in a chain
        if cfg.Done and cfg.Done(s) then title = "|cff73cc73" .. title .. "|r"; info[1] = "done" end
        if npc and not info[1] then info[1] = npc[1] end
        if s[6] > 1 then info[#info + 1] = "level " .. s[6] end
        if s[8] == 1 then info[#info + 1] = "daily" end
    elseif kind == "A" then
        title = "Achievement: " .. s[4]
    elseif kind == "K" then
        title = "Made with " .. s[3]
    elseif kind == "I" then
        title = "Discovery"; info[1] = s[3] ~= "" and "while making " .. s[3] or "by chance"
    elseif kind == "B" then
        title = "Comes with the profession"
    end
    if kind ~= "X" and HolidayOf(s) then info[#info + 1] = "|cffff9933" .. HolidayOf(s) .. "|r" end
    local side = SideOf(s)
    if side ~= 0 and side ~= MySide() then info[#info + 1] = "|cffff5555" .. SIDES[side] .. " only|r" end
    local zones = {}
    if npc then
        for z in pairs(npc[4]) do zones[#zones + 1] = z end
        table.sort(zones, function(a, b) return ns.Zones[a][1] < ns.Zones[b][1] end)
    end
    for n = 1, math.max(1, math.min(#zones, 3)) do       -- one line per zone, so each can be shown on its map
        local z = zones[n]
        local text = table.concat(info, ", ")
        if z then text = ns.Zones[z][1] .. (text ~= "" and ", " .. text or "") end
        local where = z and ns.Zones[z][2] <= 4 and #Places(npc, z) > 0
        sourceList[#sourceList + 1] = { title = title, info = text, box = box, kind = kind, zone = where and z or nil, npc = where and id or nil }
    end
end

-- ------------------------------------------------------------------------------------------------ world map
local viewZone, viewC, viewZ     -- the zone of the map that is open
local function ViewedZone()
    local c, z = GetCurrentMapContinent(), GetCurrentMapZone()
    if not c or c < 1 or not z or z < 1 then return end
    if c ~= viewC or z ~= viewZ then
        viewC, viewZ, viewZone = c, z, nil
        local name = select(z, GetMapZones(c))
        for i, e in ipairs(ns.Zones) do if e[1] == name and e[2] <= 4 then viewZone = i end end
    end
    return viewZone
end

local UpdatePins
local function ClearTarget() target = nil; UpdatePins() end

-- the symbol says what is there: seller, trainer, quest (as in Loremaster), creature, chest
local SKULL = "Interface\\WorldMap\\Skull_64Red"
local SYMBOL = { V = "Interface\\Minimap\\Tracking\\Auctioneer", T = "Interface\\Minimap\\Tracking\\Profession", Q = "Interface\\GossipFrame\\AvailableQuestIcon",
    D = SKULL, P = SKULL, S = SKULL, O = "Interface\\WorldMap\\TreasureChest_64" }
local function Symbol(kind, e) return kind == "V" and cfg.Seller and cfg.Seller(e) or SYMBOL[kind] end

local function GetPin(n)
    if pins[n] then return pins[n] end
    local p = CreateFrame("Frame", nil, WorldMapButton)
    p:SetFrameLevel(WorldMapButton:GetFrameLevel() + 18); p:EnableMouse(true)
    p.tex = p:CreateTexture(nil, "OVERLAY"); p.tex:SetAllPoints()
    p:SetScript("OnEnter", function(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:AddLine(ns.Npcs[self.npc][1])
        for i, line in ipairs(self.list) do
            if i > 12 then GameTooltip:AddLine("and " .. #self.list - 12 .. " more", 0.7, 0.7, 0.7) break end
            GameTooltip:AddDoubleLine(line[1].n .. (cfg.PinNote and cfg.PinNote(line[1]) or ""), line[2] or "", 1, 1, 1, 0.9, 0.9, 0.6)
        end
        if self.marked then GameTooltip:AddLine("Right-click to remove the marks", 0.7, 0.7, 0.7) end
        GameTooltip:Show()
    end)
    p:SetScript("OnLeave", function() GameTooltip:Hide() end)
    p:SetScript("OnMouseUp", function(self, button) if button == "RightButton" and self.marked then GameTooltip:Hide(); ClearTarget() end end)
    pins[n] = p
    return p
end

-- the holidays of today, from the game's own calendar (the server sends it after OpenCalendar). Kept as they were while the player has the calendar on another month
local running = {}
local function ReadCalendar()
    local _, month, day, year = CalendarGetDate()
    local shown, shownYear = CalendarGetMonth()
    if shown ~= month or shownYear ~= year then return end
    wipe(running)
    for i = 1, CalendarGetNumDayEvents(0, day) do
        local title = CalendarGetDayEvent(0, day, i)
        for _, season in ipairs(SEASONS) do if title and title:find(season, 1, true) then running[season] = true end end      -- "Feast of Winter Veil"
    end
end

-- the marked source: large, every place; vendors that sell something you miss (when switched on): smaller
function UpdatePins()
    for _, p in ipairs(pins) do p:Hide() end
    if not WorldMapFrame:IsShown() then return end
    local zone = ViewedZone()
    if not zone then return end
    local w, h, n = WorldMapDetailFrame:GetWidth(), WorldMapDetailFrame:GetHeight(), 0
    local function Add(npc, list, marked, kind)
        for _, at in ipairs(Places(ns.Npcs[npc], zone)) do
            n = n + 1
            local p = GetPin(n)
            p.npc, p.list, p.marked = npc, list, marked
            Size(p, marked and 28 or 18, marked and 28 or 18)
            p:SetFrameLevel(WorldMapButton:GetFrameLevel() + (marked and 20 or 18))
            p.tex:SetTexture(cfg.pin or Symbol(kind, list[1][1]))
            p:ClearAllPoints(); p:SetPoint("CENTER", WorldMapDetailFrame, "TOPLEFT", at[1] / 100 * w, -at[2] / 100 * h)
            p:Show()
        end
    end
    local markedHere = target and target.zone == zone and target.npc
    if cfg.mapText and db.mapVendors then      -- an addon without mapText only has the marks set by hand
        ReadCalendar()
        for npc, sells in pairs(vendors[zone] or {}) do
            local side, list = ns.Npcs[npc][2], {}
            if npc ~= markedHere and (side == 0 or side == MySide()) then
                for _, x in ipairs(sells) do
                    local season = HolidayOf(x[2])       -- not there outside its holiday
                    if (not season or running[season]) and not ns.Known(x[1]) and Shown(x[1], true) and cfg.Wanted(x[1], db) then list[#list + 1] = { x[1], x[2][4] } end
                end
            end
            if #list > 0 then Add(npc, list, false, "V") end
        end
    end
    if markedHere then Add(markedHere, { { target.entry } }, true, target.kind) end
end

-- the button on the world map that shows and hides the icons: the same switch as in the cog menu. The Master and Collector addons share one row
local function MakeMapButton()
    WillScarletMapButtons = WillScarletMapButtons or {}
    local btn = CreateFrame("Button", cfg.prefix .. "MapButton", WorldMapButton)
    Size(btn, 24, 24); btn:SetFrameLevel(WorldMapButton:GetFrameLevel() + 25)
    btn:SetPoint("TOPLEFT", WorldMapDetailFrame, "TOPLEFT", 10 + #WillScarletMapButtons * 30, -10)
    table.insert(WillScarletMapButtons, btn)
    btn.back = btn:CreateTexture(nil, "BACKGROUND"); btn.back:SetPoint("TOPLEFT", -2, 2); btn.back:SetPoint("BOTTOMRIGHT", 2, -2); btn.back:SetTexture("Interface\\Buttons\\WHITE8X8")
    btn.tex = btn:CreateTexture(nil, "ARTWORK"); btn.tex:SetAllPoints(); btn.tex:SetTexture(cfg.icon); btn.tex:SetTexCoord(0.07, 0.93, 0.07, 0.93)
    btn:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square")
    local function Look(self)       -- on: gold frame; off: gray and dim
        local on = db.mapVendors
        self.tex:SetDesaturated(not on); self.tex:SetAlpha(on and 1 or 0.6)
        if on then self.back:SetVertexColor(1, 0.82, 0) else self.back:SetVertexColor(0.25, 0.25, 0.25) end
    end
    local function Tip(self)
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:AddLine(cfg.title)
        GameTooltip:AddLine(cfg.mapText .. (db.mapVendors and ": shown. Click to hide." or ": hidden. Click to show."), 1, 1, 1)
        GameTooltip:Show()
    end
    btn:SetScript("OnClick", function(self)
        db.mapVendors = not db.mapVendors
        PlaySound("igMainMenuOptionCheckBoxOn")
        if db.mapVendors then UpdatePins() else ClearTarget() end      -- hidden: the marks set by hand go too
        Look(self); Tip(self)
    end)
    btn:SetScript("OnEnter", Tip)
    btn:SetScript("OnLeave", function() GameTooltip:Hide() end)
    btn:SetScript("OnShow", Look)
    Look(btn)
end

local function ShowOnMap(zone, npc, entry, kind)
    local name = ns.Zones[zone][1]
    for c = 1, 4 do
        for i, z in ipairs({ GetMapZones(c) }) do
            if z == name then
                target = { zone = zone, npc = npc, entry = entry, kind = kind }
                f:Hide()
                ShowUIPanel(WorldMapFrame)
                SetMapZoom(c, i)
                UpdatePins()
                return
            end
        end
    end
    Print("no map found for " .. name)
end

-- ------------------------------------------------------------------------------------------------ lists
local function BuildLeft()
    wipe(leftList)
    if sel.mode == "zones" then
        local any, order, seasons = {}, {}, {}
        for _, e in ipairs(all) do
            if (next(e.zones) or next(e.seasons)) and cfg.InZones(e, db) and Shown(e) then
                for z in pairs(e.zones) do any[z] = true end
                for s in pairs(e.seasons) do seasons[s] = true end
            end
        end
        for z in pairs(any) do order[#order + 1] = z end
        table.sort(order, function(a, b)
            local x, y = ns.Zones[a], ns.Zones[b]
            if x[2] ~= y[2] then return x[2] < y[2] end
            if x[3] ~= y[3] then return x[3] < y[3] end      -- by level
            return x[1] < y[1]
        end)
        local group
        for _, z in ipairs(order) do
            if ns.Zones[z][2] ~= group then group = ns.Zones[z][2]; leftList[#leftList + 1] = { header = GROUPS[group] } end
            leftList[#leftList + 1] = { idx = z, name = ns.Zones[z][1], lvl = ns.Zones[z][3] }
        end
        if next(seasons) then leftList[#leftList + 1] = { header = "Seasons" } end
        for _, s in ipairs(SEASONS) do if seasons[s] then leftList[#leftList + 1] = { idx = s, name = s, lvl = 0 } end end
    else
        local any = {}
        for _, e in ipairs(all) do if Shown(e) then cfg.Mark(e, any) end end
        local header
        for _, c in ipairs(cfg.Choices()) do
            if any[c.idx] then
                if c.group and c.group ~= header then header = c.group; leftList[#leftList + 1] = { header = header } end
                leftList[#leftList + 1] = c
            end
        end
    end
end

-- keep the choice when the options still show it, else the first entry
local function FixChoice()
    local first
    for _, d in ipairs(leftList) do
        if d.idx then
            first = first or d.idx
            if d.idx == sel.choice[sel.mode] then return d end
        end
    end
    sel.choice[sel.mode] = first
    for _, d in ipairs(leftList) do if d.idx and d.idx == first then return d end end
end

local function CountOf(mode, choice)
    local have, total = 0, 0
    for _, e in ipairs(all) do
        if InChoice(e, mode, choice) and Shown(e, true) then total = total + 1; if ns.Known(e) then have = have + 1 end end
    end
    return have, total
end

local function BuildEntries()
    wipe(entryList)
    local have, total, choice = 0, 0, sel.choice[sel.mode]
    if choice then
        for _, e in ipairs(all) do
            if InChoice(e, sel.mode, choice) then
                if Shown(e, true) then total = total + 1; if ns.Known(e) then have = have + 1 end end
                if Shown(e) then entryList[#entryList + 1] = e end
            end
        end
    end
    local found
    for _, e in ipairs(entryList) do if e == sel.entry then found = true end end
    if not found then sel.entry = entryList[1] end
    return have, total
end

local function RefreshLeft()
    local off = FauxScrollFrame_GetOffset(f.leftScroll)
    for i = 1, LEFT_ROWS do
        local row, d = f.leftRows[i], leftList[i + off]
        if not d then
            row:Hide()
        else
            row:Show()
            row.idx = d.idx
            ShowIf(row.line, d.header)
            ShowIf(row.icon, d.icon)
            if d.icon then row.icon:SetTexture(d.icon) end
            row.text:ClearAllPoints(); row.text:SetPoint("LEFT", (d.icon or d.lvl) and 30 or 8, 0)
            row.lvl:SetText(d.lvl and d.lvl > 0 and d.lvl or "")
            row.text:SetText(d.header or d.name)
            local on = d.idx and d.idx == sel.choice[sel.mode]
            if d.header then row.text:SetTextColor(GOLD[1], GOLD[2], GOLD[3]) else row.text:SetTextColor(on and 1 or 0.85, on and 1 or 0.85, on and 1 or 0.85) end
            row.hl:SetAlpha(on and 0.4 or 0)
            local percent = cfg.zonePercent and sel.mode == "zones" and d.idx
            row.prog:SetText("")
            if percent then           -- as in Loremaster: red at 0, yellow around half, green at 100
                local have, total = CountOf("zones", d.idx)
                local p = total > 0 and have / total or 0
                row.prog:SetText(math.floor(p * 100) .. "%")
                if p < 0.5 then row.prog:SetTextColor(1, 0.25 + 1.14 * p, 0.25 - 0.5 * p) else row.prog:SetTextColor(1.75 - 1.5 * p, 0.64 + 0.36 * p, 0.5 * p - 0.25) end
            end
            row.text:SetWidth(percent and 120 or 150)
        end
    end
    FauxScrollFrame_Update(f.leftScroll, #leftList, LEFT_ROWS, ROWH)
end

local function RefreshEntries()
    local off = FauxScrollFrame_GetOffset(f.entryScroll)
    for i = 1, ENTRY_ROWS do
        local row, e = f.entryRows[i], entryList[i + off]
        row.e = e
        if not e then
            row:Hide()
        else
            local known = ns.Known(e)
            row:Show()
            row.icon:SetTexture(Icon(e))
            row.text:SetText(e.n)
            if known and cfg.knownGreen then row.text:SetTextColor(0.45, 0.8, 0.45) else row.text:SetTextColor(Color(e)) end      -- the green of Loremaster's finished quests
            row.sub:SetText(cfg.Sub(e, sel.mode))
            ShowIf(row.check, known)
            row.right:SetText(cfg.Right and cfg.Right(e) or "")
            row.hl:SetAlpha(sel.entry == e and 0.4 or 0)
        end
    end
    FauxScrollFrame_Update(f.entryScroll, #entryList, ENTRY_ROWS, EROWH)
    ShowIf(f.none, #entryList == 0)
end

-- The details are ONE scrolling column, as in Loremaster: every part hangs on the bottom of the part above it, so the client does the layout and nothing can overlap,
-- whatever the font and however the lines wrap. No heights are calculated here.
local COLUMN, INDENT = 208, 12
local function SourceRow(i)
    local row = f.sourceRows[i]
    if row then return row end
    row = CreateFrame("Button", nil, f.column)          -- lies over its two texts, to be clicked
    row:SetWidth(COLUMN)
    row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    row.text = f.column:CreateFontString(nil, "OVERLAY", "GameFontHighlightSmall"); row.text:SetJustifyH("LEFT")
    row.sub = f.column:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall"); row.sub:SetJustifyH("LEFT")
    row.pin = row:CreateTexture(nil, "ARTWORK"); Size(row.pin, 18, 18); row.pin:SetPoint("RIGHT", -2, 0)
    row:SetScript("OnClick", function(self) if self.s and self.s.npc then ShowOnMap(self.s.zone, self.s.npc, sel.entry, self.s.kind) end end)
    row:SetScript("OnEnter", function(self)
        if not self.s or not self.s.npc then return end
        GameTooltip:SetOwner(self, "ANCHOR_RIGHT")
        GameTooltip:AddLine("Click to show on the map")
        GameTooltip:Show()
    end)
    row:SetScript("OnLeave", function() GameTooltip:Hide() end)
    f.sourceRows[i] = row
    return row
end

-- the same kind of source in many places (chests, candy buckets): the first few, then how many more
local SAME = 4
local function Shorten()
    local count, more, kept = {}, {}, {}
    for _, s in ipairs(sourceList) do
        count[s.title] = (count[s.title] or 0) + 1
        if count[s.title] <= SAME then
            kept[#kept + 1] = s
        elseif not more[s.title] then
            more[s.title] = { title = "", info = "", box = s.box, of = s.title }
            kept[#kept + 1] = more[s.title]
        end
    end
    wipe(sourceList)
    for i, s in ipairs(kept) do
        if s.of then s.title = "|cff999999... and " .. count[s.of] - SAME .. " more: " .. s.of .. "|r" end
        sourceList[i] = s
    end
end

local function Layout(e, text)
    f.sourceScroll:SetHeight(DETAILH - cfg.textTop - 8 - (cfg.Bottom and cfg.Bottom(e) or 0))
    f.dText:SetText(text)
    ShowIf(f.dText, text ~= "")
    f.sourceHead:ClearAllPoints()
    if text ~= "" then f.sourceHead:SetPoint("TOPLEFT", f.dText, "BOTTOMLEFT", 0, -14) else f.sourceHead:SetPoint("TOPLEFT", 2, -2) end
    local last, x = f.sourceHead, 0
    for i, s in ipairs(sourceList) do
        local row, indent = SourceRow(i), s.box and INDENT or 0
        row.s = s
        row.text:SetWidth(COLUMN - 24 - indent); row.text:SetText(s.title)
        row.text:ClearAllPoints(); row.text:SetPoint("TOPLEFT", last, "BOTTOMLEFT", indent - x, i == 1 and -6 or -10)
        last, x = row.text, indent
        if s.info ~= "" then
            row.sub:SetWidth(COLUMN - 24 - indent); row.sub:SetText(s.info)
            row.sub:ClearAllPoints(); row.sub:SetPoint("TOPLEFT", last, "BOTTOMLEFT", 0, -2)
            last = row.sub
        else
            row.sub:SetText("")
        end
        ShowIf(row.sub, s.info ~= "")
        row:ClearAllPoints()
        row:SetPoint("TOPLEFT", row.text, "TOPLEFT", -2 - indent, 4)
        row:SetPoint("BOTTOMLEFT", last, "BOTTOMLEFT", -2 - indent, -4)
        row:Show(); row.text:Show()
        ShowIf(row.pin, s.npc)
        if s.npc then row.pin:SetTexture(Symbol(s.kind, sel.entry)) end
    end
    for i = #sourceList + 1, #f.sourceRows do
        local row = f.sourceRows[i]
        row.s = nil
        row:Hide(); row.text:Hide(); row.sub:Hide()
    end
    f.lastPart, f.fit = last, 2         -- how far it can scroll is known when the client has drawn it, see FitColumn
end

local function FitColumn()
    if not f.fit then return end
    local top, bottom = f.column:GetTop(), f.lastPart:GetBottom()
    if not top or not bottom then return end
    f.column:SetHeight(math.max(1, top - bottom + 8))
    f.sourceScroll:UpdateScrollChildRect()
    f.fit = f.fit > 1 and f.fit - 1 or nil
end

local function RefreshDetail()
    local e = sel.entry
    ShowIf(f.detail, e)
    if not e then return end
    f.dName:SetText(e.n)
    f.dName:SetTextColor(Color(e))
    f.dIcon.tex:SetTexture(Icon(e))
    local lines = {}
    f.dState:SetText(ns.Known(e) and "|cff55ff55" .. cfg.knownText .. "|r" or cfg.Why(e) and "|cffff5555" .. cfg.Why(e) .. "|r" or cfg.missingText or cfg.Sub(e))
    if e.foreign then lines[#lines + 1] = "|cffffd100Faction|r\n|cffff5555" .. SIDES[3 - MySide()] .. (e.bop and " only|r" or e.i and " only, but it can be traded|r" or " only|r") end
    if e.rep then lines[#lines + 1] = "|cffffd100Reputation|r\n" .. e.rep end
    cfg.Detail(e, lines)
    wipe(sourceList)
    EachSource(e, function(s, box)
        local side = SideOf(s)
        if not cfg.ownSide or e.foreign or side == 0 or side == MySide() then AddSource(e, s, box) end      -- ownSide: leave out the other faction's way to it
    end)
    if #sourceList == 0 then sourceList[1] = { title = "No known source: a promotion, or no longer in the game", info = "" } end
    Shorten()
    Layout(e, table.concat(lines, "\n\n"))
    if cfg.OnDetail then cfg.OnDetail(f, e) end
end

function Refresh()
    if not f then return end
    BuildLeft()
    local choice = FixChoice()
    local have, total = BuildEntries()
    f.title:SetText(choice and choice.name or "Nothing found")
    f.sub:SetText(choice and have .. " of " .. total .. " " .. cfg.knownText:lower() .. (cfg.Progress and cfg.Progress(sel.mode, sel.choice[sel.mode]) or "") or "")
    db.lastMode = sel.mode
    db.lastChoice = sel.choice[OWN] or db.lastChoice
    if sel.choice.zones then db.lastZone = ns.Zones[sel.choice.zones] and ns.Zones[sel.choice.zones][1] or sel.choice.zones end
    for i, m in ipairs(cfg.modes) do if m[1] == sel.mode then f.modes[i]:LockHighlight() else f.modes[i]:UnlockHighlight() end end
    RefreshLeft(); RefreshEntries(); RefreshDetail()
end
-- something was learned
function ns.Changed()
    if not ns.ready then return end
    if f and f:IsShown() then Refresh() end
    UpdatePins()
end

local function ScrollToSel()
    for r, d in ipairs(leftList) do
        if d.idx and d.idx == sel.choice[sel.mode] then _G[cfg.prefix .. "LeftScrollScrollBar"]:SetValue(math.max(0, r - 6) * ROWH); return end
    end
end

-- ------------------------------------------------------------------------------------------------ window
local function MakePanel(parent, x, y, w, h)
    local p = CreateFrame("Frame", nil, parent)
    Size(p, w, h); p:SetPoint("TOPLEFT", x, y)
    p:SetBackdrop({ bgFile = "Interface\\Tooltips\\UI-Tooltip-Background", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", tile = true, tileSize = 16, edgeSize = 14,
        insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    p:SetBackdropColor(0, 0, 0, 0.6); p:SetBackdropBorderColor(BORDER[1], BORDER[2], BORDER[3], 1)
    return p
end

local function MakeLine(parent, x, y, w)
    local t = parent:CreateTexture(nil, "ARTWORK")
    t:SetTexture("Interface\\Buttons\\WHITE8X8"); t:SetVertexColor(GOLD[1], GOLD[2], GOLD[3], 0.55)
    Size(t, w, 1); t:SetPoint("TOPLEFT", x, y)
    return t
end

local function MakeRow(parent, w, h, idx)
    local row = CreateFrame("Button", nil, parent)
    Size(row, w, h)
    row.stripe = row:CreateTexture(nil, "BACKGROUND"); row.stripe:SetAllPoints(); row.stripe:SetTexture("Interface\\Buttons\\WHITE8X8")
    row.stripe:SetVertexColor(1, 1, 1, idx % 2 == 0 and 0.05 or 0)
    row.hl = row:CreateTexture(nil, "BORDER"); row.hl:SetAllPoints(); row.hl:SetTexture("Interface\\Buttons\\WHITE8X8"); row.hl:SetVertexColor(0.9, 0.7, 0.2, 1); row.hl:SetAlpha(0)
    row:SetHighlightTexture("Interface\\QuestFrame\\UI-QuestTitleHighlight", "ADD")
    return row
end

local function MakeText(parent, font, x, y, w, justify)
    local t = parent:CreateFontString(nil, "OVERLAY", font)
    t:SetPoint("TOPLEFT", x, y); t:SetWidth(w); t:SetJustifyH(justify or "LEFT")
    return t
end

local function MakeButton(parent, text, w, h, point, x, y)
    local b = CreateFrame("Button", nil, parent, "UIPanelButtonTemplate")
    Size(b, w, h); b:SetPoint(point, x, y); b:SetText(text)
    return b
end

local function Refilter()
    ResetScroll(f.leftScroll); ResetScroll(f.entryScroll); ResetScroll(f.sourceScroll)
    Refresh(); ScrollToSel(); UpdatePins()
end

local function SetMode(mode) sel.mode = mode; sel.entry = nil; Refilter() end

-- the recipe / pet itself on hover; shift-click puts the item in the chat line
local function LinkTooltip(owner, e)
    GameTooltip:SetOwner(owner, "ANCHOR_RIGHT")
    if cfg.Tooltip then cfg.Tooltip(e) return end
    GameTooltip:SetHyperlink(e.k and "enchant:" .. e.id or e.i and "item:" .. e.i or "spell:" .. e.id)
    GameTooltip:Show()
end

local function LinkClick(e)
    if not IsModifiedClick("CHATLINK") then return end
    if cfg.ChatLink then
        local own = cfg.ChatLink(e)
        if own then ChatEdit_InsertLink(own) end
        return true
    end
    local link = e.i and select(2, GetItemInfo(e.i))
    if not link then link = GetSpellLink(e.id) end
    if link then ChatEdit_InsertLink(link) end
    return true
end

local function Build()
    f = CreateFrame("Frame", cfg.prefix .. "Frame", UIParent)
    Size(f, 830, 560); f:SetPoint("CENTER", UIParent, "CENTER", 0, 0); f:SetFrameStrata("HIGH")
    f:SetBackdrop({ bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background", edgeFile = "Interface\\DialogFrame\\UI-DialogBox-Border", tile = true, tileSize = 32, edgeSize = 32,
        insets = { left = 11, right = 12, top = 12, bottom = 11 } })
    f:EnableMouse(true)
    f:Hide()
    tinsert(UISpecialFrames, cfg.prefix .. "Frame")
    local close = CreateFrame("Button", nil, f, "UIPanelCloseButton"); close:SetPoint("TOPRIGHT", -4, -4)
    -- the cog left of the X: the options, in a small menu that closes on any click outside it, on Esc (with the window) or when the window closes
    local cog = CreateFrame("Button", nil, f)
    Size(cog, 20, 20); cog:SetPoint("RIGHT", close, "LEFT", 4, 0)
    cog:SetNormalTexture("Interface\\Buttons\\UI-OptionsButton"); cog:SetPushedTexture("Interface\\Buttons\\UI-OptionsButton"); cog:SetHighlightTexture("Interface\\Buttons\\ButtonHilight-Square", "ADD")
    cog:GetPushedTexture():SetVertexColor(0.7, 0.7, 0.7)
    local menu = CreateFrame("Frame", nil, UIParent)
    menu:SetFrameStrata("FULLSCREEN_DIALOG"); menu:SetFrameLevel(20); menu:Hide()
    menu:SetBackdrop({ bgFile = "Interface\\DialogFrame\\UI-DialogBox-Background", edgeFile = "Interface\\Tooltips\\UI-Tooltip-Border", tile = true, tileSize = 16, edgeSize = 14,
        insets = { left = 3, right = 3, top = 3, bottom = 3 } })
    menu:EnableMouse(true)
    local catcher = CreateFrame("Button", nil, UIParent)   -- invisible, covers the screen behind the menu
    catcher:SetAllPoints(UIParent); catcher:SetFrameStrata("FULLSCREEN_DIALOG"); catcher:SetFrameLevel(10); catcher:Hide()
    catcher:RegisterForClicks("AnyUp")
    catcher:SetScript("OnClick", function() menu:Hide() end)
    menu:SetScript("OnShow", function() catcher:Show() end)
    menu:SetScript("OnHide", function() catcher:Hide() end)
    f:SetScript("OnHide", function() menu:Hide() end)
    local checks = {}
    for n, o in ipairs(cfg.options) do
        local name = cfg.prefix .. "CogCB" .. n
        local cb = CreateFrame("CheckButton", name, menu, "UICheckButtonTemplate")
        Size(cb, 22, 22); cb:SetPoint("TOPLEFT", 8, -6 - (n - 1) * 22)
        _G[name .. "Text"]:SetText(o[1]); _G[name .. "Text"]:SetFontObject(GameFontNormalSmall)
        cb:SetScript("OnClick", function(self) db[o[2]] = self:GetChecked() and true or false; Refilter() end)
        checks[n] = cb
    end
    Size(menu, 260, 18 + #cfg.options * 22)
    cog:SetScript("OnClick", function(self)
        if menu:IsShown() then menu:Hide() return end
        for n, o in ipairs(cfg.options) do checks[n]:SetChecked(db[o[2]]) end
        menu:ClearAllPoints(); menu:SetPoint("TOPRIGHT", self, "BOTTOMRIGHT", 6, -2)
        menu:Show()
    end)
    cog:SetScript("OnEnter", function(self) GameTooltip:SetOwner(self, "ANCHOR_BOTTOM"); GameTooltip:SetText("Options"); GameTooltip:Show() end)
    cog:SetScript("OnLeave", function() GameTooltip:Hide() end)
    local banner = f:CreateTexture(nil, "ARTWORK"); banner:SetTexture("Interface\\DialogFrame\\UI-DialogBox-Header"); Size(banner, 300, 64); banner:SetPoint("TOP", f, "TOP", 0, 12)
    local head = f:CreateFontString(nil, "OVERLAY", "GameFontNormal"); head:SetPoint("TOP", banner, "TOP", 0, -14); head:SetText(cfg.title)

    -- left: sources / professions, or zones
    local lp = MakePanel(f, 18, -34, 214, 506)
    f.modes = {}
    for i, m in ipairs(cfg.modes) do
        f.modes[i] = MakeButton(lp, m[2], 98, 24, "TOPLEFT", 6 + (i - 1) * 102, -6)
        f.modes[i]:SetScript("OnClick", function() SetMode(m[1]) end)
    end
    MakeLine(lp, 6, -34, 196)
    f.leftScroll = CreateFrame("ScrollFrame", cfg.prefix .. "LeftScroll", lp, "FauxScrollFrameTemplate")
    f.leftScroll:SetPoint("TOPLEFT", 6, -38); Size(f.leftScroll, 184, LEFT_ROWS * ROWH)
    f.leftScroll:SetScript("OnVerticalScroll", function(self, offset) FauxScrollFrame_OnVerticalScroll(self, offset, ROWH, RefreshLeft) end)
    f.leftRows = {}
    for i = 1, LEFT_ROWS do
        local row = MakeRow(lp, 184, ROWH, i)
        row:SetPoint("TOPLEFT", 6, -38 - (i - 1) * ROWH)
        row.icon = row:CreateTexture(nil, "ARTWORK"); Size(row.icon, 16, 16); row.icon:SetPoint("LEFT", 8, 0)
        row.lvl = row:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall"); row.lvl:SetPoint("LEFT", 4, 0); row.lvl:SetWidth(22); row.lvl:SetJustifyH("RIGHT")
        row.text = row:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); row.text:SetPoint("LEFT", 8, 0); Size(row.text, 150, 12); row.text:SetJustifyH("LEFT")
        row.prog = row:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall"); row.prog:SetPoint("RIGHT", -4, 0)
        row.line = row:CreateTexture(nil, "ARTWORK"); row.line:SetTexture("Interface\\Buttons\\WHITE8X8"); row.line:SetVertexColor(GOLD[1], GOLD[2], GOLD[3], 0.5)
        Size(row.line, 176, 1); row.line:SetPoint("BOTTOM", 0, 1)
        row:SetScript("OnClick", function(self)
            if not self.idx then return end
            sel.choice[sel.mode] = self.idx
            sel.entry = nil
            ResetScroll(f.entryScroll); ResetScroll(f.sourceScroll); Refresh()
        end)
        f.leftRows[i] = row
    end

    -- main panel: title, progress, search
    local mp = MakePanel(f, 240, -34, 572, 506)
    f.title = MakeText(mp, "GameFontHighlightLarge", 14, -10, 290)
    f.sub = MakeText(mp, "GameFontNormalSmall", 14, -32, 540)
    f.search = CreateFrame("EditBox", cfg.prefix .. "SearchBox", mp, "InputBoxTemplate")
    Size(f.search, DETAILW - 5, 22); f.search:SetPoint("TOPRIGHT", -8, -8)       -- as wide as the details below; its frame sticks out 5 on the left; f.search:SetTextInsets(0, 22, 0, 0)
    f.search:SetAutoFocus(false); f.search:SetMaxLetters(40)
    local hint = f.search:CreateFontString(nil, "OVERLAY", "GameFontDisableSmall"); hint:SetPoint("LEFT", 2, 0); hint:SetText(cfg.searchHint)
    local clear = CreateFrame("Button", nil, mp, "UIPanelCloseButton"); Size(clear, 22, 22); clear:SetPoint("RIGHT", f.search, "RIGHT", 2, 0); clear:SetFrameLevel(f.search:GetFrameLevel() + 2); clear:Hide()
    f.search:SetScript("OnEditFocusGained", function() hint:Hide() end)
    f.search:SetScript("OnEditFocusLost", function(self) ShowIf(hint, self:GetText() == "") end)
    f.search:SetScript("OnEscapePressed", function(self) self:ClearFocus() end)
    f.search:SetScript("OnEnterPressed", function(self) self:ClearFocus() end)
    f.search:SetScript("OnTextChanged", function(self)
        local text = self:GetText():lower():gsub("^%s+", ""):gsub("%s+$", "")
        ShowIf(clear, self:GetText() ~= "")
        if text ~= search then search = text; Refilter() end
    end)
    clear:SetScript("OnClick", function() f.search:SetText(""); f.search:ClearFocus(); hint:Show() end)
    MakeLine(mp, 8, -50, 556)

    -- entries
    f.entryScroll = CreateFrame("ScrollFrame", cfg.prefix .. "EntryScroll", mp, "FauxScrollFrameTemplate")
    f.entryScroll:SetPoint("TOPLEFT", 6, -54); Size(f.entryScroll, 276, ENTRY_ROWS * EROWH)
    f.entryScroll:SetScript("OnVerticalScroll", function(self, offset) FauxScrollFrame_OnVerticalScroll(self, offset, EROWH, RefreshEntries) end)
    f.entryRows = {}
    for i = 1, ENTRY_ROWS do
        local row = MakeRow(mp, 276, EROWH, i)
        row:SetPoint("TOPLEFT", 6, -54 - (i - 1) * EROWH)
        row.icon = row:CreateTexture(nil, "ARTWORK"); Size(row.icon, 22, 22); row.icon:SetPoint("LEFT", 6, 0)
        row.text = MakeText(row, "GameFontNormalSmall", 36, -3, 180); row.text:SetHeight(12)
        row.sub = MakeText(row, "GameFontDisableSmall", 36, -15, 180); row.sub:SetHeight(11)
        row.right = row:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); row.right:SetPoint("RIGHT", -24, 0)
        row.check = row:CreateTexture(nil, "ARTWORK"); Size(row.check, 14, 14); row.check:SetPoint("RIGHT", -6, 0); row.check:SetTexture(CHECK)
        row:SetScript("OnClick", function(self)
            if not self.e or LinkClick(self.e) then return end
            sel.entry = self.e; ResetScroll(f.sourceScroll); RefreshEntries(); RefreshDetail()
        end)
        f.entryRows[i] = row
    end
    f.none = MakeText(mp, "GameFontDisable", 14, -66, 270); f.none:SetText("Nothing left with these options.")

    -- details
    f.detail = MakePanel(mp, 314, -56, DETAILW, DETAILH)
    f.dIcon = CreateFrame("Button", nil, f.detail)
    Size(f.dIcon, 26, 26); f.dIcon:SetPoint("TOPLEFT", 8, -8)
    f.dIcon.tex = f.dIcon:CreateTexture(nil, "ARTWORK"); f.dIcon.tex:SetAllPoints()
    f.dIcon:SetScript("OnEnter", function(self) if sel.entry then LinkTooltip(self, sel.entry) end end)
    f.dIcon:SetScript("OnLeave", function() GameTooltip:Hide() end)
    f.dIcon:SetScript("OnClick", function() if sel.entry then LinkClick(sel.entry) end end)
    f.dName = MakeText(f.detail, "GameFontNormal", 40, -8, 202); f.dName:SetHeight(14)
    f.dState = MakeText(f.detail, "GameFontDisableSmall", 40, -23, 202); f.dState:SetHeight(12)
    MakeLine(f.detail, 8, -41, 234)
    f.sourceScroll = CreateFrame("ScrollFrame", cfg.prefix .. "SourceScroll", f.detail, "UIPanelScrollFrameTemplate")
    f.sourceScroll:SetPoint("TOPLEFT", 9, -cfg.textTop); Size(f.sourceScroll, COLUMN + 4, 100)
    f.column = CreateFrame("Frame", nil, f.sourceScroll); Size(f.column, COLUMN + 4, 10)
    f.sourceScroll:SetScrollChild(f.column)
    f.dText = MakeText(f.column, "GameFontHighlightSmall", 2, -2, COLUMN - 4); f.dText:SetJustifyV("TOP")
    f.sourceHead = f.column:CreateFontString(nil, "OVERLAY", "GameFontNormalSmall"); f.sourceHead:SetText(cfg.whereText or "Where to get it")
    f.sourceRows = {}
    f.detail:SetScript("OnUpdate", FitColumn)
    if cfg.OnBuild then cfg.OnBuild(f, MakeText, MakeButton, MakeLine) end

    f:SetScript("OnShow", function(self)
        for _, name in ipairs({ "LMFrame", "BMFrame", "PetCollectorFrame", "RecipeCollectorFrame", "BookwormFrame", "KeymasterFrame", "BassProFrame" }) do     -- only one of these windows at a time
            local other = _G[name]
            if other and other ~= self and other:IsShown() then other:Hide() end
        end
        Refresh()
    end)
end

function ns.Toggle()
    if not f then Build() end
    if f:IsShown() then f:Hide() return end
    if cfg.OnOpen then cfg.OnOpen() end
    sel.mode = db.lastMode == OWN and OWN or "zones"
    sel.choice[OWN] = sel.choice[OWN] or db.lastChoice
    sel.choice.zones = CurrentZone()
    if not sel.choice.zones then for i, z in ipairs(ns.Zones) do if z[1] == db.lastZone then sel.choice.zones = i end end end
    sel.choice.zones = sel.choice.zones or db.lastZone      -- a season
    sel.entry = nil
    ResetScroll(f.leftScroll); ResetScroll(f.entryScroll); ResetScroll(f.sourceScroll)
    f:Show()
    ScrollToSel()
end

-- ------------------------------------------------------------------------------------------------ minimap button
local function PlaceButton(btn)
    local pos = db.minimapPos or cfg.minimapPos
    local a = math.rad(pos)
    btn:ClearAllPoints()
    btn:SetPoint("CENTER", Minimap, "CENTER", math.cos(a) * 80, math.sin(a) * 80)
    -- a drawing level of its own for every place around the minimap: on one level the rings and icons of buttons that touch get mixed up.
    -- The Master and Collector addons all do this, so a row of them lies like a fan of cards
    btn:SetFrameLevel(10 + math.floor((pos % 360) / 4))
end

local minimapButton
local function MakeMinimapButton()
    local btn = CreateFrame("Button", cfg.prefix .. "MinimapButton", Minimap)
    minimapButton = btn
    Size(btn, 31, 31); btn:SetFrameStrata("MEDIUM"); btn:SetFrameLevel(8)
    local icon = btn:CreateTexture(nil, "BACKGROUND"); icon:SetTexture(cfg.icon); Size(icon, 20, 20); icon:SetPoint("CENTER", 0, 1)
    local border = btn:CreateTexture(nil, "OVERLAY"); border:SetTexture("Interface\\Minimap\\MiniMap-TrackingBorder"); Size(border, 54, 54); border:SetPoint("TOPLEFT")
    btn:SetHighlightTexture("Interface\\Minimap\\UI-Minimap-ZoomButton-Highlight")
    btn:RegisterForClicks("LeftButtonUp"); btn:RegisterForDrag("LeftButton")
    btn:SetScript("OnClick", function() ns.Toggle() end)
    btn:SetScript("OnDragStart", function(self) self:SetScript("OnUpdate", function(s)
        local mx, my = Minimap:GetCenter(); local px, py = GetCursorPosition(); local sc = Minimap:GetEffectiveScale()
        db.minimapPos = math.deg(math.atan2(py / sc - my, px / sc - mx)); PlaceButton(s) end) end)
    btn:SetScript("OnDragStop", function(self) self:SetScript("OnUpdate", nil) end)
    btn:SetScript("OnEnter", function(self) self:SetFrameLevel(110); GameTooltip:SetOwner(self, "ANCHOR_LEFT"); GameTooltip:AddLine(cfg.title); GameTooltip:AddLine("Click to open. Drag to move.", 1, 1, 1); GameTooltip:Show() end)
    btn:SetScript("OnLeave", function(self) GameTooltip:Hide(); PlaceButton(self) end)      -- pointed at: on top; then back in its place
    PlaceButton(btn)
    ShowIf(btn, db.minimap)
end

-- ------------------------------------------------------------------------------------------------ start
local ev = CreateFrame("Frame")
ev:RegisterEvent("PLAYER_LOGIN")
ev:RegisterEvent("WORLD_MAP_UPDATE")
for _, event in ipairs(cfg.events) do ev:RegisterEvent(event) end
ev:SetScript("OnEvent", function(self, event, ...)
    if event == "PLAYER_LOGIN" then
        _G[cfg.db] = _G[cfg.db] or {}
        db = _G[cfg.db]
        ns.db = db
        if db.minimap == nil then db.minimap = true end
        for _, o in ipairs(cfg.options) do if db[o[2]] == nil then db[o[2]] = o[3] end end
        Prepare()
        cfg.OnLogin()
        MakeMinimapButton()
        if cfg.mapText then MakeMapButton() end
        local _, month, _, year = CalendarGetDate()
        CalendarSetAbsMonth(month, year); OpenCalendar()        -- asks the server for the holidays
        ns.ready = true
    elseif ns.ready then
        if event == "WORLD_MAP_UPDATE" then UpdatePins() else cfg.OnEvent(event, ...) end
    end
end)

for i, s in ipairs(cfg.slash) do _G["SLASH_" .. cfg.prefix:upper() .. i] = s end
SlashCmdList[cfg.prefix:upper()] = function(msg)
    msg = (msg or ""):lower()
    if msg == "minimap" then
        db.minimap = not db.minimap
        ShowIf(minimapButton, db.minimap)
        Print("minimap button " .. (db.minimap and "shown" or "hidden"))
    elseif msg == "clear" then
        ClearTarget()
        Print("map marks cleared")
    else
        ns.Toggle()
    end
end
