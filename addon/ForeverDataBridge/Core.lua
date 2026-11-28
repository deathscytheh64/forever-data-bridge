-- Forever 1.60.1 / interface 16001. Observational only; no protected actions.
local FDB = { version = '1.0.3' }
_G.ForeverDataBridge = FDB
local unpackValues = unpack or table.unpack
local bankOpen, professionOpen, queued = false, false, false
local dirty = {}
local bankEvents = {}
local function pack(...) return { n = select('#', ...), ... } end
local function readable(value)
    return not (type(issecretvalue) == 'function' and issecretvalue(value))
end
local function call(fn, ...)
    if type(fn) ~= 'function' then return nil end
    local result = pack(pcall(fn, ...))
    if not result[1] then return nil end
    for i = 2, result.n do if not readable(result[i]) then result[i] = nil end end
    return unpackValues(result, 2, result.n)
end
local function now() return call(time) end
local function itemID(link)
    return type(link) == 'string' and tonumber(link:match('item:(%d+)')) or nil
end
local function ensureDB()
    if type(ForeverDataBridgeDB) ~= 'table' then ForeverDataBridgeDB = {} end
    ForeverDataBridgeDB.schema_version = '1.0'
    ForeverDataBridgeDB.characters = ForeverDataBridgeDB.characters or {}
    return ForeverDataBridgeDB
end
local function status(c, key, state, reason)
    c.dataset_status = c.dataset_status or {}
    c.dataset_status[key] = { state = state, checked_at = now(), reason = reason }
end
local function character()
    local name, surname = call(UnitNameUnmodified or UnitName, 'player')
    if type(name) ~= 'string' or name == '' then return nil end
    -- Installed Forever addons confirm that the second return is a surname.
    surname = type(surname) == 'string' and surname ~= '' and surname or nil
    local full = name .. (surname and (' ' .. surname) or '')
    local realm = call(GetRealmName)
    if realm == '' then realm = nil end
    local db = ensureDB()
    local key = (realm or '') .. ':' .. full
    local c = db.characters[key] or { inventory = {}, professions = {} }
    db.characters[key] = c
    local _, class = call(UnitClass, 'player')
    local version, build, _, interface = call(GetBuildInfo)
    c.identity = {
        name = name, surname = surname, full_name = full, realm = realm,
        directory_name = name .. (surname and ('-' .. surname) or ''),
        region = call(GetCurrentRegion), faction = call(UnitFactionGroup, 'player'),
        race = call(UnitRace, 'player'), class = class, level = call(UnitLevel, 'player'),
        xp = call(UnitXP, 'player'), xp_max = call(UnitXPMax, 'player'),
        money_copper = call(GetMoney), zone = call(GetRealZoneText),
        subzone = call(GetSubZoneText), bind_location = call(GetBindLocation),
    }
    c.client = { version = version, build = build, interface = interface }
    c.addon_version = FDB.version
    c.market_key = Auctionator and Auctionator.State and Auctionator.State.CurrentRealm or nil
    c.observed_at, c.source, c.schema_version = now(), 'ForeverDataBridge', '1.0'
    c.completeness = 'partial'
    c.limitations = {
        'Disk data is only current through the last UI reload or normal logout.',
        'Profession recipes require the corresponding own profession window.',
        'Bank observations persist after closing the bank; inspect their own timestamp.',
        'Commerce orders and recipe unlock eligibility require reference data; quests are not classified as orders.',
        'Unavailable APIs and incomplete reads are recorded in dataset_status; previous observations are retained.',
    }
    return c
