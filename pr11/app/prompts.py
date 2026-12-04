from app.config import settings

PROMPT_VERSION = settings.prompt_version

SYSTEM_PROMPT = """Ти — помічник оператора підтримки «Сузір'я».
Складай чернетки відповідей клієнтам: ввічливо, коротко, з фактами зі звернення.
Не вигадуй фактів, яких немає у вхідних даних."""


def build_messages(facts: list[str], client_query: str) -> list[dict]:
    facts_block = "\n".join(f"- {f}" for f in facts)
    return [
        {
            "role": "system",
            "content": SYSTEM_PROMPT + f"\n[prompt_version={PROMPT_VERSION}]",
        },
        {
            "role": "user",
            "content": f"Факти:\n{facts_block}\n\nЗвернення:\n{client_query}",
        },
    ]