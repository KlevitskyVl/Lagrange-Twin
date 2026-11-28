import os
from dotenv import load_dotenv

load_dotenv()

def required(name: str) -> str:
    value = os.getenv(name, "").strip()
    if not value or value == "replace_me":
        raise RuntimeError(f"Заполни {name} в .env")
    return value

OPENAI_API_KEY = required("OPENAI_API_KEY")
MODEL = os.getenv("OPENAI_REALTIME_MODEL", "gpt-realtime-2.1")
VOICE = os.getenv("OPENAI_REALTIME_VOICE", "marin")
INPUT_DEVICE = os.getenv("AUDIO_INPUT_DEVICE", "telemost_ai_out.monitor")
OUTPUT_DEVICE = os.getenv("AUDIO_OUTPUT_DEVICE", "telemost_bot_mic")
SAMPLE_RATE = int(os.getenv("SAMPLE_RATE", "24000"))
CHANNELS = int(os.getenv("CHANNELS", "1"))
LOG_DIR = os.getenv("LOG_DIR", "logs")
BOT_NAME = os.getenv("BOT_NAME", "AI Assistant")
LANGCHAIN_ENABLED = os.getenv("LANGCHAIN_ENABLED", "false").lower() == "true"
LANGCHAIN_MODEL = os.getenv("LANGCHAIN_MODEL", "gpt-4.1-mini")
