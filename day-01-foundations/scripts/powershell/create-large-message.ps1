$desc = "A" * 1000000
$json = @{
    fromAccount = "FR763000100011111111"
    toAccount = "FR763000100022222222"
    amount = 100.0
    currency = "EUR"
    type = 1
    description = $desc
    customerId = "CUST-LARGE-001"
} | ConvertTo-Json -Depth 10
Set-Content -Path "large-message.json" -Value $json
