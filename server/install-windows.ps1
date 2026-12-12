param(
    [ValidateSet('tts', 'full')]
    [string] $Mode
)

$ErrorActionPreference = 'Stop'
$project = Split-Path -Parent $PSScriptRoot
$models = Join-Path $project 'models'
$runtime = Join-Path $project '.run'
$downloads = Join-Path $runtime 'install'
$python = Join-Path $project '.venv\Scripts\python.exe'

function Invoke-Checked([string] $File, [string[]] $Arguments) {
    & $File @Arguments
    if ($LASTEXITCODE -ne 0) {
        throw "$File exited with code $LASTEXITCODE."
    }
}

function Get-Application([string] $Name) {
    (Get-Command $Name -CommandType Application -ErrorAction SilentlyContinue |
        Select-Object -First 1).Source
}

function Test-NvidiaCuda {
    $nvidiaSmi = Get-Application 'nvidia-smi.exe'
    if (-not $nvidiaSmi) {
        $nvidiaSmi = Join-Path $env:ProgramFiles 'NVIDIA Corporation\NVSMI\nvidia-smi.exe'
        if (-not (Test-Path -LiteralPath $nvidiaSmi -PathType Leaf)) { return $false }
    }

    try {
        $gpus = & $nvidiaSmi '--query-gpu=driver_version,compute_cap' '--format=csv,noheader,nounits' 2>$null
        if ($LASTEXITCODE -ne 0) { return $false }
    } catch {
        return $false
    }

    foreach ($gpu in $gpus) {
        if ($gpu -match '^\s*(\d+\.\d+),\s*(\d+\.\d+)\s*$' -and
            [version]$Matches[1] -ge [version]'572.61' -and
            [version]$Matches[2] -ge [version]'5.0') {
            return $true
        }
    }
    return $false
}

function Install-PyTorch([string] $Variant) {
    Write-Host "Installing PyTorch and Torchaudio ($Variant)"
    Invoke-Checked $python @('-m', 'pip', 'install', '--no-compile',
        '--index-url', "https://download.pytorch.org/whl/$Variant",
        "torch==2.8.0+$Variant", "torchaudio==2.8.0+$Variant")
}

function Install-ClonePyTorch {
    if (Test-NvidiaCuda) {
        try {
            Install-PyTorch 'cu128'
            # Run a kernel on the same default device as the XTTS worker.
            $cudaCheck = "import torch, torchaudio; torch.ones(1, device='cuda').add_(1); torch.cuda.synchronize(); print(torch.cuda.get_device_name())"
            Invoke-Checked $python @('-c', $cudaCheck)
            return
        } catch {
            Write-Warning "CUDA installation or validation failed. Installing CPU wheels. $($_.Exception.Message)"
        }
    }
    Install-PyTorch 'cpu'
}

function Test-ModelFiles([string] $Directory, [string[]] $Names) {
    foreach ($name in $Names) {
        $path = Join-Path $Directory $name
        if (-not (Test-Path -LiteralPath $path -PathType Leaf)) { return $false }
        if ((Get-Item -LiteralPath $path).Length -eq 0) { return $false }
    }
    return $true
}

function Get-Sha256([string] $Path) {
    $stream = [IO.File]::OpenRead($Path)
    $hash = [Security.Cryptography.SHA256]::Create()
    try {
        [BitConverter]::ToString($hash.ComputeHash($stream)).Replace('-', '')
    } finally {
        $hash.Dispose()
        $stream.Dispose()
    }
}

function Get-Download([string[]] $Urls, [string] $Path, [string] $Sha256) {
    if ((Test-ModelFiles (Split-Path -Parent $Path) @((Split-Path -Leaf $Path))) -and
        (-not $Sha256 -or (Get-Sha256 $Path) -eq $Sha256)) {
        return
    }
    $partial = "$Path.part"
    foreach ($url in $Urls) {
        Write-Host "Downloading $(Split-Path -Leaf $Path)"
        & curl.exe --fail --location --retry 2 --connect-timeout 15 --output $partial $url
        if ($LASTEXITCODE -ne 0) { continue }
        if ($Sha256 -and (Get-Sha256 $partial) -ne $Sha256) {
            Write-Warning "Checksum mismatch from $url"
            continue
        }
        Move-Item -LiteralPath $partial -Destination $Path -Force
        return
    }
    throw "Download failed for $Path. Run the installer again to retry."
}

