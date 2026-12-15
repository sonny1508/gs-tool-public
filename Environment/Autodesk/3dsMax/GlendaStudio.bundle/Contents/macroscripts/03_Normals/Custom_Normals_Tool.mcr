macroScript Custom_Normals_Tool
category:	"GSTools"
tooltip:	"Custom Normals Tool"
buttonText:	"Custom Normals Tool"
silentErrors: true
icon:#("CustomNormalsToolIcon",1)
(
	-- gsToolsRoot is set at startup by the bundle's gs_menu_startup.ms.
	local p = pathConfig.appendPath (::gsToolsRoot as string) "normals\\N00BY_Scripts\\n00by_Custom_Normals_Tool_v1.2.mse"
	if doesFileExist p then fileIn p
	else messageBox ("Custom Normals Tool script not found:\n" + p) title:"Custom Normals Tool"
)
