import threading

from flask import Flask, jsonify, render_template, request

from copilot_service import (
    CopilotResponseError,
    CopilotService,
    CopilotTimeoutError,
    CopilotUnavailableError,
)

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 128 * 1024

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


@app.post("/api/prompts")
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


@app.errorhandler(413)
def request_too_large(_error):
    return jsonify(error="The request is too large."), 413
