#requires -Version 5.1
# =============================================================================
# Lab 3.4b (.NET): Full Observability Stack - Automated Deployment & Test
# =============================================================================

param(
  [Parameter(Mandatory=$true)]
  [string]$Token,

  [Parameter(Mandatory=$true)]
  [string]$Server,

  [Parameter(Mandatory=$false)]
  [string]$Project = "msellamitn-dev",

  [Parameter(Mandatory=$false)]
  [string]$MetricsProjectDir,

  [Parameter(Mandatory=$false)]
  [string]$TempoEndpoint,

  [Parameter(Mandatory=$false)]
  [switch]$SkipTests
)

# Configuration
$MetricsAppName = "ebanking-metrics-dotnet"
$MetricsRouteName = "ebanking-metrics-dotnet-secure"
$PrometheusName = "prometheus"
$GrafanaName = "grafana"
$TempoName = "tempo"
$BuilderImage = "dotnet:8.0-ubi8"

# Counters
$Passed = 0
$Failed = 0

# Functions
function Write-Header {
  param([string]$Title)
  Write-Host ""
  Write-Host "===============================================" -ForegroundColor Cyan
  Write-Host "  $Title" -ForegroundColor Cyan
  Write-Host "===============================================" -ForegroundColor Cyan
}

function Write-Step { Write-Host "> $1" -ForegroundColor Blue }
function Write-Pass { Write-Host "  PASS: $1" -ForegroundColor Green; $script:Passed++ }
function Write-Fail { Write-Host "  FAIL: $1" -ForegroundColor Red; $script:Failed++ }
function Write-Info { Write-Host "  INFO: $1" -ForegroundColor Yellow }

function Test-Endpoint {
  param([string]$Url)
  try {
    $resp = Invoke-WebRequest -Uri $Url -UseBasicParsing -SkipCertificateCheck -ErrorAction Stop
    return $resp.StatusCode
  } catch {
    return 0
  }
}

function Get-JsonResponse {
  param([string]$Url)
  try {
    return Invoke-RestMethod -Uri $Url -SkipCertificateCheck -ErrorAction Stop
  } catch {
    return $null
  }
}

function Get-RouteHost {
  param([string]$RouteName)
  return (oc get route $RouteName -o jsonpath='{.spec.host}' 2>$null)
}

# Login
Write-Header "OpenShift Login"
Write-Step "Logging in to OpenShift"
oc login --token=$Token --server=$Server
if ($LASTEXITCODE -eq 0) { Write-Pass "Logged in" } else { Write-Fail "Login failed"; exit 1 }

# Project
Write-Step "Switching to project: $Project"
$null = oc project $Project 2>$null
if ($LASTEXITCODE -eq 0) { Write-Pass "Using project: $Project" } else { Write-Fail "Cannot switch to project"; exit 1 }

# STEP 1: Deploy .NET Metrics App
Write-Header "STEP 1: Deploy .NET Metrics Application"
Write-Step "Navigate to .NET source directory"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Definition
$DotNetDir = Join-Path $ScriptDir "..\..\module-08-observability\dotnet"
if (!(Test-Path $DotNetDir)) {
  Write-Fail ".NET directory not found: $DotNetDir"
  exit 1
}
Set-Location $DotNetDir
Write-Info "Build context: $(Get-Location)"

# Locate existing metrics app project (no code generation)
$ProjectDir = $null
if ($MetricsProjectDir) {
  if (Test-Path $MetricsProjectDir) {
    $ProjectDir = $MetricsProjectDir
  } else {
    Write-Fail "Provided MetricsProjectDir not found: $MetricsProjectDir"
    exit 1
  }
} else {
  $csproj = Get-ChildItem -Path $DotNetDir -Filter "*.csproj" -Recurse | Select-Object -First 1
  if ($csproj) { $ProjectDir = $csproj.Directory.FullName }
}

if (-not $ProjectDir) {
  Write-Fail "No .csproj found under $DotNetDir. Provide -MetricsProjectDir to override."
  exit 1
}

Write-Info "Using project: $ProjectDir"
Set-Location $ProjectDir

Write-Step "Build .NET application"
dotnet publish -c Release -o ./publish
if ($LASTEXITCODE -eq 0) { Write-Pass "Build completed" } else { Write-Fail "Build failed"; exit 1 }

