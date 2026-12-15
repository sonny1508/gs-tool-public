-- NikScripts UV Tools and PolySmoother only run from Max's own user scripts folder: their
-- loaders (encrypted, run later as this bundle's post-start-up scripts) look for their files
-- under #userScripts. So this pre-start-up script copies their folders there first, for the
-- running Max version. A file is copied when it's missing there or differs in size or date;
-- the tools' own settings files only when missing, so artists keep their settings.
(
    local fileIO = dotNetClass "System.IO.File"
    local keep = #("polysmoother.ini", "uvtools_settings.ini")
    -- This file is ...\GlendaStudio.bundle\Contents\scripts\startup\gs_vendor_setup.ms.
    local srcRoot = pathConfig.removePathLeaf (pathConfig.removePathLeaf (getSourceFileName()))
    local dstRoot = getDir #userScripts
    local copied = 0
    local failed = 0
    for vendor in #("NikScripts", "PolySmoother") do
    (
        local src = pathConfig.appendPath srcRoot vendor
        local files = (dotNetClass "System.IO.Directory").GetFiles src "*" (dotNetClass "System.IO.SearchOption").AllDirectories
        for f in files do
        (
            local target = pathConfig.appendPath dstRoot (substring f (srcRoot.count + 2) -1)
            local needed = not (doesFileExist target)
            if not needed and (findItem keep (toLower (filenameFromPath f))) == 0 do
            (
                local a = dotNetObject "System.IO.FileInfo" f
                local b = dotNetObject "System.IO.FileInfo" target
                needed = a.Length != b.Length or a.LastWriteTimeUtc.Ticks != b.LastWriteTimeUtc.Ticks
            )
            if needed do
            (
                try
                (
                    makeDir (getFilenamePath target) all:true
                    fileIO.Copy f target true
                    copied += 1
                )
                catch
                (
                    failed += 1
                    format "[GSTools] Could not copy % to %: %\n" f target (getCurrentException())
                )
            )
        )
    )
    format "[GSTools] Vendor tools in %: % file(s) copied, % failed\n" dstRoot copied failed
)