function Get-HuggingFaceFile([string] $Resource, [string] $Path, [string] $Sha256) {
    Get-Download @("https://huggingface.co/$Resource", "https://hf-mirror.com/$Resource") $Path $Sha256
}

function Install-SherpaModel([string] $Name, [string[]] $Required) {
    $directory = Join-Path $models $Name
    if (Test-ModelFiles $directory $Required) { return }
    $archive = Join-Path $downloads "$Name.tar.bz2"
    Get-Download @("https://github.com/k2-fsa/sherpa-onnx/releases/download/tts-models/$Name.tar.bz2") $archive
    Invoke-Checked 'tar.exe' @('-xf', $archive, '-C', $models)
    if (-not (Test-ModelFiles $directory $Required)) { throw "Incomplete model: $Name" }
}

function Test-Ffmpeg([string] $Executable) {
    if (-not $Executable -or -not (Test-Path -LiteralPath $Executable -PathType Leaf)) {
        return $false
    }
    $encoders = & $Executable -hide_banner -encoders 2>$null
    return $LASTEXITCODE -eq 0 -and [bool]($encoders -match '\blibmp3lame\b')
}

if (-not $Mode) {
    Write-Host '1. Text reading only'
    Write-Host '2. Text reading + voice cloning + WAV/MP3 export'
    $choice = Read-Host 'Enter 1 or 2'
    switch ($choice) {
        '1' { $Mode = 'tts' }
        '2' { $Mode = 'full' }
        default { Write-Error 'Choose 1 or 2, or pass tts or full.'; exit 1 }
    }
}

