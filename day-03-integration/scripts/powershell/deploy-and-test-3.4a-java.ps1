# =============================================================================
# Lab 3.4a (Java): Metrics Dashboard - OpenShift S2I Binary Build + Test Script
# =============================================================================

param(
    [string]$Project = "msellamitn-dev"
)

$ErrorActionPreference = "Continue"

$script:Pass = 0
$script:Fail = 0
$script:Skip = 0

$AppName = "ebanking-metrics-java"
$RouteName = "ebanking-metrics-java-secure"
$BuilderImage = "java:openjdk-17-ubi8"

function Write-Header($msg) {
    Write-Host "";
    Write-Host "===============================================" -ForegroundColor Blue
    Write-Host "  $msg" -ForegroundColor Blue
    Write-Host "===============================================" -ForegroundColor Blue
}

function Write-Step($msg) { Write-Host "`n> $msg" -ForegroundColor Cyan }
function Write-Pass($msg) { Write-Host "  PASS: $msg" -ForegroundColor Green; $script:Pass++ }
function Write-Fail($msg) { Write-Host "  FAIL: $msg" -ForegroundColor Red; $script:Fail++ }
function Write-Info($msg) { Write-Host "  INFO: $msg" -ForegroundColor Yellow }

function Test-Endpoint($url) {
    try {
        $resp = Invoke-WebRequest -Uri $url -Method GET -UseBasicParsing -ErrorAction SilentlyContinue
        return $resp.StatusCode
    } catch {
        if ($_.Exception.Response) { return [int]$_.Exception.Response.StatusCode }
        return 0
    }
}

function Get-JsonResponse($url) {
    try {
        return Invoke-RestMethod -Uri $url -Method GET -ErrorAction Stop
    } catch { return $null }
}

function Get-RouteHost($routeName) {
    try {
        $result = cmd /c "oc get route $routeName -o jsonpath={.spec.host} 2>nul" 2>$null
        if ($LASTEXITCODE -ne 0) { return "" }
        return $result.Trim().Trim("'")
    } catch { return "" }
}

Write-Header "Lab 3.4a (Java) - Deploy & Test (OpenShift S2I Binary Build)"

Write-Step "Switching to project: $Project"
oc project $Project 2>$null | Out-Null
if ($LASTEXITCODE -ne 0) { Write-Fail "Cannot switch to project $Project"; exit 1 }
Write-Pass "Using project: $(oc project -q 2>$null)"

Write-Header "STEP 1: Build (S2I binary)"
Write-Step "Navigate to Java source directory"
$scriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$javaDir = Join-Path $scriptDir "..\..\module-08-observability\java"
Set-Location $javaDir
Write-Info "Build context: $(Get-Location)"

Write-Step "Create BuildConfig (if missing)"
$null = oc get buildconfig $AppName 2>$null
if ($LASTEXITCODE -ne 0) {
    oc new-build $BuilderImage --binary=true --name=$AppName 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Pass "BuildConfig created: $AppName" } else { Write-Fail "BuildConfig creation failed"; exit 1 }
} else {
    Write-Info "BuildConfig already exists"
}

Write-Step "Start build"
oc start-build $AppName --from-dir=. --follow
if ($LASTEXITCODE -eq 0) { Write-Pass "Build completed" } else { Write-Fail "Build failed"; exit 1 }

Write-Header "STEP 2: Deploy"
Write-Step "Create application (if missing)"
$null = oc get deployment $AppName 2>$null
if ($LASTEXITCODE -ne 0) {
    oc new-app $AppName 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Pass "Deployment created" } else { Write-Fail "Deployment creation failed"; exit 1 }
} else {
    Write-Info "Deployment already exists"
}

Write-Step "Set environment variables"
oc set env deployment/$AppName SERVER_PORT=8080 KAFKA_BOOTSTRAP_SERVERS=kafka-svc:9092 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Environment variables set" }

Write-Step "Scale deployment to 1 replica"
oc scale deployment/$AppName --replicas=1 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Deployment scaled to 1 replica" } else { Write-Fail "Failed to scale deployment"; exit 1 }

Write-Step "Create edge route (if missing)"
$null = oc get route $RouteName 2>$null
if ($LASTEXITCODE -ne 0) {
    oc create route edge $RouteName --service=$AppName --port=8080-tcp 2>$null | Out-Null
    if ($LASTEXITCODE -eq 0) { Write-Pass "Route created" }
} else {
    Write-Info "Route already exists"
}

Write-Step "Wait for deployment"
oc wait --for=condition=available deployment/$AppName --timeout=300s 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Deployment is available" } else { Write-Fail "Deployment not ready"; exit 1 }

$routeHost = Get-RouteHost $RouteName
if ([string]::IsNullOrWhiteSpace($routeHost)) { Write-Fail "Could not get route host"; exit 1 }
$baseUrl = "https://$routeHost"
Write-Info "API URL: $baseUrl"

Write-Header "STEP 3: Verify"
Write-Step "Check health endpoint"
$healthStatus = 0
for ($i = 1; $i -le 12; $i++) {
    $healthStatus = Test-Endpoint "$baseUrl/actuator/health"
    if ($healthStatus -eq 200) { break }
    Start-Sleep -Seconds 5
}
if ($healthStatus -eq 200) { Write-Pass "Health check OK (200)" } else { Write-Fail "Health check failed: $healthStatus" }

Write-Step "Check root endpoint"
$rootStatus = Test-Endpoint "$baseUrl/"
if ($rootStatus -eq 200) { Write-Pass "Root endpoint OK" } else { Write-Fail "Root endpoint returned $rootStatus" }

Write-Header "STEP 4: Test Metrics API"
Write-Step "GET /api/v1/metrics/cluster"
$r = Get-JsonResponse "$baseUrl/api/v1/metrics/cluster"
if ($null -ne $r -and $r.status -eq "HEALTHY") {
    Write-Pass "Cluster health: $($r.brokerCount) brokers"
} elseif ($null -ne $r) {
    Write-Info "Cluster status: $($r.status)"
} else {
    Write-Fail "Cluster health endpoint failed"
}

Write-Step "GET /api/v1/metrics/topics"
$r = Get-JsonResponse "$baseUrl/api/v1/metrics/topics"
if ($null -ne $r -and $r.count -ge 0) {
    Write-Pass "Topics: $($r.count) found"
} else {
    Write-Fail "Topics endpoint failed"
}

Write-Step "GET /api/v1/metrics/consumers"
$r = Get-JsonResponse "$baseUrl/api/v1/metrics/consumers"
if ($null -ne $r -and $r.count -ge 0) {
    Write-Pass "Consumer groups: $($r.count) found"
} else {
    Write-Fail "Consumer groups endpoint failed"
}

Write-Step "GET /actuator/prometheus"
$promStatus = Test-Endpoint "$baseUrl/actuator/prometheus"
if ($promStatus -eq 200) { Write-Pass "Prometheus metrics accessible" } else { Write-Info "Prometheus endpoint returned $promStatus" }

Write-Header "Summary"
Write-Info "PASS=$script:Pass FAIL=$script:Fail SKIP=$script:Skip"

if ($script:Fail -gt 0) { exit 1 }
