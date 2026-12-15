macroScript Scene_Checker
category:"GSTools"
tooltip:"Scene Checker"
buttonText:"Scene Checker"
(
	-- gsToolsRoot is set at startup by the bundle's gs_menu_startup.ms.
	local p = pathConfig.appendPath (::gsToolsRoot as string) "review\\scene_checker\\scene_checker_ui.py"
	if doesFileExist p then python.ExecuteFile p
	else messageBox ("Scene Checker script not found:\n" + p) title:"Scene Checker"
)
