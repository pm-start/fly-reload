param(
    [Parameter(Mandatory = $true)][string]$RomPath,
    [int]$Port = 8766,
    [string]$SourceSave
)
$ErrorActionPreference = 'Stop'
$testRoot = Join-Path $env:TMP ('fly-reloaded-mcp-' + $Port)
New-Item -ItemType Directory -Path $testRoot -Force | Out-Null
$romRoot = Join-Path 'C:\Users\liru55\Documents\agents\fly-reloaded\roms' ('mcp-' + $Port)
New-Item -ItemType Directory -Path $romRoot -Force | Out-Null
$sourceRom = (Resolve-Path -LiteralPath $RomPath).Path
$testRom = Join-Path $romRoot 'fly-reloaded-test.gba'
if ($sourceRom -ne $testRom) { Copy-Item -LiteralPath $sourceRom -Destination $testRom -Force }
if ($SourceSave) {
    $testSave = Join-Path $testRoot 'fly-reloaded-test.sav'
    if (Test-Path -LiteralPath $testSave) { throw "Test save already exists: $testSave. Use a different port to avoid replacing test progress." }
    # mGBA may keep the source save open. Copy its bytes unchanged using shared read access.
    $sourceStream = [System.IO.File]::Open((Resolve-Path -LiteralPath $SourceSave).Path, [System.IO.FileMode]::Open, [System.IO.FileAccess]::Read, [System.IO.FileShare]::ReadWrite)
    try {
        $targetStream = [System.IO.File]::Open($testSave, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write, [System.IO.FileShare]::None)
        try { $sourceStream.CopyTo($targetStream) } finally { $targetStream.Dispose() }
    } finally { $sourceStream.Dispose() }
}
$packageLua = 'C:\Users\liru55\.codex\integrations\mgba\node_modules\mcp-mgba\lua'
$bridgePath = Join-Path $testRoot 'bridge.lua'
$bridge = [System.IO.File]::ReadAllText((Join-Path $packageLua 'bridge.lua'))
$bridge = $bridge.Replace('local PORT = 8765', ('local PORT = ' + $Port))
[System.IO.File]::WriteAllText($bridgePath, $bridge, [System.Text.UTF8Encoding]::new($false))
Copy-Item -LiteralPath (Join-Path $packageLua 'json.lua') -Destination (Join-Path $testRoot 'json.lua') -Force
if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) { throw "Port $Port already occupied; choose another port." }
$mgbaExe = 'C:\Users\liru55\Desktop\mGBA-celio-2.0.0-rom64-win64\mGBA-celio-rom64\mGBA.exe'
$arguments = @('-C', 'mute=1', '-C', ('savegamePath="' + $testRoot + '"'), '-C', ('savestatePath="' + $testRoot + '"'), '--script', ('"' + $bridgePath + '"'), ('"' + $testRom + '"'))
$process = Start-Process -FilePath $mgbaExe -ArgumentList $arguments -WorkingDirectory $testRoot -WindowStyle Hidden -PassThru
[PSCustomObject]@{ ProcessId = $process.Id; Port = $Port; ROM = $testRom; SaveDirectory = $testRoot; Bridge = $bridgePath } | ConvertTo-Json
