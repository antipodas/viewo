"""Ask the Care & Revenue Assurance Genie agent questions via the Genie Conversation API (same path the app uses).

Usage: .venv/bin/python tools/ask_genie.py [--evidence] ["question", ...]
"""
import argparse
import os
import time
from pathlib import Path

from databricks.sdk import WorkspaceClient

TITLE = "Viewo · Care & Revenue Assurance Genie"
DEFAULT_QS = [
    "How much do we owe customers because of the legacy rating code, by region? Also give the company-wide estimate.",
    "What is the AI containment rate by intent over the last 30 days?",
    "How many routers are affected by KI-2026-117 and where?",
    "What would the annual contact-centre savings be company-wide if AI contains billing and WiFi contacts at the pilot containment rate?",
]
ap = argparse.ArgumentParser()
ap.add_argument("questions", nargs="*")
ap.add_argument("--evidence", action="store_true")
ap.add_argument("--profile", default=os.environ.get("DATABRICKS_CONFIG_PROFILE"), help="Databricks CLI profile (or set DATABRICKS_CONFIG_PROFILE)")
args = ap.parse_args()
w = WorkspaceClient(profile=args.profile)
SPACE = os.getenv("VIEWO_GENIE_SPACE_ID") or next(sp.space_id for sp in (w.genie.list_spaces().spaces or []) if sp.title == TITLE)
out = [f"# Genie agent answers · {time.strftime('%Y-%m-%d %H:%M')}\n", f"Space `{SPACE}` (Viewo · Care & Revenue Assurance Genie)\n"]
for q in args.questions or DEFAULT_QS:
    t0 = time.time()
    m = w.genie.start_conversation_and_wait(SPACE, q)
    out.append(f"\n## Q: {q}\n\n_status {m.status.value if m.status else '?'} · {time.time() - t0:.0f}s_\n")
    for a in m.attachments or []:
        if a.text and a.text.content:
            out.append(a.text.content + "\n")
        if a.query:
            out.append(f"```sql\n{a.query.query}\n```\n")
            r = w.genie.get_message_attachment_query_result(SPACE, m.conversation_id, m.message_id, a.attachment_id).statement_response
            if r and r.manifest and r.result:
                cols = [c.name for c in r.manifest.schema.columns]
                out.append("| " + " | ".join(cols) + " |\n|" + "---|" * len(cols))
                out += ["| " + " | ".join(str(x) for x in row) + " |" for row in (r.result.data_array or [])[:12]]
                out.append("")
print("\n".join(out))
if args.evidence:
    p = Path(__file__).resolve().parent.parent / "evidence" / "genie_answers.md"
    p.write_text("\n".join(out) + "\n")
    print("wrote", p)
