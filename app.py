from flask import Flask, request, jsonify, render_template, send_from_directory
from dotenv import dotenv_values
from model import predict_intent, get_response
from textblob import TextBlob
from rapidfuzz import process, fuzz
from datetime import datetime
import resolver
import clubs
import mar
import json
import os
import sys

# LOAD INTENTS
with open("intents.json", "r", encoding="utf-8") as file:
    intents = json.load(file)

INTENT_BY_TAG = {i["tag"]: i for i in intents["intents"]}

_local = dotenv_values(".env", interpolate=False)
DSPACE_EMAIL = os.getenv("DSPACE_EMAIL", _local.get("DSPACE_EMAIL"))
DSPACE_PASSWORD = os.getenv("DSPACE_PASSWORD", _local.get("DSPACE_PASSWORD"))

# EXTRACT ALL PATTERNS
all_patterns = []

for intent in intents["intents"]:
    for pattern in intent["patterns"]:
        all_patterns.append(pattern.lower())

# A reply needs both: enough probability on the winning intent, and enough of a
# gap to the runner-up. With 15 intents the top probability alone overlaps
# between real and off-topic questions (both bottom out near 0.24), so the
# margin is what actually separates them.
CONFIDENCE_THRESHOLD = 0.22
MARGIN_THRESHOLD = 0.12

# Fuzzy score needed before we rewrite a query as a training pattern. This is
# deliberately high: at 70 an off-topic question like "where is the library"
# was being rewritten to "what is the admission process for btech" and answered
# confidently as an admission query.
FUZZY_THRESHOLD = 88


# TYPO CORRECTION FUNCTION
def correct_sentence(sentence):

    # BASIC SPELL CORRECTION
    corrected = str(TextBlob(sentence).correct())

    # FUZZY MATCHING
    match = process.extractOne(
        corrected.lower(),
        all_patterns,
        scorer=fuzz.token_sort_ratio,
    )

    # MATCH CONFIDENCE
    if match and match[1] >= FUZZY_THRESHOLD:
        return match[0]

    return corrected


def understood(confidence, margin):
    return confidence >= CONFIDENCE_THRESHOLD and margin >= MARGIN_THRESHOLD


def log_decision(query, tag, confidence, margin, answered, corrected=None):
    """One line per question, so the terminal shows why each answer was given.

    Written defensively: a student can type an emoji, and printing that to a
    Windows console raises UnicodeEncodeError, which would turn a working
    answer into a 500. Anything unprintable is replaced rather than raised.
    """
    # Three outcomes, not two. A question can be confidently recognised as
    # out-of-scope, which is a success for the classifier but still leaves the
    # student without an answer - worth telling apart from "not sure".
    if not answered:
        verdict = "UNSURE      "
    elif tag == "fallback":
        verdict = "OUT-OF-SCOPE"
    else:
        verdict = "ANSWERED    "

    line = '%s  %-34s -> %-20s conf=%.3f margin=%.3f  %s' % (
        datetime.now().strftime("%H:%M:%S"),
        '"%s"' % query[:32],
        tag if answered else "-",
        confidence, margin, verdict,
    )
    if corrected:
        line += '  (read as "%s")' % corrected[:30]
    try:
        print(line, flush=True)
    except UnicodeEncodeError:
        enc = sys.stdout.encoding or "ascii"
        print(line.encode(enc, "replace").decode(enc), flush=True)


def classify(message):
    """Predict an intent, falling back to typo correction only when unsure.

    Correction runs *after* a failed first attempt rather than on every message,
    so a clearly understood question is never rewritten out from under itself.
    """
    tag, confidence, margin = predict_intent(message)
    used = message

    if not understood(confidence, margin):
        corrected = correct_sentence(message)
        if corrected.lower() != message.lower():
            alt_tag, alt_confidence, alt_margin = predict_intent(corrected)
            if alt_margin > margin:
                tag, confidence, margin, used = alt_tag, alt_confidence, alt_margin, corrected

    return tag, confidence, margin, used


app = Flask(__name__)

# 🏠 HOME ROUTE
@app.route("/")
def home():
    return render_template("index.html")

# 📄 PDF ROUTE
@app.route("/get-fee-pdf")
def get_fee_pdf():
    return send_from_directory(
        "document_loaders",
        "BTech_2025_2026.pdf",
        as_attachment=True
    )

