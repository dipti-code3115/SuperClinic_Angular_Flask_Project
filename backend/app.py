import os
import logging
from flask import Flask, jsonify, request, session
from flask_cors import CORS
from dotenv import load_dotenv
from openai import OpenAIError

from chatbot import doctor_assistant
from clinic_service import get_doctors
from database import health_check

load_dotenv()
logging.basicConfig(level=logging.INFO)
app = Flask(__name__)
app.config["SECRET_KEY"] = os.getenv("FLASK_SECRET_KEY", "development-only-change-me")
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"

frontend_origin = os.getenv("FRONTEND_ORIGIN", "http://localhost:4200")
CORS(app, origins=[frontend_origin], supports_credentials=True)

@app.get("/api/health")
def health():
    return jsonify({
        "status": "ok",
        "database": "connected" if health_check() else "unavailable",
    })

@app.get("/api/doctors")
def doctors():
    try:
        return jsonify(get_doctors())
    except Exception:
        app.logger.exception("Unable to load doctors")
        return jsonify({"error": "Unable to load doctors from the database."}), 500

@app.post("/api/chat")
def chat():
    body = request.get_json(silent=True) or {}
    message = (body.get("message") or "").strip()
    if not message:
        return jsonify({"error": "Please enter a message."}), 400
    if len(message) > 4000:
        return jsonify({"error": "Message is too long."}), 400

    previous_response_id = session.get("previous_response_id")
    try:
        answer, response_id = doctor_assistant(message, previous_response_id)
        session["previous_response_id"] = response_id
        return jsonify({"reply": answer})
    except OpenAIError:
        app.logger.exception("OpenAI request failed")
        return jsonify({"error": "The assistant service is temporarily unavailable. Check the backend API key and model configuration."}), 502
    except Exception:
        app.logger.exception("Chat request failed")
        return jsonify({"error": "Sorry, the chatbot could not process that message. Please try again."}), 500

@app.post("/api/chat/reset")
def reset_chat():
    session.pop("previous_response_id", None)
    return jsonify({"message": "Chat session reset."})

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=True)
