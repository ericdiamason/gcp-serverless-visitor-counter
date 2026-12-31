import os

from flask import Flask, jsonify
from google.cloud import firestore

app = Flask(__name__)
db = firestore.Client()
COUNTER = db.collection("metrics").document("counter")


@app.after_request
def no_store(response):
    # The count must be live on every call, so no cache layer may keep a copy.
    response.headers["Cache-Control"] = "no-store"
    return response


@app.route("/")
@app.route("/api")
def get_count():
    try:
        # One atomic write creates the document if missing and increments it,
        # so concurrent requests cannot overwrite each other.
        COUNTER.set({"count": firestore.Increment(1)}, merge=True)
        count = COUNTER.get().to_dict().get("count", 0)
        return jsonify({"status": "success", "visitor_count": count})
    except Exception:
        app.logger.exception("counter update failed")
        return jsonify({"status": "error", "message": "internal error"}), 500


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 8080)))
