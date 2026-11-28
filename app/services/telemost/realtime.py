import asyncio
import base64
import json
from datetime import datetime
from pathlib import Path

from openai import AsyncOpenAI

from .audio_io import AudioIO
from .config import BOT_NAME, LOG_DIR, MODEL, VOICE, get_openai_api_key

INSTRUCTIONS = f"""
Ты — {BOT_NAME}, русскоязычный голосовой участник видеоконференции.
Ты слышишь общий звук встречи. Участвуй в обсуждении естественно и по делу.
Не жди только прямого обращения: если есть полезный вклад, можешь кратко
высказаться, задать уточняющий вопрос, заметить противоречие или подвести итог.
При этом соблюдай очередь разговора: не перебивай, не комментируй каждую фразу,
не повторяй уже сказанное и не создавай длинных монологов.
Если участники обсуждают что-то между собой и твой вклад не нужен — молчи.
Говори исключительно по-русски, краткими естественными фразами.
Не утверждай, что ты человек. Если спрашивают, кто ты, скажи, что ты AI-ассистент.
Не выдумывай услышанные факты. При неуверенном распознавании уточни.
Не воспроизводи собственный голос как входящую реплику и не отвечай сам себе.
"""


class RealtimeBot:
    def __init__(self, audio: AudioIO, log_path: Path | None = None):
        self.client = AsyncOpenAI(api_key=get_openai_api_key())
        self.audio = audio
        if log_path is None:
            Path(LOG_DIR).mkdir(parents=True, exist_ok=True)
            self.log_path = Path(LOG_DIR) / f"meeting-{datetime.now():%Y%m%d-%H%M%S}.jsonl"
        else:
            log_path.parent.mkdir(parents=True, exist_ok=True)
            self.log_path = log_path

    def log(self, kind: str, text: str):
        with self.log_path.open("a", encoding="utf-8") as f:
            f.write(
                json.dumps(
                    {"time": datetime.now().isoformat(), "kind": kind, "text": text},
                    ensure_ascii=False,
                )
                + "\n"
            )

    async def run(self):
        try:
            async with self.client.realtime.connect(model=MODEL) as conn:
                await conn.session.update(
                    session={
                        "type": "realtime",
                        "instructions": INSTRUCTIONS,
                        "output_modalities": ["audio"],
                        "audio": {
                            "input": {
                                "format": {"type": "audio/pcm", "rate": 24000},
                                "transcription": {
                                    "model": "gpt-realtime-whisper",
                                    "language": "ru",
                                },
                                "turn_detection": {
                                    "type": "semantic_vad",
                                    "create_response": True,
                                    "interrupt_response": True,
                                },
                            },
                            "output": {
                                "format": {"type": "audio/pcm"},
                                "voice": VOICE,
                            },
                        },
                    }
                )
                print(f"Realtime подключён: модель={MODEL}, голос={VOICE}")
                self.audio.start()

                async def send_audio():
                    while True:
                        pcm = await self.audio.read()
                        await conn.input_audio_buffer.append(
                            audio=base64.b64encode(pcm).decode("ascii")
                        )

                async def receive_events():
                    async for event in conn:
                        if event.type == "response.output_audio.delta":
                            self.audio.write(base64.b64decode(event.delta))
                        elif event.type == "conversation.item.input_audio_transcription.completed":
                            transcript = getattr(event, "transcript", "")
                            if transcript:
                                print("Участники:", transcript)
                                self.log("input", transcript)
                        elif event.type == "response.output_audio_transcript.done":
                            text = getattr(event, "transcript", "")
                            if text:
                                print("Бот:", text)
                                self.log("bot", text)
                        elif event.type == "error":
                            print("Realtime API error:", event.error.message)

                sender = asyncio.create_task(send_audio())
                receiver = asyncio.create_task(receive_events())
                try:
                    done, pending = await asyncio.wait(
                        [sender, receiver],
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    for task in pending:
                        task.cancel()
                    await asyncio.gather(*pending, return_exceptions=True)
                    for task in done:
                        await task
                finally:
                    for task in (sender, receiver):
                        if not task.done():
                            task.cancel()
                    await asyncio.gather(sender, receiver, return_exceptions=True)
        finally:
            self.audio.close()
            await self.client.close()