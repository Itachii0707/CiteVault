# Start portable Ollama strictly inside d:\Projects\citevault (zero C: writes)
$RepoRoot = Split-Path -Parent $PSScriptRoot
$OllamaExe = Join-Path $RepoRoot "tools\ollama\ollama.exe"
if (-not (Test-Path $OllamaExe)) {
    throw "Portable Ollama binary not found at $OllamaExe"
}

$CacheRoot = Join-Path $RepoRoot ".cache\ollama"
$ModelsDir = Join-Path $CacheRoot "models"
$AppDataDir = Join-Path $CacheRoot "appdata"
$TempDir = Join-Path $RepoRoot ".cache\tmp"

New-Item -ItemType Directory -Force -Path $ModelsDir, $AppDataDir, $TempDir | Out-Null

$env:OLLAMA_HOST = "127.0.0.1:11434"
$env:OLLAMA_MODELS = $ModelsDir
$env:HOME = $CacheRoot
$env:USERPROFILE = $CacheRoot
$env:LOCALAPPDATA = $AppDataDir
$env:APPDATA = $AppDataDir
$env:TMP = $TempDir
$env:TEMP = $TempDir

& $OllamaExe serve
