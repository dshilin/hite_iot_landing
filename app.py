import os
import json
import time
import threading
import requests
from datetime import datetime
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

# Файлы для хранения данных
FAVORITES_FILE = "favorites.json"
SCHEDULED_FILE = "scheduled_posts.json"

# VK API
VK_API_KEY = os.getenv("vk_api_key")
VK_GROUP_ID = os.getenv("vk_group_id")

# ─── Вспомогательные функции для работы с JSON-файлами ─────────────────────

def load_json(path, default=None):
    if default is None:
        default = []
    try:
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

# ─── Публикация в VK ──────────────────────────────────────────────────────

def publish_to_vk(post_text):
    """Публикует пост на стене сообщества VK. Возвращает (ok, post_id/error)."""
    if not VK_API_KEY or not VK_GROUP_ID:
        return False, "Не заданы VK_API_KEY или VK_GROUP_ID в .env"

    url = "https://api.vk.com/method/wall.post"
    params = {
        "owner_id": f"-{VK_GROUP_ID}",
        "message": post_text,
        "access_token": VK_API_KEY,
        "v": "5.199",
    }
    try:
        resp = requests.post(url, params=params, timeout=30)
        data = resp.json()
        if "error" in data:
            return False, data["error"].get("error_msg", "Ошибка VK API")
        post_id = data["response"]["post_id"]
        return True, post_id
    except Exception as e:
        return False, str(e)

# ─── Фоновый планировщик отложенных постов ───────────────────────────────

def scheduled_posts_worker():
    """Каждые 30 секунд проверяет, не пора ли опубликовать отложенный пост."""
    while True:
        try:
            posts = load_json(SCHEDULED_FILE)
            now = datetime.now().isoformat()
            remaining = []
            published = []
            for post in posts:
                if post["publish_at"] <= now:
                    ok, result = publish_to_vk(post["text"])
                    if ok:
                        post["published"] = True
                        post["published_at"] = now
                        post["vk_post_id"] = result
                    else:
                        post["error"] = result
                    published.append(post)
                else:
                    remaining.append(post)

            if published:
                save_json(SCHEDULED_FILE, remaining)
        except Exception:
            pass
        time.sleep(30)

# Запускаем планировщик в фоновом потоке
threading.Thread(target=scheduled_posts_worker, daemon=True).start()

# =============================================================================
# VseGPT
# ------
# Документация: https://vsegpt.ru
# Авторизация: Bearer-токен через заголовок Authorization (OpenAI-совместимо)
# =============================================================================
API_KEY = os.getenv("VSEGPT_API_KEY")
API_URL  = "https://api.vsegpt.ru/v1/chat/completions"
LLM_MODEL = "gpt-4o-mini"  # можно заменить на gpt-4o-mini, openai/gpt-4o-mini и т.д.

# =============================================================================
# Данные авторов блога
# Взято из ветки blog. При необходимости — дополни или измени стиль автора.
# =============================================================================
AUTHORS = {
    "aleksey": {
        "name": "Алексей Кузнецов",
        "role": "Инженер по умному освещению",
        "expertise": (
            "Специализируется на беспроводных системах освещения. "
            "За плечами — 50+ реализованных проектов. Убеждён, что правильный свет "
            "может изменить любое пространство."
        ),
        "style": (
            "Пишет технически точно, но доступно. Любит объяснять сложные вещи "
            "на понятных примерах. Часто использует метафоры, связанные со светом. "
            "Статьи структурны: от проблемы — к решению, с конкретными шагами."
        ),
    },
    "ekaterina": {
        "name": "Екатерина Морозова",
        "role": "Ведущий проектировщик Smart Home",
        "expertise": (
            "Проектирует умные дома уже 8 лет. Разработала более 100 проектов "
            "автоматизации для квартир и загородных домов. Знает, как сделать "
            "технологии незаметными и удобными."
        ),
        "style": (
            "Пишет человечно и тепло, с фокусом на сценариях использования и "
            "пользе для реальных людей. Рассказывает истории клиентов. "
            "В статьях много примеров из жизни, акцент на комфорте и экономии."
        ),
    },
    "dmitry": {
        "name": "Дмитрий Волков",
        "role": "Эксперт по беспроводным технологиям",
        "expertise": (
            "Исследует рынок IoT и беспроводных протоколов. Помогает выбирать "
            "надёжные решения, которые не устареют через год. Автор курса по "
            "современным стандартам умного дома."
        ),
        "style": (
            "Пишет аналитично, со сравнениями и рейтингами. Хорошо объясняет "
            "разницу между технологиями. Любит цифры, таблицы и чёткие "
            "рекомендации. Стиль — уверенный, экспертный, но без занудства."
        ),
    },
}

