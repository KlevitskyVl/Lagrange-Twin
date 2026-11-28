from io import BytesIO
from ai import client

def transcribe_voice(file: BytesIO):
    audio_bytes = file.getvalue()
    transcript = client.audio.transcriptions.create(
        model="gpt-transcribe",
        file=("voice.ogg", audio_bytes, "audio/ogg")
    )

    return transcript.text