# ❤ HEALTH CHECK
# Cheap enough to be pinged every few minutes by an uptime monitor to stop a
# free host idling the service to sleep. Touches the loaded data but never the
# classifier, so a ping costs almost nothing.
@app.route("/health")
def health():
    return jsonify({
        "status": "ok",
        "intents": len(INTENT_BY_TAG),
        "branches": len(resolver.DEPARTMENTS),
    })

# 🎓 BRANCH LIST (feeds the onboarding dropdown)
@app.route("/branches")
def branches():
    return jsonify({"branches": resolver.branch_list()})

# 🔎 PROFILE PARSER
# Lets onboarding pre-fill from "I'm Farhan, 3rd year AIML" using the same
# tested matcher the resolver uses, rather than a second copy of it in JS.
@app.route("/parse-profile", methods=["POST"])
def parse_profile_route():
    payload = request.get_json(silent=True) or {}
    text = payload.get("message")

    if not isinstance(text, str):
        return jsonify({"error": "A 'message' string is required."}), 400

    return jsonify(resolver.parse_profile(text))

# 💬 CHAT ROUTE
@app.route("/chat", methods=["POST"])
def chat():

    payload = request.get_json(silent=True) or {}
    user_input = payload.get("message")

    if not isinstance(user_input, str) or not user_input.strip():
        return jsonify({"error": "A non-empty 'message' is required."}), 400

    user_input = user_input.strip()

    if user_input == "MAR calculator" and "mar" in payload:
        values = payload["mar"]
        if not isinstance(values, dict):
            return jsonify(error="Invalid calculator input"), 400
        total, year, route = values.get("total"), values.get("year"), values.get("route")
        if (route not in ("regular", "lateral") or type(total) is not int or not 0 <= total <= 9999
                or (year is not None and (type(year) is not int or not 0 <= year <= 9999))):
            return jsonify(mar.result(mar.CALC, calculator=True))
        return jsonify(mar.progress(total, route, year))

    mar_reply = mar.answer(user_input)
    if mar_reply:
        return jsonify(mar_reply)

    # Match club names before spell correction can rewrite them.
    club_reply = clubs.directory(user_input)
    if club_reply:
        response, options = club_reply
        return jsonify(response=response, options=options, needs=None, intent="clubs")

    # {"branch": "CSE_AIML", "year": 3} - both optional
    profile = payload.get("profile")
    if not isinstance(profile, dict):
        profile = {}

    # PREDICT INTENT
    tag, confidence, margin, used_input = classify(user_input)
    corrected = used_input if used_input != user_input else None

    # LOW CONFIDENCE
    if not understood(confidence, margin):
        log_decision(user_input, tag, confidence, margin, False, corrected)
        return jsonify({
            "response": get_response("fallback"),
            "needs": None,
        })

    log_decision(user_input, tag, confidence, margin, True, corrected)

    if tag == "mar":
        return jsonify(mar.answer(user_input, predicted=True) or mar.result(mar.INTRO, mar.MENU))

    if tag == "clubs":
        response, options = clubs.directory(user_input, predicted=True)
        return jsonify(response=response, options=options, needs=None, intent=tag)

    # RESOLVE AGAINST THE STUDENT'S BRANCH AND YEAR
    intent = INTENT_BY_TAG[tag]

    response, needs = resolver.resolve(
        tag,
        intent.get("scope", "global"),
        intent["responses"],
        profile,
        used_input,
    )

    if tag == "pyq":
        if DSPACE_EMAIL and DSPACE_PASSWORD:
            response += f"\n\nTo log in, use this email: {DSPACE_EMAIL}\nPassword: {DSPACE_PASSWORD}"
        else:
            response += "\n\nIf you need login details, please contact the college library."

    return jsonify({
        "response": response,
        "needs": needs,
        "intent": tag,
    })

# ▶ RUN APP
if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    # Debug mode serves Werkzeug's interactive console on any unhandled error,
    # which executes Python on this machine. Off unless explicitly asked for:
    #   FLASK_DEBUG=1 python app.py
    debug = os.environ.get("FLASK_DEBUG", "").lower() in ("1", "true", "yes")

    # Bind to this machine only. Deployments set HOST=0.0.0.0 deliberately.
    host = os.environ.get("HOST", "127.0.0.1")

    if debug and host != "127.0.0.1":
        print("WARNING: debug mode is reachable from the network on %s" % host)

    app.run(
        host=host,
        port=port,
        debug=debug
    )
