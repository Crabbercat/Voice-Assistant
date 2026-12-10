param(
    [string]$Voice = "vais1000",
    [ValidateSet("low", "medium")]
    [string]$Quality = "medium"
)

$ErrorActionPreference = "Stop"

$projectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$modelDir = Join-Path $projectRoot "models\piper"
New-Item -ItemType Directory -Force -Path $modelDir | Out-Null

$baseUrl = "https://huggingface.co/rhasspy/piper-voices/resolve/v1.0.0/vi/vi_VN/$Voice/$Quality"
$modelName = "vi_VN-$Voice-$Quality"
$modelPath = Join-Path $modelDir "$modelName.onnx"
$configPath = Join-Path $modelDir "$modelName.onnx.json"

Write-Host "Installing Piper TTS Python package..."
$python = Join-Path $projectRoot ".venv\Scripts\python.exe"
if (-not (Test-Path $python)) {
    $python = "python"
}
& $python -m pip install -r (Join-Path $projectRoot "backend\requirements\tts.txt")
if ($LASTEXITCODE -ne 0) {
    throw "Could not install Piper TTS dependencies."
}

foreach ($item in @(
    @{ Url = "$baseUrl/$modelName.onnx"; Path = $modelPath },
    @{ Url = "$baseUrl/$modelName.onnx.json"; Path = $configPath }
)) {
    Write-Host "Downloading $($item.Url)"
    Invoke-WebRequest -Uri $item.Url -OutFile $item.Path
}

Write-Host "Piper Vietnamese voice installed:"
Write-Host "  Model:  $modelPath"
Write-Host "  Config: $configPath"
