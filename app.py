import os
import threading
from pathlib import Path

from flask import Flask, jsonify, render_template, request

from database import create_prompt, delete_prompt, init_app, list_prompts
from copilot_service import (
    CopilotResponseError,
    CopilotService,
    CopilotTimeoutError,
    CopilotUnavailableError,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024
app.config["DATABASE"] = os.environ.get(
    "PROMPT_DB_PATH", str(Path(app.instance_path) / "prompts.sqlite3")
)
init_app(app)

_service = None
_service_lock = threading.Lock()


def get_copilot_service():
    global _service
    with _service_lock:
        if _service is None:
            _service = CopilotService()
        return _service


@app.get("/")
def index():
    return render_template("index.html")


@app.post("/api/generate")
def generate_prompts():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a JSON request body."), 400

    message = payload.get("message")
    if not isinstance(message, str) or not message.strip():
        return jsonify(error="Enter an idea or request."), 400
    if len(message) > 8000:
        return jsonify(error="Keep the request under 8,000 characters."), 400

    history = payload.get("history", [])
    if not isinstance(history, list) or len(history) > 6:
        return jsonify(error="Conversation history must contain at most 6 messages."), 400

    transcript = []
    for entry in history:
        if (
            not isinstance(entry, dict)
            or entry.get("role") not in {"user", "assistant"}
            or not isinstance(entry.get("content"), str)
            or len(entry["content"]) > 16000
        ):
            return jsonify(error="Conversation history contains an invalid message."), 400
        speaker = "Assistant" if entry["role"] == "assistant" else "User"
        transcript.append(f"{speaker}: {entry['content']}")

    if transcript:
        prompt = (
            "Conversation so far:\n\n"
            + "\n\n".join(transcript)
            + f"\n\nUser: {message.strip()}"
        )
    else:
        prompt = message.strip()

    try:
        result = get_copilot_service().generate(prompt)
    except CopilotTimeoutError:
        return jsonify(error="Copilot took too long to respond. Try again."), 504
    except CopilotResponseError:
        app.logger.exception("Copilot returned an invalid response")
        return jsonify(error="Copilot returned an invalid response. Try again."), 502
    except CopilotUnavailableError:
        app.logger.exception("Copilot service is unavailable")
        return (
            jsonify(
                error="Copilot is unavailable. Check sign-in and your plan's usage allowance."
            ),
            503,
        )

    return jsonify(result)


@app.get("/api/prompts")
def get_prompts():
    return jsonify(prompts=list_prompts())


@app.post("/api/prompts")
def save_prompt():
    payload = request.get_json(silent=True)
    if not isinstance(payload, dict):
        return jsonify(error="Send a JSON request body."), 400

    fields = ("title", "description", "content", "category")
    if not all(isinstance(payload.get(field), str) for field in fields):
        return jsonify(error="Prompt title, description, content, and category are required."), 400

    prompt = {field: payload[field].strip() for field in fields}
    if not prompt["title"] or not prompt["content"]:
        return jsonify(error="Prompt title and content cannot be empty."), 400
    if (
        len(prompt["title"]) > 160
        or len(prompt["description"]) > 1000
        or len(prompt["content"]) > 20000
        or len(prompt["category"]) > 100
    ):
        return jsonify(error="One or more prompt fields exceed the allowed length."), 400

    tags = payload.get("tags")
    if (
        not isinstance(tags, list)
        or len(tags) > 10
        or not all(isinstance(tag, str) and 0 < len(tag.strip()) <= 50 for tag in tags)
    ):
        return jsonify(error="Tags must be a list of up to 10 non-empty strings."), 400
    prompt["tags"] = list(dict.fromkeys(tag.strip() for tag in tags))

    saved_prompt = create_prompt(prompt)
    return jsonify(prompt=saved_prompt), 201


@app.delete("/api/prompts/<int:prompt_id>")
def remove_prompt(prompt_id):
    if not delete_prompt(prompt_id):
        return jsonify(error="Prompt not found."), 404
    return "", 204


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(error="The request is too large."), 413
