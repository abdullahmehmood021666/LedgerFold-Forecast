# Keep workspace tooling caches on the project's volume for this PowerShell session.
$workspaceCache = Join-Path $PSScriptRoot 'cache'
$workspaceTemp = Join-Path $workspaceCache 'tmp'
$workspaceHuggingFace = Join-Path $workspaceCache 'huggingface'
New-Item -ItemType Directory -Path $workspaceCache,$workspaceTemp,$workspaceHuggingFace -Force | Out-Null
$env:TEMP = $workspaceTemp
$env:TMP = $workspaceTemp
$env:TMPDIR = $workspaceTemp
$env:XDG_CACHE_HOME = $workspaceCache
$env:PIP_CACHE_DIR = Join-Path $workspaceCache 'pip'
$env:HF_HOME = $workspaceHuggingFace
$env:HF_HUB_CACHE = Join-Path $workspaceHuggingFace 'hub'
$env:HUGGINGFACE_HUB_CACHE = $env:HF_HUB_CACHE
$env:HF_XET_CACHE = Join-Path $workspaceHuggingFace 'xet'
$env:TORCH_HOME = Join-Path $workspaceCache 'torch'
$env:PYTHONPYCACHEPREFIX = Join-Path $workspaceCache 'pycache'
