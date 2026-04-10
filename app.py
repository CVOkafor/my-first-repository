"""
AI Financial Planner — Flask web application.

Upload statements from checking, savings, credit cards, retirement, and
investment accounts. Claude analyzes them and streams back a personalized
financial health report with an actionable improvement plan.

Usage:
    pip install -r requirements.txt
    ANTHROPIC_API_KEY=sk-... python app.py
"""

import os
import tempfile
import json
from flask import Flask, render_template, request, Response, stream_with_context, jsonify
from dotenv import load_dotenv
import financial_analyzer as fa

load_dotenv()

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 50 * 1024 * 1024  # 50 MB total upload limit

ALLOWED_EXTENSIONS = {".pdf", ".csv", ".txt", ".png", ".jpg", ".jpeg"}


def allowed_file(filename: str) -> bool:
    return os.path.splitext(filename)[1].lower() in ALLOWED_EXTENSIONS


@app.route("/")
def index():
    return render_template("index.html", account_types=fa.ACCOUNT_TYPES)


@app.route("/analyze", methods=["POST"])
def analyze():
    """
    Receives multipart form data with one or more statement files, each tagged
    with an account_type. Uploads them to the Files API, then streams Claude's
    analysis back as Server-Sent Events (SSE).
    """
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return jsonify({"error": "ANTHROPIC_API_KEY is not set on the server."}), 500

    # Collect uploaded files + their account types
    files_to_upload = []
    for key in request.files:
        file = request.files[key]
        account_type = request.form.get(f"account_type_{key}", "other")
        if file and file.filename and allowed_file(file.filename):
            files_to_upload.append((file, account_type))

    if not files_to_upload:
        return jsonify({"error": "No valid files uploaded. Accepted: PDF, CSV, TXT, PNG, JPG."}), 400

    def generate():
        import anthropic as _anthropic
        client = _anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])

        uploaded_files = []
        tmp_paths = []

        try:
            # --- Upload phase ---
            yield _sse("status", "Uploading your statements…")

            for file, account_type in files_to_upload:
                # Save to a temp file so we can read it with a proper filename
                suffix = os.path.splitext(file.filename)[1]
                with tempfile.NamedTemporaryFile(delete=False, suffix=suffix) as tmp:
                    file.save(tmp.name)
                    tmp_paths.append(tmp.name)

                try:
                    file_id = fa.upload_statement(client, tmp.name, account_type)
                    uploaded_files.append({
                        "account_type": account_type,
                        "file_id": file_id,
                        "filename": file.filename,
                    })
                    yield _sse("status", f"Uploaded: {file.filename}")
                except Exception as e:
                    yield _sse("error", f"Failed to upload {file.filename}: {e}")
                    return

            if not uploaded_files:
                yield _sse("error", "No files were successfully uploaded.")
                return

            # --- Analysis phase ---
            yield _sse("status", "Analyzing your financial picture… this may take a moment.")
            yield _sse("analysis_start", "")

            def on_chunk(text: str):
                # Each chunk is sent as an SSE "analysis" event
                pass  # We'll handle streaming inline below

            # Inline streaming so we can yield directly from the generator
            user_content = fa.build_user_message(uploaded_files)

            with client.beta.messages.stream(
                model="claude-opus-4-6",
                max_tokens=8192,
                thinking={"type": "adaptive"},
                system=fa.SYSTEM_PROMPT,
                messages=[{"role": "user", "content": user_content}],
                betas=["files-api-2025-04-14"],
            ) as stream:
                for event in stream:
                    if event.type == "content_block_delta":
                        delta = event.delta
                        if delta.type == "text_delta" and delta.text:
                            yield _sse("analysis", delta.text)

            yield _sse("analysis_end", "")
            yield _sse("status", "Analysis complete!")

        except Exception as e:
            yield _sse("error", f"Analysis failed: {e}")
        finally:
            # Clean up temp files
            for path in tmp_paths:
                try:
                    os.unlink(path)
                except OSError:
                    pass
            # Clean up Files API uploads
            file_ids = [f["file_id"] for f in uploaded_files]
            if file_ids:
                fa.cleanup_files(file_ids)

    return Response(
        stream_with_context(generate()),
        mimetype="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )


def _sse(event: str, data: str) -> str:
    """Format a Server-Sent Event."""
    payload = json.dumps({"data": data})
    return f"event: {event}\ndata: {payload}\n\n"


if __name__ == "__main__":
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("⚠️  Warning: ANTHROPIC_API_KEY is not set. Set it before running analysis.")
    print("Starting AI Financial Planner on http://localhost:5000")
    app.run(debug=True, threaded=True)
