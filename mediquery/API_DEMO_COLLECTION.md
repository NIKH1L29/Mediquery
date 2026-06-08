# MediQuery AI API Demo (PowerShell)

Use this file during interviews to run a clean end-to-end demo from terminal.

## Demo Mode Toggle (Important)

- Live OpenAI mode: set `MOCK_MODE=false` in `.env`
- Mock interview mode (no OpenAI credits needed): set `MOCK_MODE=true` in `.env`

## 0) Start Services

```powershell
docker-compose up -d --build
```

## 1) Health Check

```powershell
Invoke-RestMethod -Method GET -Uri "http://localhost:5000/health"
```

Expected: status is `ok` and DB is connected.

## 1.1) Check Runtime Mode

```powershell
Invoke-RestMethod -Method GET -Uri "http://localhost:5000/api/system/mode"
```

Expected:
- `mode: "live"` when `MOCK_MODE=false`
- `mode: "mock"` when `MOCK_MODE=true`

## 2) Register an Admin User

```powershell
$registerBody = @{
  email = "admin.demo@mediquery.com"
  password = "DemoPass@123"
  name = "Demo Admin"
  role = "admin"
} | ConvertTo-Json

Invoke-RestMethod -Method POST `
  -Uri "http://localhost:5000/api/auth/register" `
  -ContentType "application/json" `
  -Body $registerBody
```

If user already exists, use login step below.

## 3) Login and Save JWT

```powershell
$loginBody = @{
  email = "admin.demo@mediquery.com"
  password = "DemoPass@123"
} | ConvertTo-Json

$loginResp = Invoke-RestMethod -Method POST `
  -Uri "http://localhost:5000/api/auth/login" `
  -ContentType "application/json" `
  -Body $loginBody

$token = $loginResp.token
$headers = @{ Authorization = "Bearer $token" }
$loginResp
```

## 4) Upload PDF (Admin Only)

Replace path with your sample PDF path (use a real text PDF, not an empty/scanned one).

```powershell
$pdfPath = "C:\Users\Nikhil N\Downloads\mediquery-ai\mediquery\sample.pdf"
$boundary = [System.Guid]::NewGuid().ToString()

$LF = "`r`n"
$fileBytes = [System.IO.File]::ReadAllBytes($pdfPath)
$fileEnc = [System.Text.Encoding]::GetEncoding("iso-8859-1").GetString($fileBytes)
$fileName = [System.IO.Path]::GetFileName($pdfPath)

$body = (
  "--$boundary$LF" +
  "Content-Disposition: form-data; name=`"category`"$LF$LF" +
  "clinical_guideline$LF" +
  "--$boundary$LF" +
  "Content-Disposition: form-data; name=`"file`"; filename=`"$fileName`"$LF" +
  "Content-Type: application/pdf$LF$LF" +
  $fileEnc + $LF +
  "--$boundary--$LF"
)

Invoke-RestMethod -Method POST `
  -Uri "http://localhost:5000/api/documents/upload" `
  -Headers $headers `
  -ContentType "multipart/form-data; boundary=$boundary" `
  -Body $body
```

Expected: message says ingestion started in background.

## 5) List Documents

```powershell
Invoke-RestMethod -Method GET `
  -Uri "http://localhost:5000/api/documents" `
  -Headers $headers
```

## 6) Ask a Question (RAG Query)

```powershell
$queryBody = @{
  question = "Summarize the key clinical recommendations from the uploaded document."
} | ConvertTo-Json

Invoke-RestMethod -Method POST `
  -Uri "http://localhost:5000/api/chat/query" `
  -Headers $headers `
  -ContentType "application/json" `
  -Body $queryBody
```

Point out these fields in response:
- `answer`
- `sources`
- `confidence`

## 7) List Conversations

```powershell
Invoke-RestMethod -Method GET `
  -Uri "http://localhost:5000/api/chat/conversations" `
  -Headers $headers
```

## 8) Optional: Show Worker Logs

```powershell
docker-compose logs -f celery-worker
```

Stop with `Ctrl + C`.

## 9) Stop Demo Environment

```powershell
docker-compose down
```

---

## Fast Speaking Script (While Running)

1. "I containerized the stack: API, Postgres+pgvector, Redis, and Celery worker."
2. "Health endpoint confirms service and DB readiness."
3. "I authenticate with JWT and role-based access (admin here for upload)."
4. "Upload immediately returns while ingestion runs async in Celery."
5. "Question answering uses retrieval over embedded chunks, then LLM generation."
6. "I return answer plus sources and confidence for traceability."
