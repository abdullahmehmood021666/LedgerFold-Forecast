$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
. .\configure_workspace.ps1
$downloads = Join-Path $workspaceCache "downloads"
New-Item -ItemType Directory -Path $downloads -Force | Out-Null
New-Item -ItemType Directory -Path 'models' -Force | Out-Null

function Get-VerifiedDownload($Url, $Path, $Sha256) {
    if ((Test-Path -LiteralPath $Path) -and (Get-FileHash -LiteralPath $Path).Hash -eq $Sha256) {
        return
    }
    $partial = Join-Path $downloads ((Split-Path $Path -Leaf) + ".part")
    curl.exe --fail --location --retry 2 --silent --show-error --output $partial $Url
    if ($LASTEXITCODE -ne 0) {
        throw "Download failed for $Url"
    }
    if ((Get-FileHash -LiteralPath $partial).Hash -ne $Sha256) {
        throw "SHA-256 does not match for $Path"
    }
    Move-Item -LiteralPath $partial -Destination $Path -Force
}

$model = 'qwen2.5-0.5b-instruct-q4_k_m.gguf'
Get-VerifiedDownload -Path "models/$model" `
    -Url "https://huggingface.co/Qwen/Qwen2.5-0.5B-Instruct-GGUF/resolve/9217f5db79a29953eb74d5343926648285ec7e67/$model" `
    -Sha256 '74a4da8c9fdbcd15bd1f6d01d621410d31c6fc00986f5eb687824e7b93d7a9db'

if (!(Test-Path -LiteralPath 'models/llama.cpp/llama-server.exe')) {
    $zip = Join-Path $downloads 'llama-b13170-bin-win-cpu-x64.zip'
    Get-VerifiedDownload -Path $zip `
        -Url 'https://github.com/ggml-org/llama.cpp/releases/download/b13170/llama-b13170-bin-win-cpu-x64.zip' `
        -Sha256 'a4b0fa83f3cea21eec1239c8739ec1494fcfcbf3e5d5a6f62942146d0bf4e780'
    Expand-Archive -LiteralPath $zip -DestinationPath 'models/llama.cpp' -Force
}
& './models/llama.cpp/llama-server.exe' --version
if ($LASTEXITCODE -ne 0) { throw 'llama.cpp version check failed' }
