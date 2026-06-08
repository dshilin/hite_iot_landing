from flask import Flask, render_template, request, jsonify
from datetime import datetime
import json
import os

app = Flask(__name__)

# ─── Google Sheets (опционально) ──────────────────────────────────────────────
# Чтобы включить, сделай:
#   1. Создай сервисный аккаунт в Google Cloud Console
#   2. Скачай JSON-ключ и сохрани как service-account.json
#   3. Создай Google Таблицу и открой доступ сервисному email
#   4. Укажи имя таблицы в переменной SHEET_NAME
#
# Если service-account.json нет — заявки сохраняются в файл orders.json

SHEET_NAME = os.getenv("SHEET_NAME", "Умный дом — заявки")

def save_to_sheet(data: list) -> bool:
    try:
        import gspread
        from google.oauth2.service_account import Credentials

        scope = [
            "https://spreadsheets.google.com/feeds",
            "https://www.googleapis.com/auth/drive",
        ]
        creds = Credentials.from_service_account_file(
            "service-account.json", scopes=scope
        )
        client = gspread.authorize(creds)
        sheet = client.open(SHEET_NAME).sheet1
        sheet.append_row(data)
        return True

    except Exception as e:
        print(f"[Google Sheets] Ошибка: {e}")
        return False


def save_to_file(data: list) -> bool:
    """Резервное сохранение в файл, если Google Sheets не настроен."""
    try:
        rows = []
        if os.path.exists("orders.json"):
            with open("orders.json", "r", encoding="utf-8") as f:
                rows = json.load(f)
        rows.append(
            {
                "timestamp": datetime.now().isoformat(),
                "name": data[0],
                "phone": data[1],
                "area": data[2],
                "package": data[3],
                "options": data[4],
                "total": data[5],
            }
        )
        with open("orders.json", "w", encoding="utf-8") as f:
            json.dump(rows, f, ensure_ascii=False, indent=2)
        return True

    except Exception as e:
        print(f"[File] Ошибка: {e}")
        return False


# ─── Маршруты ─────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/submit", methods=["POST"])
def submit():
    body = request.get_json(force=True)

    name = (body.get("name") or "").strip()
    phone = (body.get("phone") or "").strip()
    area = (body.get("area") or "")
    package = (body.get("package") or "")
    options = (body.get("options") or "")
    total = (body.get("total") or "")

    if not name or not phone:
        return jsonify({"ok": False, "error": "Имя и телефон обязательны"}), 400

    row = [name, phone, area, package, options, total, datetime.now().isoformat()]

    # Сначала пробуем Google Sheets, если нет ключа — сохраняем в файл
    sheet_ok = False
    if os.path.exists("service-account.json"):
        sheet_ok = save_to_sheet(row)

    file_ok = save_to_file(row)

    if sheet_ok or file_ok:
        return jsonify({"ok": True})

    return jsonify({"ok": False, "error": "Не удалось сохранить заявку"}), 500


if __name__ == "__main__":
    app.run(debug=True)
