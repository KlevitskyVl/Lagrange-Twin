from io import BytesIO

from app.ml.ai import client


def transcribe_voice(file: BytesIO) -> str:
    audio_bytes = file.getvalue()
    transcript = client.audio.transcriptions.create(
        model="gpt-4o-transcribe",
        file=("voice.ogg", audio_bytes, "audio/ogg"),
    )
    return transcript.text