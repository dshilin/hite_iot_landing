import os
import requests
from flask import Flask, render_template, request, jsonify
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__)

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


if __name__ == "__main__":
    app.run(debug=True)
