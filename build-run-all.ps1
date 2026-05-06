param(
    [ValidateSet('Build', 'Run', 'BuildAndRun')]
    [string]$Mode = 'BuildAndRun'
)

$ErrorActionPreference = 'Stop'
$root = $PSScriptRoot

$readAcPath = Join-Path $root 'ReadAC'
$specAgentPath = Join-Path $root 'SpecAgent'
$uiAppPath = Join-Path $root 'UIApp'

function Invoke-Step {
    param(
        [Parameter(Mandatory = $true)][string]$Name,
        [Parameter(Mandatory = $true)][scriptblock]$Action
    )

    Write-Host "`n=== $Name ===" -ForegroundColor Cyan
    & $Action
}

function Build-All {
    Invoke-Step -Name 'ReadAC: Install Python dependencies' -Action {
        Push-Location $readAcPath
        try {
            python -m pip install -r requirements.txt
        }
        finally {
            Pop-Location
        }
    }

    Invoke-Step -Name 'SpecAgent: Install Python dependencies' -Action {
        Push-Location $specAgentPath
        try {
            python -m pip install -r requirements.txt
        }
        finally {
            Pop-Location
        }
    }

    Invoke-Step -Name 'UIApp: Install Node dependencies and build' -Action {
        Push-Location $uiAppPath
        try {
            npm install
            npm run build
        }
        finally {
            Pop-Location
        }
    }

    Write-Host "`nBuild steps finished successfully." -ForegroundColor Green
}

function Start-AppInNewTerminal {
    param(
        [Parameter(Mandatory = $true)][string]$WorkingDirectory,
        [Parameter(Mandatory = $true)][string]$Command,
        [Parameter(Mandatory = $true)][string]$Title
    )

    $commandToRun = "`$Host.UI.RawUI.WindowTitle = '$Title'; Set-Location -LiteralPath '$WorkingDirectory'; $Command"

    Start-Process -FilePath 'pwsh' -ArgumentList @('-NoExit', '-Command', $commandToRun) | Out-Null
}

function Run-All {
    Invoke-Step -Name 'Starting ReadAC API' -Action {
        Start-AppInNewTerminal -WorkingDirectory $readAcPath -Command 'python src\api.py' -Title 'ReadAC API'
    }

    Invoke-Step -Name 'Starting SpecAgent API' -Action {
        Start-AppInNewTerminal -WorkingDirectory $specAgentPath -Command 'python run.py' -Title 'SpecAgent API'
    }

    Invoke-Step -Name 'Starting UIApp (Vite dev server)' -Action {
        Start-AppInNewTerminal -WorkingDirectory $uiAppPath -Command 'npm run dev -- --host=0.0.0.0 --port=5173' -Title 'UIApp Dev Server'
    }

    Write-Host "`nAll run commands were started in new terminal windows." -ForegroundColor Green
    Write-Host 'UIApp: http://localhost:5173/'
    Write-Host 'SpecAgent: http://localhost:8000/docs'
    Write-Host 'ReadAC: http://127.0.0.1:5000/api/health'
}

switch ($Mode) {
    'Build' {
        Build-All
    }
    'Run' {
        Run-All
    }
    'BuildAndRun' {
        Build-All
        Run-All
    }
}
