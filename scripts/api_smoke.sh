#!/usr/bin/env bash
# FraudMesh post-deploy smoke check — exercises all 14 API endpoints.
# Usage: API=http://localhost:8000 EVALUATOR_TOKEN=fraudmesh-evaluator-token ./scripts/api_smoke.sh
set -u
API="${API:-http://localhost:8000}"
TOKEN="${EVALUATOR_TOKEN:-fraudmesh-evaluator-token}"
PASS=0; FAIL=0

check() {
  local name="$1" want="$2" got="$3"
  if echo "$got" | grep -Eq "$want"; then
    echo "PASS  $name"; PASS=$((PASS+1))
  else
    echo "FAIL  $name (expected pattern: $want)"; echo "      got: $(echo "$got" | head -c 240)"; FAIL=$((FAIL+1))
  fi
}

j() { python3 -c "import sys,json;d=json.load(sys.stdin);print(d$1)" 2>/dev/null || echo "__bad_json__"; }

echo "== FraudMesh smoke against $API =="

check "1  health.status"        '"status":\s*"ok"'   "$(curl -sf "$API/api/health")"
check "2  rings.list"           '"ring_risk"'        "$(curl -sf "$API/api/rings?limit=5")"
RING_ID=$(curl -sf "$API/api/rings?limit=1" | j "['rings'][0]['ring_id']")
check "3  ring detail"          '"members"'          "$(curl -sf "$API/api/rings/$RING_ID")"
check "4  lens bank view"       '"privacy_redacted":\s*true' "$(curl -sf "$API/api/rings/$RING_ID/lens?bank=B&view=bank")"
check "5  lens federation RBAC" '"code":\s*"forbidden"' "$(curl -s "$API/api/rings/$RING_ID/lens?bank=A&view=federation")"
TOKEN1=$(curl -sf "$API/api/rings/$RING_ID" | j "['members'][0]['token']")
check "6  account profile"      '"shap_attribution"' "$(curl -sf "$API/api/accounts/$TOKEN1")"
check "7  similar cases"        '"results"'          "$(curl -sf "$API/api/rings/$RING_ID/similar?top_k=3")"
DEC=$(curl -s -X POST "$API/api/rings/$RING_ID/decision" \
  -H 'Content-Type: application/json' -H 'X-FraudMesh-Role: analyst' -H 'X-FraudMesh-Actor: smoke' \
  -d '{"action":"escalate_to_team","reason":"smoke test decision with sufficient reason text","actor_id":"smoke"}')
check "8  decision append-only" '"immutable":\s*true' "$DEC"
check "9  decisions list"       '"decisions"'        "$(curl -sf "$API/api/decisions")"
check "10 cases"                '"label_counts"'     "$(curl -sf "$API/api/cases?limit=5")"
check "11 metrics"              '"three_arm"'        "$(curl -sf "$API/api/metrics")"
check "12 SSE stream"           'keepalive|ring_'    "$(curl -sN --max-time 3 "$API/api/stream/rings")"
check "13 sim inject RBAC"      '"code":\s*"forbidden"' "$(curl -s -X POST "$API/api/sim/inject-ring" -H 'Content-Type: application/json' -d '{"topology":"chain","member_count":4,"banks_spanned":2,"total_flow_paise":100000}')"
check "14 sim inject evaluator" '"accepted":\s*true' "$(curl -s -X POST "$API/api/sim/inject-ring" -H 'Content-Type: application/json' -H 'X-FraudMesh-Role: evaluator' -H "X-Evaluator-Token: $TOKEN" -d '{"topology":"chain","member_count":4,"banks_spanned":3,"total_flow_paise":120000000,"ring_risk_target":82}')"
check "15 sim poison live"      'auroc'              "$(curl -s -X POST "$API/api/sim/poison" -H 'Content-Type: application/json' -H 'X-FraudMesh-Role: evaluator' -H "X-Evaluator-Token: $TOKEN" -d '{"attack":"signflip","compromised_bank":"B","intensity":0.8}')"

# ground truth exists for planted rings — find one
GT=""
for id in $(curl -sf "$API/api/rings?limit=50" | j "['rings'] and [r['ring_id'] for r in __import__('json').load(open('/dev/null'))]" 2>/dev/null); do :; done
for id in $(python3 - <<EOF
import json,urllib.request
d=json.load(urllib.request.urlopen("$API/api/rings?limit=50"))
print(" ".join(r["ring_id"] for r in d["rings"]))
EOF
); do
  GT=$(curl -s -H 'X-FraudMesh-Role: evaluator' -H "X-Evaluator-Token: $TOKEN" "$API/api/sim/ground-truth/$id")
  if echo "$GT" | grep -Eq 'member_tokens'; then break; fi
done
check "16 ground truth planted" 'member_tokens' "$GT"

echo "== $PASS passed, $FAIL failed =="
[ "$FAIL" -eq 0 ]