try {
    Set-Location -LiteralPath $project
    $node = Get-Application 'node.exe'
    $yarn = Get-Application 'yarn.cmd'
    $npx = Get-Application 'npx.cmd'
    if (-not $node -or (-not $yarn -and -not $npx)) {
        throw 'Install a Vite 8 compatible Node.js release with npm and reopen this script.'
    }
    if (-not (Test-Path -LiteralPath $python)) {
        $launcher = Get-Application 'py.exe'
        if ($launcher) {
            Invoke-Checked $launcher @('-3.12', '-m', 'venv', '.venv')
        } else {
            $systemPython = Get-Application 'python.exe'
            if (-not $systemPython) { throw 'Install Python 3.12 x64 and reopen this script.' }
            Invoke-Checked $systemPython @('-m', 'venv', '.venv')
        }
    }

    New-Item -ItemType Directory -Path $models, $downloads -Force | Out-Null
    $lock = [IO.File]::Open((Join-Path $downloads 'install.lock'), 'OpenOrCreate', 'ReadWrite', 'None')
    Invoke-Checked 'powershell.exe' @('-NoProfile', '-ExecutionPolicy', 'Bypass', '-File',
        (Join-Path $PSScriptRoot 'windows-service.ps1'), 'stop')

    Write-Host 'Installing JavaScript and Python dependencies'
    if ($yarn) {
        Invoke-Checked $yarn @('install', '--frozen-lockfile', '--non-interactive')
    } else {
        Invoke-Checked $npx @('--yes', 'yarn@1.22.22', 'install', '--frozen-lockfile', '--non-interactive')
    }
    $packages = @('piper-tts[zh]', 'pypinyin', 'cn2an', 'sherpa-onnx', 'transformers==4.57.6')
    if ($Mode -eq 'full') {
        Install-ClonePyTorch
        $packages += @('coqui-tts[zh]==0.28.0', 'six')
    }
    Invoke-Checked $python (@('-m', 'pip', 'install', '--no-compile') + $packages)

    Write-Host 'Preparing text reading models'
    foreach ($name in @('huayan', 'chaowen')) {
        foreach ($suffix in @('.onnx', '.onnx.json')) {
            $file = "zh_CN-$name-medium$suffix"
            Get-HuggingFaceFile "rhasspy/piper-voices/resolve/main/zh/zh_CN/$name/medium/$file" (Join-Path $models $file)
        }
    }
    foreach ($file in @('moss.onnx', 'moss.json')) {
        Get-HuggingFaceFile "OpenMOSS/moss-vits-onnx-model/resolve/715b76a/$file" (Join-Path $models $file)
    }
    Install-SherpaModel 'kokoro-multi-lang-v1_1' @('model.onnx','voices.bin','tokens.txt','lexicon-us-en.txt','lexicon-zh.txt')
    $vits = Join-Path $models 'sherpa-onnx-vits-zh-ll'
    New-Item -ItemType Directory -Path $vits -Force | Out-Null
    foreach ($file in @('model.onnx','tokens.txt','lexicon.txt','phone.fst','date.fst','number.fst')) {
        Get-HuggingFaceFile "csukuangfj/sherpa-onnx-vits-zh-ll/resolve/main/$file" (Join-Path $vits $file)
    }
    Install-SherpaModel 'vits-icefall-zh-aishell3' @('model.onnx','tokens.txt','lexicon.txt','phone.fst','date.fst','number.fst')

    $g2pw = Join-Path $models 'g2pW'
    if (-not (Test-ModelFiles $g2pw @('g2pw.onnx','config.py','POLYPHONIC_CHARS.txt','MONOPHONIC_CHARS.txt'))) {
        New-Item -ItemType Directory -Path $g2pw -Force | Out-Null
        $archive = Join-Path $downloads 'g2pw.tar.gz'
        Get-HuggingFaceFile 'datasets/rhasspy/piper-checkpoints/resolve/main/zh/zh_CN/_resources/g2pw.tar.gz' $archive
        Invoke-Checked 'tar.exe' @('-xf', $archive, '-C', $g2pw)
    }
    $env:HF_HUB_OFFLINE = '0'
    $tokenizer = @'
from transformers import BertTokenizer

try:
    BertTokenizer.from_pretrained('bert-base-chinese', local_files_only=True)
except OSError:
    BertTokenizer.from_pretrained('bert-base-chinese')
'@
    try {
        Invoke-Checked $python @('-c', $tokenizer)
    } catch {
        if ($env:HF_ENDPOINT) { throw }
        $env:HF_ENDPOINT = 'https://hf-mirror.com'
        Invoke-Checked $python @('-c', $tokenizer)
    }

    if ($Mode -eq 'full') {
        Write-Host 'Preparing XTTS-v2 and FFmpeg'
        $xtts = Join-Path $models 'xtts-v2'
        New-Item -ItemType Directory -Path $xtts -Force | Out-Null
        foreach ($file in @('config.json','vocab.json','model.pth')) {
            # Coqui rewrites the legacy checkpoint during its first successful load.
            if (Test-ModelFiles $xtts @($file)) { continue }
            $sha256 = if ($file -eq 'model.pth') { '6817f33ceb69480a4a665a91b61461f0aca6dd1397c0ba46ebffbe13c6f5fe80' }
            Get-HuggingFaceFile "coqui/XTTS-v2/resolve/v2.0.2/$file" (Join-Path $xtts $file) $sha256
        }
        $portable = Join-Path $runtime 'ffmpeg.exe'
        $systemFfmpeg = if ($env:FFMPEG_PATH) { $env:FFMPEG_PATH } else { Get-Application 'ffmpeg.exe' }
        if (-not (Test-Ffmpeg $portable) -and -not (Test-Ffmpeg $systemFfmpeg)) {
            $zip = Join-Path $downloads 'ffmpeg-release-essentials.zip'
            $checksum = "$zip.sha256"
            $baseUrl = 'https://www.gyan.dev/ffmpeg/builds/ffmpeg-release-essentials.zip'
            Get-Download @("$baseUrl.sha256") $checksum
            $expected = ((Get-Content -LiteralPath $checksum -Raw).Trim() -split '\s+')[0]
            if ($expected -notmatch '^[a-fA-F0-9]{64}$') { throw 'Invalid FFmpeg checksum.' }
            Get-Download @($baseUrl) $zip $expected
            $extracted = Join-Path $downloads 'ffmpeg'
            Expand-Archive -LiteralPath $zip -DestinationPath $extracted -Force
            $exe = Get-ChildItem -LiteralPath $extracted -Recurse -File -Filter 'ffmpeg.exe' | Select-Object -First 1
            if (-not $exe) { throw 'FFmpeg was absent from the archive.' }
            Copy-Item -LiteralPath $exe.FullName -Destination $portable -Force
            if (-not (Test-Ffmpeg $portable)) { throw 'FFmpeg does not provide MP3 encoding.' }
        }
    }
    Invoke-Checked $python @('-m', 'pip', 'check')
    Write-Host "Installation complete ($Mode). Run start.bat."
    exit 0
} catch {
    [Console]::Error.WriteLine($_.Exception.Message)
    exit 1
} finally {
    if ($lock) { $lock.Dispose() }
}
