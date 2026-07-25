import json
import random
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression

# Load intents
with open("intents.json", encoding="utf-8") as file:
    data = json.load(file)

texts = []
labels = []

# Prepare training data
for intent in data["intents"]:
    for pattern in intent["patterns"]:
        texts.append(pattern)
        labels.append(intent["tag"])

# Convert text → numbers
vectorizer = TfidfVectorizer()
X = vectorizer.fit_transform(texts)

# Train model
model = LogisticRegression(max_iter = 1000)
model.fit(X, labels)

# Predict intent
def predict_intent(user_input):
    """Return (tag, confidence, margin).

    `margin` is the gap to the runner-up class. With 15 intents the top
    probability alone no longer separates real questions from off-topic ones -
    both bottom out around 0.24 - but the margin does, so callers gate on both.
    """
    X_test = vectorizer.transform([user_input])
    probs = model.predict_proba(X_test)[0]

    order = sorted(probs, reverse=True)
    confidence = order[0]
    margin = order[0] - order[1] if len(order) > 1 else order[0]
    tag = model.predict(X_test)[0]

    return tag, confidence, margin

# Get response
def get_response(tag):
    for intent in data["intents"]:
        if intent["tag"] == tag:
            return random.choice(intent["responses"])
    
    return "Sorry, I didn't understand that."

if __name__ == "__main__":
    while True:
        msg = input("You: ")
        tag, _, _ = predict_intent(msg)
        print("Bot:", get_response(tag))