Write-Step "Deploy to OpenShift"
# Create build config if not exists
$null = oc get buildconfig $MetricsAppName 2>$null
if ($LASTEXITCODE -ne 0) {
  oc new-build $MetricsAppName --image-stream=$BuilderImage --binary --strategy=source 2>$null | Out-Null
  Write-Info "BuildConfig created"
} else {
  Write-Info "BuildConfig already exists"
}

# Start build
oc start-build $MetricsAppName --from-dir=./publish --follow 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Build completed" } else { Write-Fail "Build failed"; exit 1 }

# Create deployment
$null = oc get deployment $MetricsAppName 2>$null
if ($LASTEXITCODE -ne 0) {
  oc new-app $MetricsAppName 2>$null | Out-Null
  Write-Info "Deployment created"
} else {
  Write-Info "Deployment already exists"
}

# Set environment variables
$envList = @("ASPNETCORE_ENVIRONMENT=Production")
if ($TempoEndpoint) {
  $envList += "OTEL_EXPORTER_OTLP_ENDPOINT=$TempoEndpoint"
}
oc set env deployment/$MetricsAppName $envList 2>$null | Out-Null
Write-Pass "Environment variables set"

# Scale deployment
oc scale deployment/$MetricsAppName --replicas=1 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Deployment scaled to 1 replica" } else { Write-Fail "Failed to scale deployment"; exit 1 }

# Create route
$null = oc get route $MetricsRouteName 2>$null
if ($LASTEXITCODE -ne 0) {
  oc create route edge $MetricsRouteName --service=$MetricsAppName --port=8080-tcp 2>$null | Out-Null
  Write-Pass "Route created"
} else {
  Write-Info "Route already exists"
}

# Wait for deployment
Write-Step "Wait for .NET app to be ready"
$Ready = $false
for ($i=0; $i -lt 12; $i++) {
  $status = oc get deployment $MetricsAppName -o jsonpath='{.status.readyReplicas}' 2>$null
  if ($status -eq "1") { $Ready = $true; break }
  Start-Sleep 10
}
if ($Ready) { Write-Pass ".NET app is ready" } else { Write-Fail ".NET app not ready after 2 minutes"; exit 1 }

# STEP 2: Deploy Observability Stack
Write-Header "STEP 2: Deploy Observability Stack (Prometheus + Grafana + Jaeger)"

# Deploy Prometheus
Write-Step "Deploy Prometheus"
oc apply -f "$ScriptDir\..\..\module-08-observability\manifests\openshift\sandbox\01-prometheus.yaml" 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Prometheus deployed" } else { Write-Fail "Prometheus deployment failed" }

# Deploy Grafana
Write-Step "Deploy Grafana"
oc apply -f "$ScriptDir\..\..\module-08-observability\manifests\openshift\sandbox\02-grafana.yaml" 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Grafana deployed" } else { Write-Fail "Grafana deployment failed" }

# Deploy Grafana dashboard provisioning
Write-Step "Configure Grafana dashboards"
oc apply -f "$ScriptDir\..\..\module-08-observability\manifests\openshift\sandbox\04-grafana-dashboard-provisioning.yaml" 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Grafana dashboards configured" } else { Write-Fail "Grafana dashboard configuration failed" }

# Deploy Tempo
Write-Step "Deploy Tempo"
oc apply -f "$ScriptDir\..\..\module-08-observability\manifests\openshift\sandbox\05-tempo.yaml" 2>$null | Out-Null
if ($LASTEXITCODE -eq 0) { Write-Pass "Tempo deployed" } else { Write-Fail "Tempo deployment failed" }

# Wait for stack to be ready
Write-Step "Wait for observability stack to be ready"
foreach ($component in @("prometheus", "grafana", "tempo")) {
  $Ready = $false
  for ($i=0; $i -lt 12; $i++) {
    $status = oc get deployment $component -o jsonpath='{.status.readyReplicas}' 2>$null
    if ($status -eq "1") { $Ready = $true; break }
    Start-Sleep 10
  }
  if ($Ready) { Write-Pass "$component is ready" } else { Write-Fail "$component not ready after 2 minutes" }
}

