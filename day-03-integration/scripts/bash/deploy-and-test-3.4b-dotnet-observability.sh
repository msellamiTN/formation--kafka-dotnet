#!/bin/bash
# =============================================================================
# Lab 3.4b (.NET): Full Observability Stack - Automated Deployment & Test
# =============================================================================

set -uo pipefail

# Configuration
PROJECT="${PROJECT:-msellamitn-dev}"
METRICS_APP_NAME="ebanking-metrics-dotnet"
METRICS_ROUTE_NAME="ebanking-metrics-dotnet-secure"
PROMETHEUS_NAME="prometheus"
GRAFANA_NAME="grafana"
JAEGER_NAME="jaeger"
BUILDER_IMAGE="dotnet:8.0-ubi8"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# Counters
PASS=0
FAIL=0
SKIP=0

# Functions
write_header() {
    echo -e "\n${CYAN}===============================================${NC}"
    echo -e "${CYAN}  $1${NC}"
    echo -e "${CYAN}===============================================${NC}"
}

write_step() { echo -e "\n${BLUE}> $1${NC}"; }
write_pass() { echo -e "${GREEN}  PASS: $1${NC}"; ((PASS++)); }
write_fail() { echo -e "${RED}  FAIL: $1${NC}"; ((FAIL++)); }
write_info() { echo -e "${YELLOW}  INFO: $1${NC}"; }

test_endpoint() {
    local url="$1"
    local status
    status=$(curl -s -o /dev/null -w "%{http_code}" "$url" 2>/dev/null || echo "000")
    echo "$status"
}

get_json_response() {
    local url="$1"
    curl -s -f "$url" 2>/dev/null || echo "null"
}

get_route_host() {
    local route_name="$1"
    oc get route "$route_name" -o jsonpath='{.spec.host}' 2>/dev/null || echo ""
}

# Main
write_header "Lab 3.4b (.NET) - Full Observability Stack Deployment & Test"

# Project setup
write_step "Switching to project: $PROJECT"
CURRENT_PROJECT=$(oc project -q 2>/dev/null || echo "")
if [[ "$CURRENT_PROJECT" != "$PROJECT" ]]; then
    oc project "$PROJECT" &>/dev/null || true
fi
write_pass "Using project: $(oc project -q)"

# STEP 1: Deploy .NET Metrics App
write_header "STEP 1: Deploy .NET Metrics Application"
write_step "Navigate to .NET source directory"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DOTNET_ROOT="$SCRIPT_DIR/../../module-08-observability/dotnet"
if [[ ! -d "$DOTNET_ROOT" ]]; then
    write_fail ".NET directory not found: $DOTNET_ROOT"
    exit 1
fi
cd "$DOTNET_ROOT"
write_info "Build context: $(pwd)"

# Require dotnet CLI and existing project (no code generation here)
if ! command -v dotnet &> /dev/null; then
    write_fail ".NET SDK (dotnet CLI) not found in PATH. Please install or use PowerShell script that runs on Windows.";
    exit 1
fi

# Locate existing metrics app project
if [[ -n "$METRICS_APP_DIR" ]]; then
    PROJECT_DIR="$METRICS_APP_DIR"
else
    PROJECT_DIR=$(find "$DOTNET_ROOT" -maxdepth 2 -name "*.csproj" -print | head -n 1)
fi

if [[ -z "$PROJECT_DIR" ]]; then
    write_fail "No .csproj found under $DOTNET_ROOT. Please provide METRICS_APP_DIR pointing to your .NET project."
    exit 1
fi

PROJECT_DIR=$(dirname "$PROJECT_DIR")
cd "$PROJECT_DIR"
write_info "Using project: $PROJECT_DIR"

write_step "Build .NET application"
dotnet publish -c Release -o ./publish
if [[ $? -eq 0 ]]; then
    write_pass "Build completed"
else
    write_fail "Build failed"
    exit 1
fi

write_step "Deploy to OpenShift"
# Create build config if not exists
if ! oc get buildconfig "$METRICS_APP_NAME" &>/dev/null; then
    oc new-build "$METRICS_APP_NAME" --image-stream="$BUILDER_IMAGE" --binary --strategy=source &>/dev/null
    write_info "BuildConfig created"
else
    write_info "BuildConfig already exists"
fi

# Start build
oc start-build "$METRICS_APP_NAME" --from-dir=./publish --follow &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Build completed"
else
    write_fail "Build failed"
    exit 1
