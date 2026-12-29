
import os
import sqlite3
import smtplib

from email.message import EmailMessage
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

app = Flask(__name__)
DATABASE = "incandace.db"

# AI
api_key = os.getenv("OPENAI_API_KEY")
model = os.getenv("OPENAI_MODEL")

ai = OpenAI(api_key=api_key) if api_key else None

# EMAIL NOTIFICATIONS
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_APP_PASSWORD = os.getenv("SMTP_APP_PASSWORD")
OWNER_EMAIL = os.getenv("OWNER_EMAIL")

# PRODUCTS
PRODUCTS = {
    "card_pack": {
        "name": "Card Packs",
        "price": 5.00,
        "edition": "STANDARD",
        "description": "Standard Inc & Ace trading cards."
    },

    "pro_card_pack": {
        "name": "Pro Card Packs",
        "price": 15.00,
        "edition": "PRO",
        "description": "Premium PRO Inc & Ace trading cards."
    }
}


def database():
    con = sqlite3.connect(DATABASE)
    con.row_factory = sqlite3.Row
    return con


def setup():
    con = database()

    con.execute("""
        CREATE TABLE IF NOT EXISTS cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            edition TEXT NOT NULL,
            hp INTEGER NOT NULL,
            card_type TEXT NOT NULL,
            attack1 TEXT NOT NULL,
            damage1 INTEGER NOT NULL,
            attack2 TEXT NOT NULL,
            damage2 INTEGER NOT NULL,
            artwork TEXT NOT NULL,
            custom INTEGER DEFAULT 1
        )
    """)

    con.commit()
    con.close()


def send_order_alert(customer_phone, product_name):
    """
    Call only after a payment provider has
    verified a successful payment.
    """

    if not all([
        SMTP_EMAIL,
        SMTP_APP_PASSWORD,
        OWNER_EMAIL
    ]):
        app.logger.error("Email settings are incomplete.")
        return False

    message = EmailMessage()

    message["Subject"] = f"New Inc & Ace order: {product_name}"
    message["From"] = SMTP_EMAIL
    message["To"] = OWNER_EMAIL

    message.set_content(
        "Hey, Cooper!\n\n"
        "You just got a customer!\n\n"
        f"Their number's {customer_phone}\n"
        f"They just bought {product_name}!\n\n"
        "Inc & Ace Order Notification"
    )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as server:
            server.login(SMTP_EMAIL, SMTP_APP_PASSWORD)
            server.send_message(message)

        return True

    except Exception:
        app.logger.exception("Order email failed.")
        return False


@app.route("/")
def home():
    return render_template("index.html")


@app.route("/studio")
def studio():
    return render_template("studio.html")


@app.route("/api/products")
def get_products():
    return jsonify(PRODUCTS)


@app.route("/api/cards", methods=["GET"])
def get_cards():
    con = database()

    cards = con.execute(
        "SELECT * FROM cards ORDER BY id DESC"
    ).fetchall()

    con.close()

    return jsonify([dict(card) for card in cards])


@app.route("/api/cards", methods=["POST"])
def save_card():
    data = request.get_json(silent=True) or {}

    name = str(data.get("name", "")).strip()[:28]
    edition = str(data.get("edition", "STANDARD")).upper()

    card_type = str(data.get("type", "Normal"))[:20]
    attack1 = str(data.get("attack1", "Attack"))[:30]
    attack2 = str(data.get("attack2", "Attack"))[:30]

    try:
        hp = int(data.get("hp", 10))
        damage1 = int(data.get("damage1", 0))
        damage2 = int(data.get("damage2", 0))
    except (ValueError, TypeError):
        return jsonify({"error": "Invalid card numbers."}), 400

    artwork = data.get("artwork", "")

    if edition not in ("STANDARD", "PRO"):
        return jsonify({"error": "Invalid edition."}), 400

    minimum = 100 if edition == "PRO" else 10

    if not minimum <= hp <= 9999:
        return jsonify({
            "error": f"{edition} cards need at least {minimum} HP."
        }), 400

    if damage1 < 0 or damage2 < 0:
        return jsonify({"error": "Damage cannot be negative."}), 400

    if not name:
        return jsonify({"error": "Your card needs a name."}), 400

    if not isinstance(artwork, str):
        return jsonify({"error": "Invalid artwork."}), 400

    if not artwork.startswith("data:image/png;base64,"):
        return jsonify({"error": "Invalid artwork."}), 400

    if len(artwork) > 500000:
        return jsonify({"error": "Artwork is too large."}), 400

    con = database()

    cursor = con.execute("""
        INSERT INTO cards (
            name, edition, hp, card_type,
            attack1, damage1, attack2, damage2,
            artwork, custom
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
    """, (
        name, edition, hp, card_type,
        attack1, damage1, attack2, damage2,
        artwork
    ))

    card_id = cursor.lastrowid

    con.commit()
    con.close()

    return jsonify({
        "success": True,
        "id": card_id,
        "message": "Your custom card has been saved!"
    })


@app.route("/api/blob", methods=["POST"])
def blob():
    if not ai or not model:
        return jsonify({
            "reply": "Blob needs an AI connection configured on the server."
        }), 503

    data = request.get_json(silent=True) or {}
    message = str(data.get("message", ""))[:2000]

    if not message.strip():
        return jsonify({"reply": "Give me a card idea!"}), 400

    try:
        response = ai.responses.create(
            model=model,
            instructions=(
                "You are Blob, the creative assistant for Inc & Ace. "
                "Help design original pixel-art trading cards. "
                "Suggest names, types, HP, attacks, damage and artwork ideas. "
                "There are only STANDARD and PRO editions. "
                "STANDARD minimum HP is 10. "
                "PRO minimum HP is 100. "
                "Keep your ideas fun and concise."
            ),
            input=message
        )

        return jsonify({"reply": response.output_text})

    except Exception:
        app.logger.exception("Blob request failed")

        return jsonify({
            "reply": "Blob couldn't connect right now. Try again later!"
        }), 500


setup()

if __name__ == "__main__":
    app.run(debug=True)
