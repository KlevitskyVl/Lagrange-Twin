from app.ml.ai import client


def summarize(text: str) -> str:
    res = client.responses.create(
        model="gpt-4.1-mini",
        input=f"""
Summarize the following text concisely.
Keep the main points and important details.
Do not add information that is not present.

Text:
{text}
""",
    )
    return res.output_text