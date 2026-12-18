"""Attach the Unity AI Gateway service policies to the Viewo model services (idempotent).

The bundle cannot declare them yet (CLI 1.20: no `service_policies` field on `model_services`), so this script is the versioned
source of truth. It uses the same call as the UI — PATCH .../model-services/{name}?update_mask=config.service_policies — and
reads the result back.

Usage:
  export DATABRICKS_CONFIG_PROFILE=<profile>
  .venv/bin/python scripts/attach_service_policies.py [--jailbreak-evaluator system.ai.claude-haiku-5-5] [--dry-run]
"""
import argparse
import json
import os

from databricks.sdk import WorkspaceClient

CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")


def desired(evaluator: str) -> dict[str, list[dict]]:
    jailbreak = {"name": "viewo_block_jailbreak", "policy_type": "POLICY_TYPE_BUILTIN", "handler": "system.ai.block_jailbreak", "rank": 1,
                 "options": {"model_service": f"model-services/{evaluator}", "phases": "pre_call", "dry_run": "false", "max_turns": "10"}}
    registered_agent = {"name": "viewo_require_registered_agent", "policy_type": "POLICY_TYPE_CUSTOM",
                        "handler": f"functions/{CATALOG}.ai.policy_require_registered_agent", "rank": 1, "options": {}}
    return {
        f"{CATALOG}.ai.intent_llm": [jailbreak],               # the customer's raw words enter here
        f"{CATALOG}.ai.orchestrator_llm": [],                  # composition sees screened content only (B12)
        f"{CATALOG}.ai.billing_reasoning_llm": [registered_agent],
    }


def _current(w: WorkspaceClient, name: str) -> list[dict]:
    svc = w.api_client.do("GET", f"/api/2.1/unity-catalog/model-services/{name}")
    return [p for p in (svc.get("config") or {}).get("service_policies") or [] if not p.get("is_deleted")]


def _key(p: dict) -> tuple:
    return p["name"], p["policy_type"], p["handler"], json.dumps(p.get("options") or {}, sort_keys=True)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--jailbreak-evaluator", default="system.ai.claude-sonnet-5", help="model service that runs the Jailbreak judge")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    w = WorkspaceClient(profile=os.environ["DATABRICKS_CONFIG_PROFILE"])
    for name, policies in desired(args.jailbreak_evaluator).items():
        now = _current(w, name)
        if sorted(map(_key, now)) == sorted(map(_key, policies)):
            print(f"= {name}: unchanged {[p['name'] for p in now]}")
            continue
        print(f"~ {name}: {[p['name'] for p in now]} → {[p['name'] for p in policies]}")
        if not args.dry_run:
            w.api_client.do("PATCH", f"/api/2.1/unity-catalog/model-services/{name}", query={"update_mask": "config.service_policies"},
                            body={"config": {"service_policies": policies}})
            print("  read back:", json.dumps(_current(w, name)))


if __name__ == "__main__":
    main()
