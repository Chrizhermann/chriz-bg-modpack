-- M_CZSRC.lua — EEex startup loader for Component 706 (Default UI Search).
if EEex_Active then
	local ok, mod = pcall(Infinity_DoFile, "CZSRC")
	if ok and type(mod) == "table" and type(mod.Init) == "function" then
		pcall(mod.Init)
	elseif type(_G.CZSRC) == "table" and type(_G.CZSRC.Init) == "function" then
		pcall(_G.CZSRC.Init)
	end
end
