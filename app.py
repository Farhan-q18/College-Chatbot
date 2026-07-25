from flask import Flask, request, jsonify, render_template, send_file
from model import predict_intent, get_response
from textblob import TextBlob
from rapidfuzz import process
import json
import os

# LOAD INTENTS
with open("intents.json", "r", encoding="utf-8") as file:
    intents = json.load(file)

# EXTRACT ALL PATTERNS
all_patterns = []

for intent in intents["intents"]:
    for pattern in intent["patterns"]:
        all_patterns.append(pattern.lower())

# TYPO CORRECTION FUNCTION
def correct_sentence(sentence):

    # BASIC SPELL CORRECTION
    corrected = str(TextBlob(sentence).correct())

    # FUZZY MATCHING
    match = process.extractOne(
        corrected.lower(),
        all_patterns
    )

    # MATCH CONFIDENCE
    if match and match[1] > 70:
        return match[0]

    return corrected

app = Flask(__name__)

# 🏠 HOME ROUTE
@app.route("/")
def home():
    return render_template("index.html")

# 📄 PDF ROUTE
@app.route("/get-fee-pdf")
def get_fee_pdf():
    return send_file(
        "document_loaders/BTech_2025_2026.pdf",
        as_attachment=True
    )

# 💬 CHAT ROUTE
@app.route("/chat", methods=["POST"])
def chat():

    # USER INPUT
    user_input = request.json["message"]

    # TYPO CORRECTION
    user_input = correct_sentence(user_input)

    print("Corrected Input:", user_input)

    # PREDICT INTENT
    tag, confidence = predict_intent(user_input)

    # DEBUG
    print("User:", user_input)
    print("Tag:", tag)
    print("Confidence:", confidence)

    # LOW CONFIDENCE
    if confidence < 0.3:

        response = (
            "Sorry, I didn't understand. "
            "Try asking about admission, fees, "
            "courses, routine, notices, login, etc."
        )

    # NORMAL RESPONSE
    else:

        response = get_response(tag)

    return jsonify({"response": response})

# ▶ RUN APP
if __name__ == "__main__":

    port = int(os.environ.get("PORT", 5000))

    app.run(
        host="0.0.0.0",
        port=port,
        debug=True
    )