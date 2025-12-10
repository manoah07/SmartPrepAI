# app.py
from flask import Flask, jsonify, request, g
from flask_cors import CORS
from dotenv import load_dotenv
import os
import logging

# third-party generative SDK and your helpers
import google.generativeai as genai
from functions.question_generation import generate_questions
from functions.review_generation import gen_review

# ---- logging ----
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# ---- app & env ----
app = Flask(__name__)
# Restrict origins to your frontend hosts; add more origins if needed
CORS(app, resources={r"/api/*": {"origins": ["http://localhost:3000", "http://127.0.0.1:3000"]}})

load_dotenv()  # loads .env into environment variables
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY3") or os.getenv("GEMINI_API_KEY")

# ---- configure SDK and auto-pick a generation-capable model ----
model = None

if not GEMINI_API_KEY:
    logger.error("GEMINI_API_KEY3 (or GEMINI_API_KEY) not found in environment. Generative calls will not work.")
else:
    try:
        genai.configure(api_key=GEMINI_API_KEY)
        logger.info("Configured genai SDK with provided API key.")
    except Exception as e:
        logger.exception("Failed to configure genai SDK: %s", e)

    def pick_supported_model():
        try:
            models = list(genai.list_models(page_size=200))
            logger.info("Found %d models via genai.list_models()", len(models))
        except Exception as e:
            logger.exception("Failed to call genai.list_models(): %s", e)
            return None

        # Find models that declare generation capability
        candidates = []
        for m in models:
            # Support both dict and SDK object shapes
            name = getattr(m, "name", None) or (m.get("name") if isinstance(m, dict) else None)
            methods = getattr(m, "supported_generation_methods", None)
            if methods is None and isinstance(m, dict):
                # some SDK/dict shapes may use other keys
                methods = m.get("supported_methods") or m.get("supported_generation_methods")

            if methods and ("generateContent" in str(methods) or "generate" in str(methods)):
                candidates.append(name)
            else:
                # keep debug trace for inspection
                logger.debug("Model metadata: %s supports: %s", name, methods)

        logger.info("Generation-capable candidates discovered: %s", candidates)

        if candidates:
            return candidates[0]

        # fallback heuristics: pick any model containing likely names
        for m in models:
            name = getattr(m, "name", None) or (m.get("name") if isinstance(m, dict) else None)
            if name and any(token in name.lower() for token in ("gemini", "bison", "flash")):
                logger.info("Fallback picked model based on name: %s", name)
                return name

        return None

    try:
        chosen_model_name = pick_supported_model()
        if chosen_model_name:
            logger.info("Attempting to initialize GenerativeModel using: %s", chosen_model_name)
            try:
                model = genai.GenerativeModel(model_name=chosen_model_name)
            except Exception:
                # try prefixed variant
                try:
                    model = genai.GenerativeModel(model_name=f"models/{chosen_model_name}")
                except Exception as e:
                    logger.exception("Failed to create GenerativeModel for %s: %s", chosen_model_name, e)
                    model = None
        else:
            logger.error("No generation-capable models found for this API key. Check access/permissions.")
            model = None
    except Exception as e:
        logger.exception("Model selection/initialization error: %s", e)
        model = None

# ---- helpers ----
def _bad_request(message="Bad Request", code=400):
    return jsonify({"error": message}), code

# canned fallback questions so frontend can still be tested if model is not available
DEMO_QUESTIONS = [
    "Tell me about yourself and your technical background.",
    "Why are you interested in this Python Developer role?",
    "Describe a challenging bug you fixed and how you approached it."
]

# attach model to request context
@app.before_request
def before_request():
    g.model = model

# ---- routes ----
@app.route("/", methods=["GET"])
def home():
    return "Welcome to Mock-Interview-System/Server", 200

@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"}), 200

@app.errorhandler(404)
def page_not_found(e):
    return jsonify({"status": 404, "message": "Not Found"}), 404

@app.route('/api/get-questions', methods=['POST'])
def ask_questions():
    try:
        if not request.is_json:
            return _bad_request("Request body must be JSON. Set Content-Type: application/json")

        data = request.get_json(silent=True)
        logger.info("Received /api/get-questions payload: %s", data)

        if not data:
            return _bad_request("Empty JSON body")

        job_role = data.get('job_role')
        experience_lvl = data.get('experience_lvl')

        if not job_role:
            return _bad_request("Missing field: job_role")
        if experience_lvl is None:
            return _bad_request("Missing field: experience_lvl")

        # If model is not available, return demo questions (so frontend UX can be tested)
        if g.model is None:
            logger.warning("Generative model unavailable; returning demo questions.")
            return jsonify({'job_role': job_role, 'exp_level': experience_lvl, 'qtns': DEMO_QUESTIONS}), 200

        # Call your domain helper (which should in turn use g.model or genai)
        response = generate_questions(job_role, experience_lvl)

        if not isinstance(response, list):
            # propagate helper-provided error message
            return jsonify({'errorMsg': response}), 400

        return jsonify({'job_role': job_role, 'exp_level': experience_lvl, 'qtns': response}), 200

    except KeyError as ke:
        logger.exception("KeyError processing /api/get-questions: %s", ke)
        return _bad_request(f"Missing key: {ke}")
    except Exception as e:
        logger.exception("Error occurred while generating question: %s", e)
        return jsonify({'errorMsg': "Something went wrong while generating questions", "detail": str(e)}), 500

@app.route('/api/get-review', methods=['POST'])
def get_review():
    try:
        if not request.is_json:
            return _bad_request("Request body must be JSON. Set Content-Type: application/json")

        data = request.get_json(silent=True)
        logger.info("Received /api/get-review payload: %s", data)

        if not data:
            return _bad_request("Empty JSON body")

        job_role = data.get('job_role')
        qns = data.get('qns')
        ans = data.get('ans')
        emotion = data.get('emotion')
        suspiciousCount = data.get('suspiciousCount')

        if not job_role or not qns or not ans:
            return _bad_request("Missing required fields: job_role, qns, ans")

        # If model unavailable, return a canned review or an informative message
        if g.model is None:
            logger.warning("Generative model unavailable; returning demo review.")
            demo_review = {
                "summary": "Demo review: model not configured. Candidate showed solid basics.",
                "score": 3.5
            }
            return jsonify({'review': demo_review}), 200

        # call your real review generator
        review = gen_review(job_role, qns, ans, emotion, suspiciousCount)
        return jsonify({'review': review}), 200

    except Exception as e:
        logger.exception("Error occurred while generating review: %s", e)
        return jsonify({'errorMsg': "Something went wrong while generating review", "detail": str(e)}), 500

# ---- start server ----
if __name__ == '__main__':
    # listen on all interfaces for convenience during development
    app.run(host="0.0.0.0", port=5000, debug=True)
