-- Chriz BG Modpack: Container Quality of Life EEex bootstrap (Component 709).
if not _G.EEex_Active then return end

local ok, err = pcall(function()
	assert(type(_G.Infinity_DoFile) == "function", "missing Infinity_DoFile")
	_G.Infinity_DoFile("CZBAG")
end)

if not ok then
	pcall(print, "[CBM Container QoL] load failed: " .. tostring(err))
end
