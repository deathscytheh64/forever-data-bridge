-- Run from repository root: lua forever-data-bridge/tests/addon_smoke.lua
local clock, timers, registered = 100, {}, {}
local playerName, playerSurname = 'Sample', 'Stone'
local currentProfession, foreign, badRecipe, badBag = 'Alchemy', false, false, false
local frame
_G = _G or _ENV
time = function() return clock end
UnitName = function() return playerName, playerSurname end
GetRealmName = function() return '' end
GetCurrentRegion = function() return 1 end
GetBuildInfo = function() return '1.60.1', '71139', 'date', 16001 end
UnitClass = function() return 'Shaman', 'SHAMAN' end
UnitFactionGroup = function() return 'Alliance' end
UnitLevel = function() return 30 end
GetMoney = function() return 12345 end
GetInventoryItemLink = function(_, slot) if slot == 1 then return '|Hitem:100:12:0|h[Hat]|h' end end
GetInventoryItemDurability = function() return 20, 30 end
GetItemInfo = function() return 'Hat', 'link', 2, 35 end
GetItemStats = function() return { ITEM_MOD_INTELLECT_SHORT = 5 } end
Auctionator = { State = { CurrentRealm = 'PvE Alliance' } }
NUM_BAG_SLOTS, NUM_BANKBAGSLOTS, BANK_CONTAINER = 4, 7, -1
C_Container = {
    GetContainerNumSlots = function(bag) if badBag then error('unloaded') end; return (bag == 0 or bag == -1 or bag == 5) and 1 or 0 end,
    GetContainerItemInfo = function(bag)
        return { itemID = bag == -1 and 200 or (bag == 5 and 300 or 100), stackCount = 3, hyperlink = '|Hitem:100:0|h[X]|h' }
    end,
    GetContainerNumFreeSlots = function() return 0 end,
}
GetProfessions = function() return 1, nil, nil, 4 end
GetProfessionInfo = function(i)
    if i == 1 then return 'Alchemy', nil, 174, 225, nil, nil, 171 end
    return 'Cooking', nil, 160, 225, nil, nil, 185