# Доступные настроения поста
MOODS = {
    "professional": "Деловой",
    "friendly":     "Дружеский",
    "energetic":    "Энергичный",
    "minimalist":   "Минималистичный",
}

# ─── Системные промпты для каждого настроения ────────────────────────────────
# Каждый промпт задаёт тон, длину, стиль заголовка и количество эмодзи.
# В промпт подставляется автор (имя, роль, экспертиза, стиль).
# Подробнее — в файле voice.md.
# =============================================================================
def build_system_prompt(author_key: str, mood: str) -> str:
    """Собирает system prompt на основе автора и настроения."""
    author = AUTHORS.get(author_key, AUTHORS["aleksey"])

    # Базовая инструкция с автором
    base = (
        f"Ты — {author['name']}, {author['role']}.\n"
        f"Экспертиза: {author['expertise']}\n"
        f"Стиль: {author['style']}\n"
    )

    # Настройки тона для каждого настроения
    mood_settings = {
        "professional": (
            "Тон — деловой, аргументированный, со структурой. "
            "Длина: 5–8 предложений. Эмодзи: 1–2, только в подписи. "
            "Заголовок: жирный, отражает суть."
        ),
        "friendly": (
            "Тон — дружеский, с личным обращением, доверительный. "
            "Длина: 5–8 предложений. Эмодзи: 3–4. "
            "Заголовок: жирный, с приветствием."
        ),
        "energetic": (
            "Тон — энергичный, динамичный, побуждающий к действию. "
            "Длина: 8–12 предложений. Эмодзи: 5–7. "
            "Заголовок: броский, с эмодзи и жирным шрифтом."
        ),
        "minimalist": (
            "Тон — минималистичный, только суть без лишних слов. "
            "Длина: 3–5 предложений. Эмодзи: 0–1. "
            "Заголовок: короткий, жирный."
        ),
    }

    settings = mood_settings.get(mood, mood_settings["professional"])

    return (
        f"{base}\n"
        f"Напиши пост для блога на тему умного дома и беспроводных технологий. "
        f"{settings}\n"
        f"Пост должен быть оригинальным, соответствовать твоему стилю и экспертизе. "
        f"Не упоминай, что ты ИИ — пиши как живой автор."
    )

# =============================================================================


def generate_post_via_llm(topic: str, idea: str, author: str, mood: str) -> str:
    """
    Отправляет запрос к VseGPT.
    Принимает тему, основную мысль, автора и настроение.
    Возвращает сгенерированный текст поста.
    """
    if not API_KEY:
        raise RuntimeError("API_KEY не задан. Укажи ключ в .env как VSEGPT_API_KEY")

    system_prompt = build_system_prompt(author, mood)

    user_prompt = (
        f"Тема поста: {topic or 'Не указана'}\n"
        f"Основная мысль: {idea}\n\n"
        f"Напиши пост для блога, используя указанную тему и основную мысль."
    )

    payload = {
        "model": LLM_MODEL,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        "temperature": 0.8,
        "max_tokens": 600,
    }

    headers = {
        "Authorization": f"Bearer {API_KEY}",
        "Content-Type": "application/json",
    }

    resp = requests.post(API_URL, json=payload, headers=headers, timeout=60)
    resp.raise_for_status()
    data = resp.json()

    message = data["choices"][0]["message"]["content"]
    return message.strip()


# ─── Маршруты ─────────────────────────────────────────────────────────────────


@app.route("/")
def index():
    """Главная страница — генератор постов для блога."""
    return render_template("index.html", moods=MOODS, authors=AUTHORS)


