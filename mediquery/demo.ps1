param(
    [string]$BaseUrl = "http://localhost:5000",
    [string]$Email = "admin.demo@mediquery.com",
    [string]$Password = "DemoPass@123",
    [string]$Name = "Demo Admin",
    [string]$Role = "admin",
    [string]$Category = "clinical_guideline",
    [string]$Question = "Summarize the key clinical recommendations from the uploaded document.",
    [string]$PdfPath = ".\sample.pdf",
    [switch]$MockMode,
    [switch]$ShowWorkerLogs
)

$ErrorActionPreference = "Stop"

function Write-Step {
    param([string]$Message)
    Write-Host ""
    Write-Host "==> $Message" -ForegroundColor Cyan
}

function Read-JsonSafe {
    param([string]$Path)
    if (-not (Test-Path $Path)) {
        return @{}
    }
    try {
        $raw = Get-Content -Path $Path -Raw
        if ([string]::IsNullOrWhiteSpace($raw)) { return @{} }
        return $raw | ConvertFrom-Json -AsHashtable
    } catch {
        return @{}
    }
}

function Update-EnvFileMockMode {
    param([string]$EnvPath, [bool]$EnableMockMode)

    if (-not (Test-Path $EnvPath)) {
        throw "Missing .env file at '$EnvPath'. Create it first (copy from .env.example)."
    }

    $content = Get-Content -Path $EnvPath -Raw
    if ($content -match "(?m)^MOCK_MODE=") {
        $content = [regex]::Replace($content, "(?m)^MOCK_MODE=.*$", ("MOCK_MODE=" + ($EnableMockMode.ToString().ToLower())))
    } else {
        $content = "MOCK_MODE=" + ($EnableMockMode.ToString().ToLower()) + "`r`n" + $content
    }
    Set-Content -Path $EnvPath -Value $content -Encoding UTF8
}

function Upload-PdfMultipart {
    param(
        [string]$Uri,
        [hashtable]$Headers,
        [string]$FilePath,
        [string]$CategoryName
    )

    $boundary = [System.Guid]::NewGuid().ToString()
    $LF = "`r`n"

    $fileBytes = [System.IO.File]::ReadAllBytes($FilePath)
    $fileEnc = [System.Text.Encoding]::GetEncoding("iso-8859-1").GetString($fileBytes)
    $fileName = [System.IO.Path]::GetFileName($FilePath)

    $body = (
        "--$boundary$LF" +
        "Content-Disposition: form-data; name=`"category`"$LF$LF" +
        "$CategoryName$LF" +
        "--$boundary$LF" +
        "Content-Disposition: form-data; name=`"file`"; filename=`"$fileName`"$LF" +
        "Content-Type: application/pdf$LF$LF" +
        $fileEnc + $LF +
        "--$boundary--$LF"
    )

    return Invoke-RestMethod -Method POST `
        -Uri $Uri `
        -Headers $Headers `
        -ContentType "multipart/form-data; boundary=$boundary" `
        -Body $body
}

function Wait-ForHttpReady {
    param(
        [string]$Uri,
        [int]$MaxAttempts = 30,
        [int]$SleepSeconds = 2
    )

    for ($i = 1; $i -le $MaxAttempts; $i++) {
        try {
            $resp = Invoke-RestMethod -Method GET -Uri $Uri -TimeoutSec 10
            return $resp
        } catch {
            Write-Host "Waiting for service ($i/$MaxAttempts): $($_.Exception.Message)"
            Start-Sleep -Seconds $SleepSeconds
        }
    }

    throw "Service did not become ready in time: $Uri"
}

try {
    $scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
    Set-Location $scriptDir

    $envPath = Join-Path $scriptDir ".env"
    $envExamplePath = Join-Path $scriptDir ".env.example"

    Write-Step "Preparing environment file"
    if (-not (Test-Path $envPath)) {
        if (-not (Test-Path $envExamplePath)) {
            throw "Both .env and .env.example are missing. Cannot proceed."
        }
        Copy-Item -Path $envExamplePath -Destination $envPath
        Write-Host "Created .env from .env.example"
    }

    if ($MockMode.IsPresent) {
        Update-EnvFileMockMode -EnvPath $envPath -EnableMockMode $true
        Write-Host "Set MOCK_MODE=true in .env"
    } else {
        Write-Host "Keeping existing MOCK_MODE value from .env"
    }

    if (-not (Test-Path $PdfPath)) {
        throw "PDF file not found: $PdfPath"
    }

    Write-Step "Restarting Docker services"
    docker-compose down | Out-Null
    docker-compose up -d --build | Out-Null
    Write-Host "Services started."

    Write-Step "Health check"
    $health = Wait-ForHttpReady -Uri "$BaseUrl/health" -MaxAttempts 40 -SleepSeconds 2
    $health | ConvertTo-Json -Depth 8

    Write-Step "Mode check"
    $mode = Wait-ForHttpReady -Uri "$BaseUrl/api/system/mode" -MaxAttempts 20 -SleepSeconds 1
    $mode | ConvertTo-Json -Depth 8

    Write-Step "Register user (safe to rerun)"
    $registerBody = @{
        email = $Email
        password = $Password
        name = $Name
        role = $Role
    } | ConvertTo-Json

    try {
        $registerResp = Invoke-RestMethod -Method POST `
            -Uri "$BaseUrl/api/auth/register" `
            -ContentType "application/json" `
            -Body $registerBody
        Write-Host "Register success."
    } catch {
        Write-Host "Register skipped (likely already exists)."
    }

    Write-Step "Login"
    $loginBody = @{
        email = $Email
        password = $Password
    } | ConvertTo-Json

    $loginResp = Invoke-RestMethod -Method POST `
        -Uri "$BaseUrl/api/auth/login" `
        -ContentType "application/json" `
        -Body $loginBody

    $token = $loginResp.token
    $headers = @{ Authorization = "Bearer $token" }
    Write-Host "Login success."

    Write-Step "Upload PDF"
    $uploadResp = Upload-PdfMultipart `
        -Uri "$BaseUrl/api/documents/upload" `
        -Headers $headers `
        -FilePath $PdfPath `
        -CategoryName $Category
    $uploadResp | ConvertTo-Json -Depth 8

    Write-Step "List documents"
    $documents = Invoke-RestMethod -Method GET `
        -Uri "$BaseUrl/api/documents" `
        -Headers $headers
    $documents | ConvertTo-Json -Depth 8

    Write-Step "Run chat query"
    $queryBody = @{
        question = $Question
    } | ConvertTo-Json

    $queryResp = Invoke-RestMethod -Method POST `
        -Uri "$BaseUrl/api/chat/query" `
        -Headers $headers `
        -ContentType "application/json" `
        -Body $queryBody
    $queryResp | ConvertTo-Json -Depth 8

    Write-Step "List conversations"
    $conversations = Invoke-RestMethod -Method GET `
        -Uri "$BaseUrl/api/chat/conversations" `
        -Headers $headers
    $conversations | ConvertTo-Json -Depth 8

    if ($ShowWorkerLogs.IsPresent) {
        Write-Step "Streaming worker logs (Ctrl+C to stop)"
        docker-compose logs -f celery-worker
    } else {
        Write-Host ""
        Write-Host "Demo sequence completed." -ForegroundColor Green
        Write-Host "Use -ShowWorkerLogs if you want to tail celery logs."
    }
}
catch {
    Write-Host ""
    Write-Host "Demo failed: $($_.Exception.Message)" -ForegroundColor Red
    exit 1
}