end
C_TradeSkillUI = {
    IsTradeSkillLinked = function() return foreign end,
    IsTradeSkillGuild = function() return false end,
    IsNPCCrafting = function() return false end,
    GetBaseProfessionInfo = function() return {professionName=currentProfession,skillLevel=174,maxSkillLevel=225,professionID=171} end,
    GetAllRecipeIDs = function() return { 10, 11 } end,
    GetRecipeInfo = function(id) if badRecipe then return nil end; return { learned = id == 10, name = 'Potion' } end,
    GetRecipeItemLink = function() return '|Hitem:118:0|h[Potion]|h' end,
    GetRecipeSchematic = function() return {quantityMin=1,quantityMax=1,reagentSlotSchematics={{required=true,reagentType=1,quantityRequired=2,reagents={{itemID=2447}}}}} end,
}
C_Reputation = {
    GetNumFactions = function() return 1 end,
    GetFactionDataByIndex = function() return {name='Commerce',factionID=1,reaction=4,currentStanding=10,currentReactionThreshold=0,nextReactionThreshold=3000} end,
}
C_CurrencyInfo = { GetCurrencyInfo=function() return {name="Merchant's Favor",quantity=45} end }
C_QuestLog = {
    GetNumQuestLogEntries=function() return 1 end,
    GetInfo=function() return {questID=7,title='Quest',level=30} end,
    GetQuestObjectives=function() return {{text='Collect',type='item',numFulfilled=1,numRequired=3}} end,
    GetAllCompletedQuestIDs=function() return {5,6} end,
}
C_Timer = {After=function(_, callback) timers[#timers+1]=callback end}
CreateFrame = function()
    frame = {RegisterEvent=function(_,name) registered[name]=true end, SetScript=function(_,_,fn) frame.event=fn end}
    return frame
end
SlashCmdList = {}
local messages = {}
print = function(value) messages[#messages+1]=value end
assert(loadfile('forever-data-bridge/addon/ForeverDataBridge/Core.lua'))('ForeverDataBridge')
local function emit(event, ...) frame.event(frame,event,...) end
local function flush()
    local pending=timers; timers={}
    for _, fn in ipairs(pending) do fn() end
end
local function get() return ForeverDataBridgeDB.characters[':Sample Stone'] end
local function prof(c,name) for _,p in ipairs(c.professions) do if p.name==name then return p end end end
emit('PLAYER_LOGIN'); emit('PLAYER_ENTERING_WORLD')
assert(#timers==1,'login events should debounce')
flush()
local c=get()
assert(c and c.identity.full_name=='Sample Stone' and c.identity.realm==nil,'surname must not become realm')
assert(c.identity.directory_name=='Sample-Stone' and c.identity.region==1 and c.market_key=='PvE Alliance')
assert(c.inventory.bank==nil,'unobserved bank must be absent')
assert(#c.inventory.bags.items==1 and c.inventory.bags.items[1].item_id==100)
assert(#c.professions==2 and prof(c,'Cooking'),'nil profession gaps must not omit secondary skills')
assert(prof(c,'Alchemy').observed_at==nil,'closed profession not marked scanned')
assert(c.equipment[1].enchantment_id==12 and c.equipment[1].max_durability==30)
assert(c.quests.active[1].quest_id==7 and c.quests.completed_ids[1]==5)
assert(c.currencies[1].quantity==45 and c.dataset_status.talents.state=='unavailable')
clock=200; emit('TRADE_SKILL_SHOW'); flush()
assert(prof(c,'Alchemy').observed_at==200 and #prof(c,'Alchemy').known_recipe_ids==1)
assert(prof(c,'Alchemy').recipes[1].output_item_id==118)
assert(prof(c,'Alchemy').recipes[1].reagents[1].quantity==2)
assert(prof(c,'Cooking').observed_at==nil,'open recipes must not attach to other profession')
clock=300; emit('TRADE_SKILL_LIST_UPDATE'); flush()
assert(#c.professions==2,'repeat scan must not duplicate professions')
foreign=true; clock=400; emit('TRADE_SKILL_LIST_UPDATE'); flush()
assert(prof(c,'Alchemy').observed_at==300,'linked profession must retain previous observation')
foreign=false; badRecipe=true; clock=500; emit('TRADE_SKILL_LIST_UPDATE'); flush()
assert(prof(c,'Alchemy').observed_at==300,'failed recipe read must preserve snapshot')
badRecipe=false; emit('TRADE_SKILL_CLOSE'); clock=600; ForeverDataBridge.Scan()
assert(prof(c,'Alchemy').observed_at==300,'manual scan closed must preserve recipe timestamp')
assert(c.dataset_status.profession_recipes.state=='partial','closed window must not label saved recipes unobserved')
clock=700; emit('BANKFRAME_OPENED'); flush()
assert(c.inventory.bank.observed_at==700 and #c.inventory.bank.items==2)
for _,row in ipairs(c.inventory.bank.items) do assert(row.bag==-1 or row.bag>=5,'bank must exclude carried bags') end
emit('BANKFRAME_CLOSED'); clock=800; emit('PLAYERBANKSLOTS_CHANGED'); flush()
assert(c.inventory.bank.observed_at==700,'closed bank events must not fabricate freshness')
emit('BANKFRAME_OPENED'); emit('BANKFRAME_CLOSED'); flush()
assert(c.inventory.bank.observed_at==700,'close before debounce must not read stale bank')
local previousBags=c.inventory.bags
badBag=true; clock=900; emit('BAG_UPDATE_DELAYED'); flush()
assert(c.inventory.bags==previousBags and c.dataset_status.bags.state=='unavailable')
badBag=false
local previousCurrencies=c.currencies
C_CurrencyInfo=nil; ForeverDataBridge.Scan()
assert(c.currencies==previousCurrencies and c.dataset_status.currencies.state=='unavailable')
playerName='Other'; playerSurname='Person'; clock=1000; ForeverDataBridge.Scan()
assert(ForeverDataBridgeDB.characters[':Other Person'] and ForeverDataBridgeDB.characters[':Other Person'].inventory.bank==nil)
assert(c.inventory.bank.observed_at==700,'characters must be isolated')
local other=ForeverDataBridgeDB.characters[':Other Person']
local bankCount=NUM_BANKBAGSLOTS
NUM_BANKBAGSLOTS=nil
emit('BANKFRAME_OPENED'); flush()
assert(other.inventory.bank==nil)
assert(other.dataset_status.bank.state=='unavailable','failed bank read must not become unobserved')
assert(other.dataset_status.bank.reason=='personal bank indices unavailable')
assert(other.bank_diagnostics.num_bank_bag_slots=='unavailable')
emit('BANKFRAME_CLOSED'); ForeverDataBridge.Scan()
assert(other.dataset_status.bank.state=='unavailable','closed scan must retain bank failure')
assert(other.bank_diagnostics.events.closed_at==1000 and other.addon_version=='1.0.3')
NUM_BANKBAGSLOTS=bankCount
-- Reproduce the actual Forever layout: no legacy bank constants, a carried
-- reagent bag at 5, personal containers 6..14, and account containers 15..23.
NUM_BANKBAGSLOTS, BANK_CONTAINER = nil, nil
NUM_TOTAL_EQUIPPED_BAG_SLOTS = 5
Enum = { BankType={Character=0,Account=2}, BagIndex={Keyring=-1,ReagentBag=5,
    CharacterBankTab_1=6,CharacterBankTab_2=7,CharacterBankTab_3=8,AccountBankTab_1=15} }
local purchased = {7,6}
C_Bank = { FetchPurchasedBankTabIDs=function(kind) assert(kind==0,'only personal bank allowed'); return purchased end }
C_Container.GetContainerNumSlots=function(bag) return (bag==6 or bag==7) and 1 or 0 end
clock=1100; emit('BANKFRAME_OPENED'); flush()
assert(other.inventory.bank and #other.inventory.bank.items==2,'Forever character containers must be captured')
assert(other.inventory.bank.containers[1].bag==6 and other.inventory.bank.containers[2].bag==7)
assert(other.bank_diagnostics.layout=='character_bank_tabs')
local goodBank=other.inventory.bank
purchased={6,15}; clock=1200; ForeverDataBridge.Scan()
assert(other.inventory.bank==goodBank,'account containers must never enter personal inventory')
assert(other.dataset_status.bank.reason=='invalid character bank tab IDs')
purchased={}; ForeverDataBridge.Scan()
assert(other.inventory.bank==goodBank and other.dataset_status.bank.reason=='character bank tabs not loaded')
purchased={6,7}; emit('BANKFRAME_CLOSED'); clock=1300; ForeverDataBridge.Scan()
assert(other.inventory.bank==goodBank and goodBank.observed_at==1100,'closed bank must preserve actual timestamp')
ForeverDataBridge.Status()
assert(#messages>0)
io.write('addon smoke: all assertions passed\n')
