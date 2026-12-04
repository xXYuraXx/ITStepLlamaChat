import os
import sys
from pathlib import Path
import requests
import telebot
from dotenv import load_dotenv

# Load .env from project root (parent of telegram_bot/)
ROOT_DIR = Path(__file__).resolve().parent.parent
load_dotenv(ROOT_DIR / ".env")

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.getenv("GROQ_KEY")
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
MODEL_NAME = "openai/gpt-oss-120b"
SYSTEM_PROMPT = "You are a helpful assistant that answers in Ukrainian. Be concise."
MAX_HISTORY_MESSAGES = 20
TELEGRAM_MAX_LEN = 4096

if not TELEGRAM_BOT_TOKEN:
    print(
        "Помилка: не знайдено TELEGRAM_BOT_TOKEN у файлі .env.\n"
        "Отримайте токен у @BotFather в Telegram та додайте рядок:\n"
        'TELEGRAM_BOT_TOKEN="your_token_here"',
        file=sys.stderr,
    )
    sys.exit(1)

if not GROQ_API_KEY:
    print(
        "Помилка: не знайдено GROQ_KEY у файлі .env.",
        file=sys.stderr,
    )
    sys.exit(1)

bot = telebot.TeleBot(TELEGRAM_BOT_TOKEN)
chat_histories: dict[int, list[dict[str, str]]] = {}


def get_ai_response(history: list[dict[str, str]]) -> str:
    """Send conversation history to Groq API and return the assistant reply."""
    headers = {
        "Authorization": f"Bearer {GROQ_API_KEY}",
        "Content-Type": "application/json",
    }
    messages = [{"role": "system", "content": SYSTEM_PROMPT}, *history]
    data = {
        "model": MODEL_NAME,
        "messages": messages,
        "temperature": 0.7,
    }

    try:
        response = requests.post(GROQ_URL, headers=headers, json=data, timeout=60)
        if response.status_code == 200:
            result = response.json()
            return result["choices"][0]["message"]["content"]
        return f"Помилка сервера ({response.status_code}). Перевірте GROQ_KEY."
    except requests.RequestException as exc:
        return f"Помилка з'єднання з сервером: {exc}"
    except (KeyError, IndexError, ValueError) as exc:
        return f"Помилка обробки відповіді: {exc}"


def send_long_message(chat_id: int, text: str) -> None:
    """Split text into Telegram-safe chunks and send them."""
    if not text:
        bot.send_message(chat_id, "Порожня відповідь від моделі.")
        return

    for start in range(0, len(text), TELEGRAM_MAX_LEN):
        bot.send_message(chat_id, text[start : start + TELEGRAM_MAX_LEN])


def end_chat(chat_id: int) -> None:
    """Clear chat history and send farewell message."""
    chat_histories.pop(chat_id, None)
    bot.send_message(
        chat_id,
        "До побачення! Чат завершено та історію очищено.\n"
        "Напишіть /start або нове повідомлення, щоб почати знову.",
    )


@bot.message_handler(commands=["start"])
def handle_start(message: telebot.types.Message) -> None:
    chat_histories.pop(message.chat.id, None)
    bot.send_message(
        message.chat.id,
        "Вітаю! Я AI-бот на базі Groq LLM.\n"
        "Напишіть будь-яке запитання, і я відповім.\n"
        "Щоб завершити чат і очистити історію, надішліть «Bye» або /bye.",
    )


@bot.message_handler(commands=["help"])
def handle_help(message: telebot.types.Message) -> None:
    bot.send_message(
        message.chat.id,
        "Доступні команди:\n"
        "/start — почати новий чат\n"
        "/bye або Bye — завершити чат і очистити історію\n"
        "/help — показати цю довідку",
    )


@bot.message_handler(commands=["bye"])
def handle_bye_command(message: telebot.types.Message) -> None:
    end_chat(message.chat.id)


@bot.message_handler(content_types=["text"])
def handle_text(message: telebot.types.Message) -> None:
    user_text = (message.text or "").strip()
    if not user_text:
        return

    if user_text.lower() == "bye":
        end_chat(message.chat.id)
        return

    chat_id = message.chat.id
    history = chat_histories.setdefault(chat_id, [])
    history.append({"role": "user", "content": user_text})
    if len(history) > MAX_HISTORY_MESSAGES:
        history[:] = history[-MAX_HISTORY_MESSAGES:]

    bot.send_chat_action(chat_id, "typing")
    reply = get_ai_response(history)

    history.append({"role": "assistant", "content": reply})
    if len(history) > MAX_HISTORY_MESSAGES:
        history[:] = history[-MAX_HISTORY_MESSAGES:]

    send_long_message(chat_id, reply)


if __name__ == "__main__":
    print("Telegram bot started. Press Ctrl+C to stop.")
    bot.infinity_polling(skip_pending=True)