# STEP 3: Testing
if (-not $SkipTests) {
  Write-Header "STEP 3: End-to-End Testing"

  # Get routes
  $MetricsRoute = Get-RouteHost $MetricsRouteName
  $PrometheusRoute = Get-RouteHost $PrometheusName
  $GrafanaRoute = Get-RouteHost $GrafanaName
  $TempoRoute = Get-RouteHost $TempoName

  $TotalTests = 8

  # Test 1: .NET App Health
  Write-Step "Test 1/$TotalTests : .NET App Health Endpoint"
  $status = Test-Endpoint "https://$MetricsRoute/api/v1/health"
  if ($status -eq 200) { Write-Pass "Health endpoint accessible" } else { Write-Fail "Health endpoint failed (code: $status)" }

  # Test 2: .NET App Metrics
  Write-Step "Test 2/$TotalTests : .NET App Metrics Endpoint"
  $status = Test-Endpoint "https://$MetricsRoute/metrics"
  if ($status -eq 200) { Write-Pass "Metrics endpoint accessible" } else { Write-Fail "Metrics endpoint failed (code: $status)" }

  # Test 3: Prometheus UI
  Write-Step "Test 3/$TotalTests : Prometheus UI"
  $status = Test-Endpoint "https://$PrometheusRoute"
  if ($status -eq 200) { Write-Pass "Prometheus UI accessible" } else { Write-Fail "Prometheus UI failed (code: $status)" }

  # Test 4: Prometheus Targets
  Write-Step "Test 4/$TotalTests : Prometheus Targets"
  $response = Get-JsonResponse "https://$PrometheusRoute/api/v1/targets"
  if ($null -ne $response) { Write-Pass "Prometheus targets API accessible" } else { Write-Fail "Prometheus targets API failed" }

  # Test 5: Grafana UI
  Write-Step "Test 5/$TotalTests : Grafana UI"
  $status = Test-Endpoint "https://$GrafanaRoute"
  if ($status -eq 200) { Write-Pass "Grafana UI accessible" } else { Write-Fail "Grafana UI failed (code: $status)" }

  # Test 6: Grafana Datasource
  Write-Step "Test 6/$TotalTests : Grafana Datasource"
  $status = Test-Endpoint "https://$GrafanaRoute/api/datasources"
  if ($status -eq 200) { Write-Pass "Grafana datasource API accessible" } else { Write-Fail "Grafana datasource API failed (code: $status)" }

  # Test 7: Tempo UI
  Write-Step "Test 7/$TotalTests : Tempo UI"
  $status = Test-Endpoint "https://$TempoRoute"
  if ($status -eq 200) { Write-Pass "Tempo UI accessible" } else { Write-Fail "Tempo UI failed (code: $status)" }

  # Test 8: Metrics in Prometheus
  Write-Step "Test 8/$TotalTests : .NET Metrics in Prometheus"
  $response = Get-JsonResponse "https://$PrometheusRoute/api/v1/query?query=up{job=`"ebanking-metrics-dotnet`"}"
  if (($null -ne $response) -and ($response -match "result")) { Write-Pass ".NET metrics found in Prometheus" } else { Write-Fail ".NET metrics not found in Prometheus" }

  # Results Summary
  Write-Header "DEPLOYMENT & TEST RESULTS"
  Write-Host "---- RESULTS ----"
  Write-Host "Passed: $Passed/$TotalTests"
  Write-Host "Failed: $Failed/$TotalTests"
  Write-Host ".NET Metrics:  https://$MetricsRoute"
  Write-Host "Prometheus:    https://$PrometheusRoute"
  Write-Host "Grafana:       https://$GrafanaRoute"
  Write-Host "Tempo:        https://$TempoRoute"

  if ($Failed -eq 0) {
    Write-Host "All tests passed!" -ForegroundColor Green
  } else {
    Write-Host "Some tests failed. Check the logs above for details." -ForegroundColor Yellow
  }

  Write-Host "Next steps:" -ForegroundColor Cyan
  Write-Host "1. Open Grafana and explore the Kafka dashboard"
  Write-Host "2. Check Prometheus targets to ensure all scrapes are successful"
  Write-Host "3. Generate some traffic to see metrics in real-time"
  Write-Host "4. Explore tracing in Tempo (if enabled in the application)"
} else {
  Write-Host "Tests skipped" -ForegroundColor Yellow
}

Write-Host ""