fi

# Create deployment
if ! oc get deployment "$METRICS_APP_NAME" &>/dev/null; then
    oc new-app "$METRICS_APP_NAME" &>/dev/null
    write_info "Deployment created"
else
    write_info "Deployment already exists"
fi

# Set environment variables
oc set env deployment/"$METRICS_APP_NAME" ASPNETCORE_ENVIRONMENT=Production &>/dev/null
write_pass "Environment variables set"

# Scale deployment
oc scale deployment/"$METRICS_APP_NAME" --replicas=1 &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Deployment scaled to 1 replica"
else
    write_fail "Failed to scale deployment"
    exit 1
fi

# Create route
if ! oc get route "$METRICS_ROUTE_NAME" &>/dev/null; then
    oc create route edge "$METRICS_ROUTE_NAME" --service="$METRICS_APP_NAME" --port=8080-tcp &>/dev/null
    write_pass "Route created"
else
    write_info "Route already exists"
fi

# Wait for deployment
write_step "Wait for .NET app to be ready"
READY=false
for i in {1..12}; do
    status=$(oc get deployment "$METRICS_APP_NAME" -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo "0")
    if [[ "$status" == "1" ]]; then
        READY=true
        break
    fi
    sleep 10
done

if [[ "$READY" == true ]]; then
    write_pass ".NET app is ready"
else
    write_fail ".NET app not ready after 2 minutes"
    exit 1
fi

# STEP 2: Deploy Observability Stack
write_header "STEP 2: Deploy Observability Stack (Prometheus + Grafana + Jaeger)"

# Deploy Prometheus
write_step "Deploy Prometheus"
oc apply -f "$SCRIPT_DIR/../../module-08-observability/manifests/openshift/sandbox/01-prometheus.yaml" &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Prometheus deployed"
else
    write_fail "Prometheus deployment failed"
fi

# Deploy Grafana
write_step "Deploy Grafana"
oc apply -f "$SCRIPT_DIR/../../module-08-observability/manifests/openshift/sandbox/02-grafana.yaml" &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Grafana deployed"
else
    write_fail "Grafana deployment failed"
fi

# Deploy Grafana dashboard provisioning
write_step "Configure Grafana dashboards"
oc apply -f "$SCRIPT_DIR/../../module-08-observability/manifests/openshift/sandbox/04-grafana-dashboard-provisioning.yaml" &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Grafana dashboards configured"
else
    write_fail "Grafana dashboard configuration failed"
fi

# Deploy Jaeger
write_step "Deploy Jaeger"
oc apply -f "$SCRIPT_DIR/../../module-08-observability/manifests/openshift/sandbox/05-jaeger.yaml" &>/dev/null
if [[ $? -eq 0 ]]; then
    write_pass "Jaeger deployed"
else
    write_fail "Jaeger deployment failed"
fi

# Wait for stack to be ready
write_step "Wait for observability stack to be ready"
for component in prometheus grafana jaeger; do
    READY=false
    for i in {1..12}; do
        status=$(oc get deployment "$component" -o jsonpath='{.status.readyReplicas}' 2>/dev/null || echo "0")
        if [[ "$status" == "1" ]]; then
            READY=true
            break
        fi
        sleep 10
    done
    
    if [[ "$READY" == true ]]; then
        write_pass "$component is ready"
    else
        write_fail "$component not ready after 2 minutes"
    fi
done

# STEP 3: Testing
write_header "STEP 3: End-to-End Testing"

# Get routes
METRICS_ROUTE=$(get_route_host "$METRICS_ROUTE_NAME")
PROMETHEUS_ROUTE=$(get_route_host "$PROMETHEUS_NAME")
GRAFANA_ROUTE=$(get_route_host "$GRAFANA_NAME")
JAEGER_ROUTE=$(get_route_host "$JAEGER_NAME")

TOTAL_TESTS=8

# Test 1: .NET App Health
write_step "Test 1/$TOTAL_TESTS: .NET App Health Endpoint"
status=$(test_endpoint "https://$METRICS_ROUTE/api/v1/health")
if [[ "$status" == "200" ]]; then
    write_pass "Health endpoint accessible"
else
    write_fail "Health endpoint failed (code: $status)"
fi