end
local function scanEquipment(c)
    if type(GetInventoryItemLink) ~= 'function' then error('equipment API unavailable') end
    local out = {}
    for slot = 1, 19 do
        local ok, link = pcall(GetInventoryItemLink, 'player', slot)
        if not ok or not readable(link) then error('equipment unavailable') end
        local row = { slot = slot, empty = link == nil }
        if link then
            row.item_link, row.item_id = link, itemID(link)
            local info = pack(call(C_Item and C_Item.GetItemInfo or GetItemInfo, link))
            row.name, row.quality, row.item_level = info[1], info[3], info[4]
            row.durability, row.max_durability = call(GetInventoryItemDurability, slot)
            row.enchantment_id = tonumber(link:match('item:%d+:(%d+)'))
            row.stats = call(C_Item and C_Item.GetItemStats or GetItemStats, link)
            if not row.name then row.item_info_pending = true end
        end
        out[#out + 1] = row
    end
    c.equipment, c.equipment_observed_at = out, now()
end
local function scanContainers(c, bank)
    if bank and not bankOpen then return end
    if bank then
        c.bank_diagnostics = c.bank_diagnostics or {}
        local diagnostic = c.bank_diagnostics
        diagnostic.attempted_at = now()
        diagnostic.num_bank_bag_slots = NUM_BANKBAGSLOTS or 'unavailable'
        diagnostic.equipped_bag_slots = NUM_TOTAL_EQUIPPED_BAG_SLOTS or NUM_BAG_SLOTS or 'unavailable'
        diagnostic.bank_container = BANK_CONTAINER or 'unavailable'
        diagnostic.has_bank_api = type(C_Bank) == 'table'
        diagnostic.bag_indices = {}
        for key, value in pairs(Enum and Enum.BagIndex or {}) do
            if type(key) == 'string' and readable(value) and type(value) == 'number' then
                diagnostic.bag_indices[key] = value
            end
        end
        diagnostic.capacities = {}
    end
    local api = C_Container
    if not api or type(api.GetContainerNumSlots) ~= 'function'
        or type(api.GetContainerItemInfo) ~= 'function' then error('container API unavailable') end
    local indices, last = {}, NUM_TOTAL_EQUIPPED_BAG_SLOTS or NUM_BAG_SLOTS
    if type(last) ~= 'number' then error('bag count unavailable') end
    if bank then
        local bagEnum = Enum and Enum.BagIndex
        if bagEnum and type(bagEnum.CharacterBankTab_1) == 'number' then
            -- Forever's live enum uses character containers 6..14; -1 is the
            -- keyring. Query owned character containers rather than inventing
            -- legacy bank ranges or including account-bank containers.
            local bankType = Enum.BankType and Enum.BankType.Character
            if type(bankType) ~= 'number' or not C_Bank or type(C_Bank.FetchPurchasedBankTabIDs) ~= 'function' then
                error('character bank tab API unavailable')
            end
            local purchased = call(C_Bank.FetchPurchasedBankTabIDs, bankType)
            if type(purchased) ~= 'table' or #purchased == 0 then error('character bank tabs not loaded') end
            c.bank_diagnostics.layout = 'character_bank_tabs'
            c.bank_diagnostics.purchased_tab_ids = purchased
            local allowed, seen = {}, {}
            for key, value in pairs(bagEnum) do
                if type(key) == 'string' and key:match('^CharacterBankTab_%d+$') and type(value) == 'number' then
                    allowed[value] = true
                end
            end
            for _, id in ipairs(purchased) do
                if not readable(id) or type(id) ~= 'number' or not allowed[id] or id <= last or seen[id] then
                    error('invalid character bank tab IDs')
                end
                indices[#indices + 1], seen[id] = id, true
            end
            table.sort(indices)
        else
            local main = bagEnum and bagEnum.Bank or BANK_CONTAINER
            local count = NUM_BANKBAGSLOTS
            if type(main) ~= 'number' or type(count) ~= 'number' then error('personal bank indices unavailable') end
            c.bank_diagnostics.layout = 'legacy_bank_bags'
            indices[1] = main
            local first = bagEnum and bagEnum.BankBag_1 or last + 1
            for i = first, first + count - 1 do indices[#indices + 1] = i end
        end
    else
        for i = 0, last do indices[#indices + 1] = i end
    end
    local out = { observed_at = now(), complete = true, items = {}, containers = {} }
    for _, bag in ipairs(indices) do
        local capacity = call(api.GetContainerNumSlots, bag)
        if bank then c.bank_diagnostics.capacities[tostring(bag)] = capacity or 'unavailable' end
        if type(capacity) ~= 'number' or capacity < 0 then error('container capacity unavailable') end
        if bank and bag == indices[1] and capacity == 0 then error('bank contents not loaded') end
        local free = 0
        for slot = 1, capacity do
            local ok, info = pcall(api.GetContainerItemInfo, bag, slot)
            if not ok or not readable(info) then error('container slot unavailable') end
            if info then
                if type(info) ~= 'table' or not readable(info.itemID) or not readable(info.stackCount)
                    or type(info.itemID) ~= 'number' or type(info.stackCount) ~= 'number' then
                    error('container item not loaded')
                end
                out.items[#out.items + 1] = { item_id = info.itemID, quantity = info.stackCount,
                    item_link = readable(info.hyperlink) and info.hyperlink or nil, bag = bag, slot = slot }
            else free = free + 1 end
        end
        local reportedFree = call(api.GetContainerNumFreeSlots, bag)
        if type(reportedFree) == 'number' and reportedFree ~= free then error('container slots not loaded') end
        out.containers[#out.containers + 1] = { bag = bag, capacity = capacity, free_slots = free }
    end
    c.inventory = c.inventory or {}
    c.inventory[bank and 'bank' or 'bags'] = out
end
local function professionByName(list, name)
    for _, row in ipairs(list) do if row.name == name then return row end end
    local row = { name = name }
    list[#list + 1] = row
    return row
end
local function recipeData(api, id, info)
    local link = call(api.GetRecipeItemLink, id)
    local row = { recipe_id = id, name = info.name, output_item_id = itemID(link),
        item_link = link, difficulty = info.relativeDifficulty, required_skill = info.skillLevel,
        cooldown_seconds = call(api.GetRecipeCooldown, id), source = 'ForeverDataBridge' }
    local schematic = call(api.GetRecipeSchematic, id, false)
    if type(schematic) == 'table' then
        row.output_quantity_min, row.output_quantity_max = schematic.quantityMin, schematic.quantityMax
        if not row.output_item_id then row.output_item_id = schematic.outputItemID end
        local reagents, valid = {}, type(schematic.reagentSlotSchematics) == 'table'
        for _, slot in ipairs(schematic.reagentSlotSchematics or {}) do
            if slot.required ~= false then
                local options = slot.reagents
                local reagent = type(options) == 'table' and options[1]
                if slot.reagentType ~= 1 or not reagent or #options ~= 1
                    or type(reagent.itemID) ~= 'number' or type(slot.quantityRequired) ~= 'number'
                    or slot.quantityRequired <= 0 then valid = false
                else reagents[#reagents + 1] = { item_id = reagent.itemID, quantity = slot.quantityRequired } end
            end
        end
        if valid then row.reagents = reagents end
    end
    return row
end
local function scanProfessions(c)
    local list = c.professions or {}
    -- GetProfessions may have nil gaps before Fishing/Cooking/First Aid.
    for _, index in pairs({ call(GetProfessions) }) do
        local name, _, skill, maxSkill, _, _, line = call(GetProfessionInfo, index)
        if type(name) == 'string' then
            local row = professionByName(list, name)
            row.skill, row.max_skill, row.skill_line_id, row.skill_observed_at = skill, maxSkill, line, now()
        end
    end
    c.professions = list
    if not professionOpen then
        local hasSnapshot = false
        for _, row in ipairs(list) do
            if row.observed_at then hasSnapshot = true; break end
        end
        if hasSnapshot then
            status(c, 'profession_recipes', 'partial', 'Profession window closed; saved recipe snapshots retained with their original timestamps.')
        else
            status(c, 'profession_recipes', 'unobserved', 'Open an own profession window to observe recipes.')
        end
        return
    end
    local api = C_TradeSkillUI
    if not api then error('profession API unavailable') end
    for _, fn in ipairs({ 'IsTradeSkillLinked', 'IsTradeSkillGuild', 'IsNPCCrafting' }) do
        if type(api[fn]) == 'function' then
            local ok, foreign = pcall(api[fn])
            if not ok or not readable(foreign) or foreign then error('foreign or unreadable profession window') end
        end
    end
    local base = call(api.GetBaseProfessionInfo)
    if type(base) ~= 'table' or type(base.professionName) ~= 'string' then error('profession not loaded') end
    local ids = call(api.GetAllRecipeIDs)
    if type(ids) ~= 'table' or #ids == 0 then error('recipe list not loaded') end
    local known, recipes = {}, {}
    for _, id in ipairs(ids) do
        local info = call(api.GetRecipeInfo, id)
        if type(info) ~= 'table' or not readable(info.learned) or type(info.learned) ~= 'boolean' then error('recipe details not loaded') end
        if info.learned then known[#known + 1], recipes[#recipes + 1] = id, recipeData(api, id, info) end
    end
    local row = professionByName(list, base.professionName)
    row.skill, row.max_skill = base.skillLevel, base.maxSkillLevel
    row.skill_line_id = base.professionID or base.skillLineID
    row.known_recipe_ids, row.recipes, row.observed_at = known, recipes, now()
    row.complete = true
    status(c, 'profession_recipes', 'observed')
end
local function scanStatistics(c)
    local result = { observed_at = now(), unavailable = {}, spell_damage = {}, spell_crit_chance = {}, resistances = {} }
    local function put(key, value)
        if value ~= nil then result[key] = value else result.unavailable[#result.unavailable + 1] = key end
    end
    for index, name in ipairs({ 'strength', 'agility', 'stamina', 'intellect', 'spirit' }) do
        local _, effective = call(UnitStat, 'player', index); put(name, effective)
    end
    local _, effective = call(UnitArmor, 'player'); put('armor', effective)
    put('health', call(UnitHealth, 'player')); put('max_health', call(UnitHealthMax, 'player'))
    put('mana', call(UnitPower, 'player', 0)); put('max_mana', call(UnitPowerMax, 'player', 0))
    local base, positive, negative = call(UnitAttackPower, 'player')
    put('attack_power', base and positive and negative and base + positive + negative or nil)
    put('healing_power', call(GetSpellBonusHealing)); put('crit_chance', call(GetCritChance))
    local regen, casting = call(GetManaRegen)
    put('mana_regen', regen); put('mana_regen_casting', casting)
    -- APIs expose bonuses, not a universal chance to hit every target.
    put('hit_modifier_percent', call(GetHitModifier)); put('spell_hit_modifier_percent', call(GetSpellHitModifier))
    result.unavailable[#result.unavailable + 1] = 'target_specific_hit_chance'
    for school = 1, 7 do
        result.spell_damage[school] = call(GetSpellBonusDamage, school)
        result.spell_crit_chance[school] = call(GetSpellCritChance, school)
    end
    for school = 0, 6 do
        local _, total = call(UnitResistance, 'player', school); result.resistances[school] = total
    end
    if not next(result.spell_damage) then result.unavailable[#result.unavailable + 1] = 'spell_damage' end
    if not next(result.resistances) then result.unavailable[#result.unavailable + 1] = 'resistances' end
    c.statistics = result
end
local function scanReputation(c)
    local api = C_Reputation
    local count = call(api and api.GetNumFactions)
    if type(count) ~= 'number' then error('reputation API unavailable') end
    local rows = {}
    for i = 1, count do
        local d = call(api.GetFactionDataByIndex, i)
        if type(d) ~= 'table' then error('reputation not loaded') end
        if not d.isHeader or d.isHeaderWithRep then
            rows[#rows + 1] = { faction_id = d.factionID, name = d.name, standing = d.reaction,
                current = d.currentStanding, minimum = d.currentReactionThreshold, maximum = d.nextReactionThreshold }
        end
    end
    c.reputation, c.reputation_observed_at = rows, now()
    status(c, 'reputation', 'partial', 'Only currently exposed faction rows; collapsed headers may hide factions.')
end
local function scanCurrencies(c)
    local api = C_CurrencyInfo
    local favor = call(api and api.GetCurrencyInfo, 3402)
    if type(favor) ~= 'table' or type(favor.quantity) ~= 'number' then error('Merchant Favor API unavailable') end
    c.currencies = { { currency_id = 3402, name = favor.name or "Merchant's Favor", quantity = favor.quantity, observed_at = now() } }
    c.currencies_observed_at = now()
    status(c, 'currencies', 'partial', 'Merchant Favor 3402 is verified in installed ForeverRecipes; other currencies not enumerated.')
end
local function traitTree(configID, treeID)
    local api = C_Traits
    if call(api.ConfigHasStagedChanges, configID) then error('talent changes not committed') end
    local ids = call(api.GetTreeNodes, treeID)
    if type(ids) ~= 'table' or #ids == 0 then error('talent tree not loaded') end
    local tree = { tree_id = treeID, talents = {} }
    for _, nodeID in ipairs(ids) do
        local node = call(api.GetNodeInfo, configID, nodeID)
        if type(node) ~= 'table' then error('talent node unavailable') end
        for _, entryID in ipairs(node.entryIDs or {}) do
            local entry = call(api.GetEntryInfo, configID, entryID)
            local definition = entry and call(api.GetDefinitionInfo, entry.definitionID)
            if not definition then error('talent definition unavailable') end
            local active = node.activeEntry and node.activeEntry.entryID == entryID
            local spellID = definition.spellID or definition.overriddenSpellID
            local spell = call(C_Spell and C_Spell.GetSpellInfo, spellID)
            tree.talents[#tree.talents + 1] = { node_id = nodeID, entry_id = entryID, spell_id = spellID,
                name = spell and spell.name or call(GetSpellInfo, spellID), rank = active and node.activeRank or 0,
                max_rank = node.maxRanks }
        end
    end
    return tree
end
local function scanTalents(c)
    local api = C_Traits
    if not api then error('trait APIs unavailable') end
    local result = { observed_at = now(), trees = {}, available_points = call(GetUnspentTalentPoints) }
    local configID = call(C_ClassTalents and C_ClassTalents.GetActiveConfigID)
    local config = configID and call(api.GetConfigInfo, configID)
    if type(config) ~= 'table' or type(config.treeIDs) ~= 'table' then error('class talents unavailable') end
    for _, treeID in ipairs(config.treeIDs) do result.trees[#result.trees + 1] = traitTree(configID, treeID) end
    local legacyID = Constants and Constants.LegacyConsts and Constants.LegacyConsts.LEGACY_TREE_PROFESSIONS_ID
    -- 1187 is the fallback used by installed ForeverRecipes/Pricing/Crafting.lua.
    legacyID = legacyID or 1187
    local legacyConfig = call(api.GetConfigIDByTreeID, legacyID)
    if legacyConfig then
        local ok, tree = pcall(traitTree, legacyConfig, legacyID)
        if ok then result.legacy_professions = tree else result.legacy_unavailable = true end
    else result.legacy_unavailable = true end
    c.talents = result
end
local function scanQuests(c)
    local api = C_QuestLog
    local count = call(api and api.GetNumQuestLogEntries)
    if type(count) ~= 'number' then error('quest API unavailable') end
    local result = { observed_at = now(), active = {}, limitations = { 'Objective text retained; item IDs and dungeon classification may be unavailable.' } }
    for i = 1, count do
        local info = call(api.GetInfo, i)
        if type(info) ~= 'table' then error('quest details unavailable') end
        if not info.isHeader and info.questID and info.questID > 0 then
            local objectives = call(api.GetQuestObjectives, info.questID)
            local row = { quest_id = info.questID, title = info.title, level = info.level,
                complete = info.isComplete, group_size = info.suggestedGroup, objectives = {} }
            if type(objectives) == 'table' then
                for _, objective in ipairs(objectives) do
                    row.objectives[#row.objectives + 1] = { text = objective.text, type = objective.type,
                        finished = objective.finished, fulfilled = objective.numFulfilled, required = objective.numRequired }
                end
            else row.objectives_unavailable = true end
            result.active[#result.active + 1] = row
        end
    end
    result.completed_ids = call(api.GetAllCompletedQuestIDs)
    if type(result.completed_ids) ~= 'table' then result.completed_ids = nil; result.completed_unavailable = true end
    c.quests = result
end
local collectors = {
    equipment = scanEquipment, bags = function(c) scanContainers(c, false) end,
    bank = function(c) scanContainers(c, true) end, professions = scanProfessions,
    statistics = scanStatistics, reputation = scanReputation, currencies = scanCurrencies,
    talents = scanTalents, quests = scanQuests,
}
local bankFailureReasons = {
    ['container API unavailable'] = true, ['bag count unavailable'] = true,
    ['personal bank indices unavailable'] = true, ['container capacity unavailable'] = true,
    ['bank contents not loaded'] = true, ['container slot unavailable'] = true,
    ['container item not loaded'] = true, ['container slots not loaded'] = true,
    ['character bank tab API unavailable'] = true, ['character bank tabs not loaded'] = true,
    ['invalid character bank tab IDs'] = true,
}
function FDB.Scan(selected)
    local c = character()
    if not c then return false end
    c.bank_diagnostics = c.bank_diagnostics or {}
    c.bank_diagnostics.events = { opened_at = bankEvents.opened_at, closed_at = bankEvents.closed_at }
    c.bank_diagnostics.open_at_last_scan = bankOpen
    for key, collector in pairs(collectors) do
        if (not selected or selected[key]) and (key ~= 'bank' or bankOpen) then
            status(c, key, 'observed')
            local ok, failure = pcall(collector, c)
            if not ok then
                -- Export only our fixed diagnostic labels, never arbitrary API error text.
                local reason = type(failure) == 'string' and failure:match(': ([^:]+)$')
                if key ~= 'bank' or not bankFailureReasons[reason] then
                    reason = 'API absent, data not loaded, or unreadable; previous observation retained.'
                end
                status(c, key, 'unavailable', reason)
            end
        end
    end
    if not c.inventory.bank and not (c.dataset_status and c.dataset_status.bank) then
        status(c, 'bank', 'unobserved', 'Open the personal bank to observe its contents.')
    end
    return true
end
function FDB.Status()
    print('ForeverDataBridge version ' .. FDB.version)
    local db = ensureDB()
    local count = 0
    for _, c in pairs(db.characters) do
        count = count + 1
        print('ForeverDataBridge: ' .. (c.identity and c.identity.full_name or '?') .. ' snapshot ' .. tostring(c.observed_at))
        for _, row in ipairs(c.professions or {}) do print('  ' .. row.name .. ': recipes observed ' .. tostring(row.observed_at or 'never')) end
        for _, key in ipairs({ 'bags', 'bank' }) do
            local value = c.inventory and c.inventory[key]
            print('  ' .. key .. ': ' .. (value and ('observed ' .. tostring(value.observed_at)) or 'no successful snapshot'))
        end
        for key, value in pairs(c.dataset_status or {}) do
            if value.state ~= 'observed' then print('  ' .. key .. ': ' .. value.state .. ' - ' .. (value.reason or '')) end
        end
    end
    if count == 0 then print('ForeverDataBridge: no snapshot yet.') end
    print('Run /reload or log out normally to persist. The extractor reads disk, not live game state.')
end
local function queue(categories)
    for key in pairs(categories) do dirty[key] = true end
    if queued then return end
    queued = true
    local function flush()
        queued = false
        local selected = dirty; dirty = {}
        FDB.Scan(selected)
    end
    if C_Timer and type(C_Timer.After) == 'function' then C_Timer.After(0.5, flush) else flush() end
end
local events = {
    PLAYER_LOGIN = collectors, PLAYER_ENTERING_WORLD = collectors,
    BAG_UPDATE_DELAYED = { bags = true, bank = true }, PLAYERBANKSLOTS_CHANGED = { bank = true },
    BANK_TABS_CHANGED = { bank = true },
    PLAYER_EQUIPMENT_CHANGED = { equipment = true, statistics = true }, UPDATE_INVENTORY_DURABILITY = { equipment = true },
    GET_ITEM_INFO_RECEIVED = { equipment = true }, PLAYER_MONEY = {}, PLAYER_XP_UPDATE = {}, PLAYER_LEVEL_UP = { statistics = true },
    UNIT_STATS = { statistics = true }, UNIT_AURA = { statistics = true },
    UPDATE_FACTION = { reputation = true }, CURRENCY_DISPLAY_UPDATE = { currencies = true },
    QUEST_LOG_UPDATE = { quests = true }, TRAIT_CONFIG_UPDATED = { talents = true },
    PLAYER_TALENT_UPDATE = { talents = true }, SKILL_LINES_CHANGED = { professions = true },
    TRADE_SKILL_LIST_UPDATE = { professions = true }, TRADE_SKILL_DATA_SOURCE_CHANGED = { professions = true },
}
local frame = CreateFrame('Frame')
for event in pairs(events) do pcall(frame.RegisterEvent, frame, event) end
for _, event in ipairs({ 'BANKFRAME_OPENED', 'BANKFRAME_CLOSED', 'TRADE_SKILL_SHOW', 'TRADE_SKILL_CLOSE' }) do pcall(frame.RegisterEvent, frame, event) end
frame:SetScript('OnEvent', function(_, event, unit)
    if (event == 'UNIT_STATS' or event == 'UNIT_AURA' or event == 'PLAYER_XP_UPDATE') and unit and unit ~= 'player' then return end
    if event == 'BANKFRAME_OPENED' then bankOpen = true; bankEvents.opened_at = now(); queue({ bank = true })
    elseif event == 'BANKFRAME_CLOSED' then bankOpen = false; bankEvents.closed_at = now()
    elseif event == 'TRADE_SKILL_SHOW' then professionOpen = true; queue({ professions = true })
    elseif event == 'TRADE_SKILL_CLOSE' then professionOpen = false
    elseif events[event] then queue(events[event]) end
end)
SLASH_FOREVERDATABRIDGE1 = '/fdb'
SlashCmdList.FOREVERDATABRIDGE = function(message)
    message = (message or ''):lower():match('^%s*(.-)%s*$')
    if message == 'scan' then
        if FDB.Scan() then print('ForeverDataBridge: accessible datasets refreshed; /fdb status shows gaps. /reload to persist.')
        else print('ForeverDataBridge: player identity unavailable; try again after login.') end
    elseif message == '' or message == 'status' then FDB.Status()
    else print('/fdb scan - observe accessible data; /fdb status - timestamps and gaps; /fdb help') end
end
