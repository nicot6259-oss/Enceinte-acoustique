param(
    [string]$Target = (Join-Path (Split-Path $PSScriptRoot -Parent) '.venv\Scripts\enceinte-acoustique.exe'),
    [string]$Icon = $Target,
    [string]$Name = 'Enceinte acoustique'
)

$ErrorActionPreference = 'Stop'
if (-not (Test-Path $Target)) {
    throw "Exécutable introuvable : $Target. Installez d’abord l’application avec pip install -e ."
}

$shell = New-Object -ComObject WScript.Shell
$desktop = [Environment]::GetFolderPath('Desktop')
$shortcutPath = Join-Path $desktop "$Name.lnk"
$shortcut = $shell.CreateShortcut($shortcutPath)
$shortcut.TargetPath = $Target
$shortcut.WorkingDirectory = Split-Path $Target
$shortcut.Description = "Lance Enceinte acoustique"
if (Test-Path $Icon) {
    $shortcut.IconLocation = $Icon
}
$shortcut.Save()
Write-Host "Raccourci créé : $shortcutPath"
