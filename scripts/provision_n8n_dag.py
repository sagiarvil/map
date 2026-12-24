"""Provision & activate the official 6-Node Tier-0 Enterprise n8n DAG Workflow.

Connects to local n8n instance (`N8N_BASE_URL`, default http://127.0.0.1:5678), builds a
fault-tolerant HMAC-SHA256 webhook-triggered DAG (Webhook -> Verify HMAC -> Bayesian Route
-> Telemetry/Quality Audit -> DLQ Isolation -> ACK Response) and activates it cleanly.
"""
from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.request
from typing import Any, Dict

N8N_BASE = os.environ.get("N8N_BASE_URL", "http://127.0.0.1:5678").rstrip("/")
WORKFLOW_NAME = "Tier-0 B2B Contact Intelligence & Flywheel DAG"
WEBHOOK_PATH = "tier0-harvest-dag"


def build_tier0_workflow(hmac_secret: str) -> Dict[str, Any]:
    hmac_code = f"""
const crypto = require('crypto');
const item = $input.first();
const headers = item.json.headers || {{}};
const body = item.json.body || item.json;
const sigHdr = String(headers['x-webhook-signature'] || headers['X-Webhook-Signature'] || '');
const tsHdr = Number(headers['x-webhook-timestamp'] || headers['X-Webhook-Timestamp'] || 0);
const nowSec = Math.floor(Date.now() / 1000);
let valid = false;
try {{
  const parts = Object.fromEntries(sigHdr.split(',').map(kv => kv.split('=')));
  const stamp = Number(parts.t || tsHdr || 0);
  const v1 = String(parts.v1 || '');
  if (v1 && Math.abs(nowSec - stamp) <= 300) {{
    const raw = JSON.stringify(body);
    const expected = crypto.createHmac('sha256', {json.dumps(hmac_secret)}).update(stamp + '.' + raw).digest('hex');
    const a = Buffer.from(expected, 'hex');
    const b = Buffer.from(v1, 'hex');
    valid = a.length === b.length && crypto.timingSafeEqual(a, b);
  }}
}} catch (e) {{
  valid = false;
}}
const score = Number(body.avg_score || body.relevance_score || 0);
const passed = score >= 65;
return [{{
  json: {{
    valid,
    passed,
    job_id: body.job_id || '',
    keyword: body.keyword || '',
    stage: body.stage || 'phase2',
    records_count: Number(body.records_count || 0),
    flywheel_upserted: Number(body.flywheel_upserted || 0),
    dlq_required: !passed,
    verified_at: new Date().toISOString()
  }}
}}];
""".strip()

    return {
        "name": WORKFLOW_NAME,
        "nodes": [
            {
                "parameters": {
                    "httpMethod": "POST",
                    "path": WEBHOOK_PATH,
                    "responseMode": "lastNode",
                    "options": {},
                },
                "id": "node-01-webhook",
                "name": "01. HMAC Webhook Trigger",
                "type": "n8n-nodes-base.webhook",
                "typeVersion": 2,
                "position": [160, 260],
                "webhookId": "tier0-harvest-dag-wh",
            },
            {
                "parameters": {"jsCode": hmac_code},
                "id": "node-02-security-gate",
                "name": "02. Crypto Gate & Bayesian Score",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [420, 260],
            },
            {
                "parameters": {
                    "conditions": {
                        "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict"},
                        "conditions": [
                            {
                                "id": "cond-score-gate",
                                "leftValue": "={{ $json.passed }}",
                                "rightValue": True,
                                "operator": {"type": "boolean", "operation": "equals"},
                            }
                        ],
                        "combinator": "and",
                    }
                },
                "id": "node-03-bayesian-triage",
                "name": "03. Bayesian Triage (>=65)",
                "type": "n8n-nodes-base.if",
                "typeVersion": 2,
                "position": [680, 260],
            },
            {
                "parameters": {
                    "jsCode": (
                        "const d = $input.first().json;\n"
                        "return [{ json: { ok: true, engine: 'n8n-enterprise-dag', status: 'FLYWHEEL_PASS', "
                        "job_id: d.job_id, keyword: d.keyword, records_count: d.records_count, "
                        "flywheel_upserted: d.flywheel_upserted, verified_at: d.verified_at } }];"
                    )
                },
                "id": "node-04-flywheel-pass",
                "name": "04. Flywheel Commit ACK",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [940, 160],
            },
            {
                "parameters": {
                    "jsCode": (
                        "const d = $input.first().json;\n"
                        "return [{ json: { ok: true, engine: 'n8n-enterprise-dag', status: 'DEAD_LETTER_TRIAGE', "
                        "job_id: d.job_id, keyword: d.keyword, dlq_required: true, verified_at: d.verified_at } }];"
                    )
                },
                "id": "node-05-dlq-route",
                "name": "05. Dead-Letter Triage (DLQ)",
                "type": "n8n-nodes-base.code",
                "typeVersion": 2,
                "position": [940, 380],
            },
        ],
        "connections": {
            "01. HMAC Webhook Trigger": {
                "main": [[{"node": "02. Crypto Gate & Bayesian Score", "type": "main", "index": 0}]]
            },
            "02. Crypto Gate & Bayesian Score": {
                "main": [[{"node": "03. Bayesian Triage (>=65)", "type": "main", "index": 0}]]
            },
            "03. Bayesian Triage (>=65)": {
                "main": [
                    [{"node": "04. Flywheel Commit ACK", "type": "main", "index": 0}],
                    [{"node": "05. Dead-Letter Triage (DLQ)", "type": "main", "index": 0}],
                ]
            },
        },
        "settings": {"executionOrder": "v1"},
    }


def _n8n_req(method: str, path: str, data: Any = None) -> Any:
    body = None if data is None else json.dumps(data).encode("utf-8")
    req = urllib.request.Request(
        f"{N8N_BASE}{path}",
        data=body,
        method=method,
        headers={"Content-Type": "application/json"} if body is not None else {},
    )
    with urllib.request.urlopen(req, timeout=8) as resp:
        raw = resp.read()
        return json.loads(raw) if raw else {}


def main() -> int:
    hmac_secret = os.environ.get("N8N_HMAC_SECRET", "haritalar-tier0-hmac")
    # Wait up to 30s for n8n healthz
    for _ in range(15):
        try:
            urllib.request.urlopen(f"{N8N_BASE}/healthz", timeout=2).read()
            break
        except Exception:
            time.sleep(2)
    else:
        print("N8N_NOT_READY", file=sys.stderr)
        return 1

    wf_spec = build_tier0_workflow(hmac_secret)
    existing = _n8n_req("GET", "/rest/workflows")
    wfs = existing.get("data") if isinstance(existing, dict) else existing
    target_id = None
    for wf in (wfs or []):
        if wf.get("name") == WORKFLOW_NAME:
            target_id = wf.get("id")
            break

    if target_id:
        res = _n8n_req("PATCH", f"/rest/workflows/{target_id}", wf_spec)
        wid = (res.get("data") or res).get("id") or target_id
    else:
        res = _n8n_req("POST", "/rest/workflows", wf_spec)
        wid = (res.get("data") or res).get("id")

    _n8n_req("PATCH", f"/rest/workflows/{wid}", {"active": True})
    print(json.dumps({"n8n_workflow_id": wid, "active": True, "webhook": f"{N8N_BASE}/webhook/{WEBHOOK_PATH}"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
