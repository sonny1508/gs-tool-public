macroScript GS_File_Transfer
Category:"GSTools"
toolTip:"GS File Transfer"
buttonText:"GS File Transfer"
(
	-- gsToolsRoot is set at startup by the bundle's gs_menu_startup.ms.
	local p = pathConfig.appendPath (::gsToolsRoot as string) "file_io\\file_transfer\\gs_file_transfer.py"
	if doesFileExist p then python.ExecuteFile p
	else messageBox ("GS File Transfer script not found:\n" + p) title:"GS File Transfer"
)