# Test 2: .NET App Metrics
write_step "Test 2/$TOTAL_TESTS: .NET App Metrics Endpoint"
status=$(test_endpoint "https://$METRICS_ROUTE/metrics")
if [[ "$status" == "200" ]]; then
    write_pass "Metrics endpoint accessible"
else
    write_fail "Metrics endpoint failed (code: $status)"
fi

# Test 3: Prometheus UI
write_step "Test 3/$TOTAL_TESTS: Prometheus UI"
status=$(test_endpoint "https://$PROMETHEUS_ROUTE")
if [[ "$status" == "200" ]]; then
    write_pass "Prometheus UI accessible"
else
    write_fail "Prometheus UI failed (code: $status)"
fi

# Test 4: Prometheus Targets
write_step "Test 4/$TOTAL_TESTS: Prometheus Targets"
response=$(get_json_response "https://$PROMETHEUS_ROUTE/api/v1/targets")
if [[ "$response" != "null" ]]; then
    write_pass "Prometheus targets API accessible"
else
    write_fail "Prometheus targets API failed"
fi

# Test 5: Grafana UI
write_step "Test 5/$TOTAL_TESTS: Grafana UI"
status=$(test_endpoint "https://$GRAFANA_ROUTE")
if [[ "$status" == "200" ]]; then
    write_pass "Grafana UI accessible"
else
    write_fail "Grafana UI failed (code: $status)"
fi

# Test 6: Grafana Datasource
write_step "Test 6/$TOTAL_TESTS: Grafana Datasource"
status=$(test_endpoint "https://$GRAFANA_ROUTE/api/datasources")
if [[ "$status" == "200" ]]; then
    write_pass "Grafana datasource API accessible"
else
    write_fail "Grafana datasource API failed (code: $status)"
fi

# Test 7: Jaeger UI
write_step "Test 7/$TOTAL_TESTS: Jaeger UI"
status=$(test_endpoint "https://$JAEGER_ROUTE")
if [[ "$status" == "200" ]]; then
    write_pass "Jaeger UI accessible"
else
    write_fail "Jaeger UI failed (code: $status)"
fi

# Test 8: Metrics in Prometheus
write_step "Test 8/$TOTAL_TESTS: .NET Metrics in Prometheus"
response=$(get_json_response "https://$PROMETHEUS_ROUTE/api/v1/query?query=up{job=\"ebanking-metrics-dotnet\"}")
if [[ "$response" != "null" ]] && [[ "$response" == *"result"* ]]; then
    write_pass ".NET metrics found in Prometheus"
else
    write_fail ".NET metrics not found in Prometheus"
fi

# Results Summary
write_header "DEPLOYMENT & TEST RESULTS"
echo -e "${CYAN}╔══════════════════════════════════════════════════════════════╗${NC}"
echo -e "${CYAN}║  Lab 3.4b (.NET) - Full Observability Stack                 ║${NC}"
echo -e "${CYAN}╠══════════════════════════════════════════════════════════════╣${NC}"
echo -e "${CYAN}║  Passed: $PASS/$TOTAL_TESTS                                            ║${NC}"
echo -e "${CYAN}║  Failed: $FAIL/$TOTAL_TESTS                                            ║${NC}"
echo -e "${CYAN}╠══════════════════════════════════════════════════════════════╣${NC}"
echo -e "${CYAN}║  🌐 .NET Metrics:  https://$METRICS_ROUTE${NC}"
echo -e "${CYAN}║  📊 Prometheus:    https://$PROMETHEUS_ROUTE${NC}"
echo -e "${CYAN}║  📈 Grafana:       https://$GRAFANA_ROUTE${NC}"
echo -e "${CYAN}║  🔍 Jaeger:        https://$JAEGER_ROUTE${NC}"
echo -e "${CYAN}╚══════════════════════════════════════════════════════════════╝${NC}"

if [[ $FAIL -eq 0 ]]; then
    echo -e "\n${GREEN}✅ All tests passed! Full observability stack is operational.${NC}"
else
    echo -e "\n${YELLOW}⚠️  Some tests failed. Check the logs above for details.${NC}"
fi

echo -e "\n${CYAN}Next steps:${NC}"
echo -e "1. Open Grafana and explore the Kafka dashboard"
echo -e "2. Check Prometheus targets to ensure all scrapes are successful"
echo -e "3. Generate some traffic to see metrics in real-time"
echo -e "4. Explore tracing in Jaeger (if enabled in the application)"
