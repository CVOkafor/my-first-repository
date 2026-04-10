"""
Core financial analysis logic using the Anthropic API.
Uploads statement files via the Files API, then streams a comprehensive
financial health report from Claude claude-opus-4-6.
"""

import os
import anthropic

ACCOUNT_TYPES = ["checking", "savings", "credit_card", "retirement", "investment", "other"]

SYSTEM_PROMPT = """You are a certified financial planner (CFP) and personal finance expert.
Your job is to analyze financial statements provided by the user and deliver a comprehensive,
actionable financial health report.

When you receive statements, you will:
1. Extract and summarize key financial data from each account (balances, transactions, interest rates, fees).
2. Calculate important metrics: monthly income, total expenses, savings rate, debt-to-income ratio, and net worth.
3. Identify spending categories and flag any unusual patterns or areas of concern.
4. Assess retirement and investment health (contribution rates, diversification if visible).
5. Score overall financial health on a scale of 1–10 with a brief explanation.
6. Provide a prioritized, specific action plan (at least 5 concrete steps) to improve financial health.

Format your report with clear sections using markdown:
- ## Financial Health Score
- ## Account Summaries
- ## Income & Spending Analysis
- ## Key Metrics
- ## Areas of Concern
- ## Action Plan (prioritized)
- ## 30 / 60 / 90 Day Goals

Be specific, compassionate, and encouraging. Avoid generic advice — reference actual figures
from the statements wherever possible. If data is missing or unclear, note what additional
information would help."""


def upload_statement(client: anthropic.Anthropic, file_path: str, account_type: str) -> str:
    """Upload a single statement file to the Files API and return its file_id."""
    mime_type = _guess_mime(file_path)
    with open(file_path, "rb") as f:
        result = client.beta.files.upload(
            file=(os.path.basename(file_path), f, mime_type),
        )
    print(f"  Uploaded {account_type} statement: {os.path.basename(file_path)} → {result.id}")
    return result.id


def _guess_mime(path: str) -> str:
    ext = os.path.splitext(path)[1].lower()
    return {
        ".pdf": "application/pdf",
        ".csv": "text/plain",
        ".txt": "text/plain",
        ".png": "image/png",
        ".jpg": "image/jpeg",
        ".jpeg": "image/jpeg",
    }.get(ext, "application/octet-stream")


def build_user_message(uploaded_files: list[dict]) -> list[dict]:
    """
    Build the user message content blocks.
    Each entry in uploaded_files is {"account_type": str, "file_id": str, "filename": str}.
    """
    content = []

    # Introductory text
    content.append({
        "type": "text",
        "text": (
            "Please analyze my financial statements below and provide a comprehensive "
            "financial health report with an actionable improvement plan.\n\n"
            "Uploaded statements:\n" +
            "\n".join(
                f"- {f['account_type'].replace('_', ' ').title()} account: {f['filename']}"
                for f in uploaded_files
            )
        ),
    })

    # One document block per uploaded file
    for f in uploaded_files:
        label = f["account_type"].replace("_", " ").title()
        content.append({
            "type": "text",
            "text": f"\n--- {label} Statement: {f['filename']} ---",
        })
        content.append({
            "type": "document",
            "source": {"type": "file", "file_id": f["file_id"]},
        })

    return content


def analyze_statements(uploaded_files: list[dict], stream_callback) -> None:
    """
    Send uploaded statements to Claude and stream the analysis back.

    Args:
        uploaded_files: list of {"account_type", "file_id", "filename"} dicts
        stream_callback: callable(text_chunk: str) called for each streamed token
    """
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

    user_content = build_user_message(uploaded_files)

    with client.beta.messages.stream(
        model="claude-opus-4-6",
        max_tokens=8192,
        thinking={"type": "adaptive"},
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": user_content}],
        betas=["files-api-2025-04-14"],
    ) as stream:
        for event in stream:
            if event.type == "content_block_delta":
                delta = event.delta
                # Only forward visible text (skip thinking deltas)
                if delta.type == "text_delta":
                    stream_callback(delta.text)


def cleanup_files(file_ids: list[str]) -> None:
    """Delete uploaded files from the Files API after analysis."""
    client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
    for fid in file_ids:
        try:
            client.beta.files.delete(fid)
        except Exception:
            pass  # Best-effort cleanup
