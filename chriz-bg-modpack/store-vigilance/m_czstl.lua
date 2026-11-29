-- Chriz BG Modpack: Merchant Vigilance & Fence Economy EEex bootstrap (Component 701).
CZSTL = CZSTL or CBRSTL or {}
CBRSTL = CZSTL
if CZSTL.queued then return end
CZSTL.queued = true

local ok, why = pcall(function()
    assert(EEex_Active, "EEex is not active; start the game through InfinityLoader")
    assert(type(Infinity_DoFile) == "function", "missing Infinity_DoFile")
    Infinity_DoFile("CZSTL")
    assert(CZSTL.core and type(CZSTL.Start) == "function", "CZSTL.lua did not load")
    if type(CZSTL.RegisterOptions) == "function" then
        CZSTL.RegisterOptions()
    end
    CZSTL.Start()
    if type(EEex_GameState_AddInitializedListener) == "function" then
        EEex_GameState_AddInitializedListener(CZSTL.OnGameInitialized)
    end
    if type(EEex_GameState_AddDestroyedListener) == "function" then
        EEex_GameState_AddDestroyedListener(CZSTL.OnGameDestroyed)
    end
end)

if not ok then
    local okStr, text = pcall(tostring, why)
    if not okStr or type(text) ~= "string" then text = "unprintable error" end
    CZSTL.refused = text:gsub("[\r\n]+", " ")
    pcall(print, "[CBM Store Vigilance] inactive: " .. CZSTL.refused)
end
