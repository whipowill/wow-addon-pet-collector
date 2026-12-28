-- Will Scarlet's Pet Collector (WotLK 3.3.5a): every companion pet and mount, which ones you have, and where to get the rest. The window itself is Journal.lua.
-- /petcollector or /pets   open / close        /pets minimap   show / hide the minimap button        /pets clear   remove the marks from the map
local ADDON, ns = ...
local KINDS = { { "all", "All companions", "INV_Box_PetCarrier_01" }, { "V", "Vendors", "INV_Misc_Coin_02" }, { "D", "Drops", "INV_Misc_Bag_10" }, { "C", "Boxes and bags", "INV_Misc_Gift_01" },
    { "Q", "Quests", "INV_Misc_Note_01" }, { "E", "Holidays", "INV_Misc_Gift_05" }, { "A", "Achievements", "Achievement_General" }, { "K", "Professions", "Trade_Engineering" },
    { "F", "Fishing", "Trade_Fishing" }, { "O", "Nests and chests", "INV_Egg_03" }, { "X", "Special", "INV_Misc_Book_09" }, { "none", "No known source", "INV_Misc_QuestionMark" } }
local NAME = {}
for _, k in ipairs(KINDS) do NAME[k[1]] = k[2] end
local MOUNT_KINDS = { { "all", "All mounts", "Ability_Mount_RidingHorse" }, { "ground", "Ground mounts", "Ability_Mount_WhiteTiger" }, { "flying", "Flying mounts", "Ability_Mount_Drake_Bronze" },
    { "class", "Class mounts", "Spell_Nature_Swiftness" } }
for i = 2, #KINDS do MOUNT_KINDS[#MOUNT_KINDS + 1] = KINDS[i] end
local RIDES = { [0] = "Ground", "Flying", "Ground and flying", "Swimming" }
local MILESTONES = {      -- how many, achievement
    CRITTER = { { 1, 1017 }, { 15, 15 }, { 25, 1248 }, { 50, 1250 }, { 75, 2516 } },
    MOUNT = { { 10, 2141 }, { 25, 2142 }, { 50, 2143 }, { 100, 2536 } },
}
local owned = {}        -- spell -> its number in the companion or mount window
local function TypeOf(e) return e.mount and "MOUNT" or "CRITTER" end

local function Scan()
    wipe(owned)
    for _, kind in ipairs({ "CRITTER", "MOUNT" }) do
        for i = 1, GetNumCompanions(kind) do
            local _, _, spell = GetCompanionInfo(kind, i)
            if spell then owned[spell] = i end
        end
    end
end

function ns.Known(e) return owned[e.id] ~= nil end

-- "V": companions of vendors, "m:V": mounts of vendors
local function InKind(e, idx)
    local kind = idx:match("^m:(.+)")
    if (kind ~= nil) ~= (e.mount ~= nil) then return false end
    kind = kind or idx
    if kind == "all" then return true end
    if kind == "ground" then return e.mount == 0 or e.mount == 2 end
    if kind == "flying" then return e.mount == 1 or e.mount == 2 end
    if kind == "class" then return e.cls ~= nil end
    if kind == "none" then return #e.src == 0 end
    if kind == "D" then return e.kinds.D or e.kinds.W or e.kinds.P or e.kinds.S end
    return e.kinds[kind]
end

