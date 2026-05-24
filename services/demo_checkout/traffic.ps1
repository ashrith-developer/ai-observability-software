param(
  [string]$BaseUrl = "http://localhost:8080",
  [int]$DelayMs = 350
)

while ($true) {
  try {
    Invoke-WebRequest -UseBasicParsing "$BaseUrl/checkout" | Out-Null
  } catch {
    Write-Host $_.Exception.Message
  }
  Start-Sleep -Milliseconds $DelayMs
}