@app.route("/api/generate", methods=["POST"])
def generate():
    """
    Генерация поста через LLM (VseGPT).
    Принимает JSON: topic, idea (обязательно), author, mood.
    Возвращает JSON: ok + post или error.
    """
    body = request.get_json(force=True)
    idea = (body.get("idea") or "").strip()

    # Основная мысль обязательна
    if not idea:
        return jsonify({"ok": False, "error": "Заполните основную мысль поста"}), 400

    topic = (body.get("topic") or "").strip()
    author = body.get("author", "aleksey")
    mood = body.get("mood", "professional")

    # Проверка, что автор существует
    if author not in AUTHORS:
        author = "aleksey"

    try:
        post = generate_post_via_llm(topic, idea, author, mood)
        return jsonify({"ok": True, "post": post})
    except requests.HTTPError as e:
        detail = ""
        try:
            detail = e.response.json()
        except Exception:
            detail = e.response.text[:200]
        return jsonify({"ok": False, "error": f"Ошибка API: {detail}"}), 502
    except requests.Timeout:
        return jsonify({"ok": False, "error": "Тайм-аут при обращении к LLM. Попробуйте ещё раз."}), 504
    except Exception as e:
        return jsonify({"ok": False, "error": f"Ошибка: {str(e)}"}), 500


# ─── Публикация поста в VK ──────────────────────────────────────────────────

@app.route("/api/publish", methods=["POST"])
def publish():
    """Публикует сгенерированный пост в сообществе VK."""
    body = request.get_json(force=True)
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "Нет текста поста"}), 400

    ok, result = publish_to_vk(text)
    if ok:
        return jsonify({"ok": True, "post_id": result})
    return jsonify({"ok": False, "error": result}), 502


# ─── Отложенная публикация ──────────────────────────────────────────────────

@app.route("/api/schedule", methods=["POST"])
def schedule():
    """Сохраняет пост для отложенной публикации."""
    body = request.get_json(force=True)
    text = (body.get("text") or "").strip()
    publish_at = (body.get("publish_at") or "").strip()

    if not text:
        return jsonify({"ok": False, "error": "Нет текста поста"}), 400
    if not publish_at:
        return jsonify({"ok": False, "error": "Укажите время публикации"}), 400

    try:
        parsed = datetime.fromisoformat(publish_at)
        if parsed <= datetime.now():
            return jsonify({"ok": False, "error": "Время публикации должно быть в будущем"}), 400
    except ValueError:
        return jsonify({"ok": False, "error": "Неверный формат даты/времени"}), 400

    posts = load_json(SCHEDULED_FILE)
    entry = {
        "id": len(posts) + 1,
        "text": text,
        "publish_at": publish_at,
        "created_at": datetime.now().isoformat(),
        "published": False,
    }
    posts.append(entry)
    save_json(SCHEDULED_FILE, posts)
    return jsonify({"ok": True, "scheduled": entry})


@app.route("/api/scheduled", methods=["GET"])
def get_scheduled():
    """Возвращает список отложенных постов."""
    posts = load_json(SCHEDULED_FILE)
    return jsonify({"ok": True, "posts": posts})


# ─── Избранное ──────────────────────────────────────────────────────────────

@app.route("/api/favorites", methods=["GET"])
def get_favorites():
    """Возвращает список избранных постов."""
    items = load_json(FAVORITES_FILE)
    return jsonify({"ok": True, "favorites": items})


@app.route("/api/favorites", methods=["POST"])
def add_favorite():
    """Добавляет пост в избранное."""
    body = request.get_json(force=True)
    text = (body.get("text") or "").strip()
    if not text:
        return jsonify({"ok": False, "error": "Нет текста поста"}), 400

    items = load_json(FAVORITES_FILE)
    entry = {
        "id": (items[-1]["id"] + 1) if items else 1,
        "text": text,
        "topic": body.get("topic", ""),
        "author": body.get("author", ""),
        "created_at": datetime.now().isoformat(),
    }
    items.append(entry)
    save_json(FAVORITES_FILE, items)
    return jsonify({"ok": True, "favorite": entry}), 201


@app.route("/api/favorites/<int:fav_id>", methods=["DELETE"])
def delete_favorite(fav_id):
    """Удаляет пост из избранного."""
    items = load_json(FAVORITES_FILE)
    filtered = [i for i in items if i["id"] != fav_id]
    if len(filtered) == len(items):
        return jsonify({"ok": False, "error": "Пост не найден"}), 404
    save_json(FAVORITES_FILE, filtered)
    return jsonify({"ok": True})


if __name__ == "__main__":
    app.run(debug=True)
