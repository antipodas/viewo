"""Runtime configuration for the Viewo Telecom agentic care app (Databricks App)."""
import os

CATALOG = os.getenv("VIEWO_CATALOG", "viewo_care")
WAREHOUSE_ID = os.getenv("DATABRICKS_WAREHOUSE_ID", "<warehouse-id>")
# MCP endpoint: VIEWO_MCP_URL (full URL ending in /mcp) if set; otherwise the URL of the app VIEWO_MCP_APP is looked up at startup.
MCP_URL = os.getenv("VIEWO_MCP_URL", "")
MCP_APP_NAME = os.getenv("VIEWO_MCP_APP", "viewo-bss-oss-mcp")
KB_INDEX = os.getenv("VIEWO_KB_INDEX", f"{CATALOG}.ai.kb_chunks_index")
MLFLOW_EXPERIMENT_ID = os.getenv("MLFLOW_EXPERIMENT_ID", "")
GENIE_SPACE_ID = "" if os.getenv("VIEWO_GENIE_SPACE_ID", "unset") == "unset" else os.environ["VIEWO_GENIE_SPACE_ID"]
SPEECH_SCOPE = os.getenv("VIEWO_SECRET_SCOPE", "viewo-care")
DEMO_CALLER_ANI = os.getenv("VIEWO_DEMO_ANI", "0871234217")  # Alex Byrne's mobile line (golden demo customer)

# Unity AI Gateway model services (UC securables) used by each step — agents never name a concrete model.
MS = {
    "intent": f"{CATALOG}.ai.intent_llm",              # customer's raw words → Jailbreak policy attached here
    "orchestrator": f"{CATALOG}.ai.orchestrator_llm",
    "planner": f"{CATALOG}.ai.agent_planner_llm",
    "billing": f"{CATALOG}.ai.billing_reasoning_llm",
    "wifi": f"{CATALOG}.ai.wifi_support_llm",
}

# Agent-level guardrails (code). Gateway-level guardrails are service policies on the model services.
CLAIM_AUTO_APPROVAL_LIMIT_EUR = float(os.getenv("CLAIM_AUTO_APPROVAL_LIMIT_EUR", "50"))
MAX_TOOL_ITERATIONS = 4
HUMAN_COST_PER_CONTACT_EUR = {"voice": 4.80, "webchat": 1.90, "whatsapp": 2.10, "app": 1.60}

# Estimated EUR per 1M tokens (mirrors viewo_care.ai.model_prices; refreshed from UC at startup).
DEFAULT_PRICES = {
    "claude-opus-5-5": (4.60, 23.00), "claude-sonnet-5-5": (2.76, 13.80), "claude-sonnet-4-6": (2.76, 13.80),
    "claude-haiku-5-5": (0.92, 4.60), "claude-haiku-4-5": (0.92, 4.60), "claude-opus-4-8": (4.60, 23.00),
    "llama-4-maverick": (0.46, 1.38), "gpt-oss-120b": (0.14, 0.55), "gpt-5-4-mini": (0.23, 1.84),
}