ns.cfg = {
    title = "Pet Collector", prefix = "PetCollector", db = "PETM_DB", icon = "Interface\\Icons\\INV_Box_PetCarrier_01", minimapPos = 238,
    Seller = function(e) return e.mount and "Interface\\Minimap\\Tracking\\StableMaster" or "Interface\\AddOns\\WillScarlet_PetCollector\\Carrier" end,      -- the symbol of a seller
    slash = { "/petcollector", "/pets" },
    modes = { { "zones", "Zones" }, { "kinds", "Sources" } },
    knownText = "Collected", searchHint = "Search pets, mounts, sellers...",
    textTop = 236,
    mapText = "Sellers of missing pets and mounts",       -- the button on the world map
    seasons = true,         -- a "Seasons" section under the zones
    events = { "COMPANION_LEARNED", "COMPANION_UPDATE" },
    options = {      -- text, saved as, default
        { "Show companions", "showPets", true },
        { "Show mounts", "showMounts", true },
        { "Hide what I have", "hideKnown", false },
        { "Hide what nobody can get", "hideUnknown", true },
        { "Hide what is for the other faction", "hideForeign", false },
        { "Hide items above my level", "hideHigh", false },
        { "Show sellers of what I miss on the map", "mapVendors", true },
    },
    Choices = function()
        local t = {}
        for _, k in ipairs(KINDS) do t[#t + 1] = { idx = k[1], name = k[2], icon = "Interface\\Icons\\" .. k[3], group = "Companions" } end
        for _, k in ipairs(MOUNT_KINDS) do t[#t + 1] = { idx = "m:" .. k[1], name = k[2], icon = "Interface\\Icons\\" .. k[3], group = "Mounts" } end
        return t
    end,
    Mark = function(e, any)
        for _, k in ipairs(e.mount and MOUNT_KINDS or KINDS) do
            local idx = (e.mount and "m:" or "") .. k[1]
            if InKind(e, idx) then any[idx] = true end
        end
    end,
    Hidden = function(e, db)
        if e.cls and e.cls ~= select(2, UnitClass("player")) then return true end
        if e.mount then return not db.showMounts end
        return not db.showPets
    end,
    Level = function(e) return e.lvl or 1 end,
    InChoice = InKind,
    InZones = function() return true end,
    Wanted = function() return true end,
    Why = function() end,
    Sub = function(e)
        local t = {}
        for _, k in ipairs(KINDS) do if k[1] ~= "all" and k[1] ~= "none" and InKind(e, (e.mount and "m:" or "") .. k[1]) then t[#t + 1] = k[2] end end
        return (e.mount and "Mount: " or "") .. (#t > 0 and table.concat(t, ", ") or NAME.none)
    end,
    Detail = function(e, lines)
        if e.mount then
            local needs = e.ride and "riding skill " .. e.ride or e.lvl and e.lvl > 1 and "level " .. e.lvl
            lines[#lines + 1] = "|cffffd100Mount|r\n" .. RIDES[e.mount] .. (needs and ", needs " .. needs or "")
        end
        if e.bop then lines[#lines + 1] = "|cffaaaaaaBinds when picked up|r" end
    end,
    Bottom = function(e) return owned[e.id] and 30 or 0 end,       -- the Summon button
    Progress = function(mode, choice)
        if mode == "zones" then return "" end      -- a zone holds both
        local kind = choice:find("^m:") and "MOUNT" or "CRITTER"
        local n = GetNumCompanions(kind)
        for _, m in ipairs(MILESTONES[kind]) do
            if n < m[1] then return ", " .. m[1] - n .. " more for " .. (select(2, GetAchievementInfo(m[2])) or "the next achievement") end
        end
        return ""
    end,
    OnLogin = Scan,
    OnOpen = Scan,
    OnEvent = function()
        local before = 0
        for _ in pairs(owned) do before = before + 1 end
        Scan()
        if GetNumCompanions("CRITTER") + GetNumCompanions("MOUNT") ~= before then ns.Changed() end      -- the event also comes for every pet somebody near you calls
    end,
    OnBuild = function(f, MakeText, MakeButton, MakeLine)
        f.noPicture = MakeText(f.detail, "GameFontDisableSmall", 25, -128, 200, "CENTER"); f.noPicture:SetText("No picture")
        f.picture = f.detail:CreateTexture(nil, "ARTWORK"); ns.Size(f.picture, 242, 182); f.picture:SetPoint("TOPLEFT", 4, -45)       -- the whole width, 4 : 3
        MakeLine(f.detail, 8, -230, 234)
        f.call = MakeButton(f.detail, "Summon", 110, 22, "BOTTOM", 0, 8)
        f.call:SetScript("OnClick", function() if f.callNumber then CallCompanion(f.callKind, f.callNumber) end end)
    end,
    OnDetail = function(f, e)
        local number = ns.Pictures[e.c]
        ns.ShowIf(f.picture, number); ns.ShowIf(f.noPicture, not number)
        if number then f.picture:SetTexture(string.format("Interface\\AddOns\\WillScarlet_PetCollector\\Pictures\\%03d", number)) end
        f.callNumber, f.callKind = owned[e.id], TypeOf(e)
        ns.ShowIf(f.call, f.callNumber)
    end,
}
