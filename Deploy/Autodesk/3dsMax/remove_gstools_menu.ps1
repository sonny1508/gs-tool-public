<#
Takes the GSTools menu off 3ds Max's menu bar in every saved menu file (*.mnux) under the
given folder (the user's %LOCALAPPDATA%\Autodesk\3dsMax). Max 2023-2024 save the menu bar
there, GSTools included, so it outlives the bundle. 2025 and later build menus at each start
and save none.

A menu is known by its position among the file's <Menu> elements, so the GSTools menus stay
in the file, unused, and only the items that put them on a menu bar go: renumbering every
menu would be riskier than leaving them. The startup script replaces them on a reinstall.
#>
param([Parameter(Mandatory = $true)][string]$MaxUserRoot)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path -LiteralPath $MaxUserRoot)) { exit 0 }
$failed = 0

foreach ($file in Get-ChildItem -LiteralPath $MaxUserRoot -Recurse -Filter '*.mnux' -File) {
    try {
        $path = $file.FullName
        $bytes = [IO.File]::ReadAllBytes($path)
        $bom = $bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF
        $text = [IO.File]::ReadAllText($path)
        if ($text -notmatch 'title="GSTools"') { continue }

        $menus = @(([xml]$text).ADSK_MNU.MenuManager.Menu)
        $ids = @(for ($i = 0; $i -lt $menus.Count; $i++) { if ($menus[$i].title -eq 'GSTools') { $i } })
        if ($ids.Count -eq 0) { continue }

        $pattern = '[ \t]*<Item\b[^>]*\bsubMenuID="(' + ($ids -join '|') + ')"[^>]*/>[ \t]*\r?\n?'
        $new = [regex]::Replace($text, $pattern, '')
        if ($new -eq $text) { continue }

        $check = @(([xml]$new).ADSK_MNU.MenuManager.Menu)
        if ($check.Count -ne $menus.Count) { throw "the edit changed the number of menus" }

        [IO.File]::WriteAllText($path, $new, (New-Object Text.UTF8Encoding $bom))
        Write-Output "Removed the GSTools menu from $path"
    }
    catch {
        Write-Output "[WARN] Could not edit ${path}: $($_.Exception.Message)"
        $failed = 1
    }
}
exit $failed
