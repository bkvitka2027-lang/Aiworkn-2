from .providers.base import Request


def build_request(sample: dict) -> Request:
    client_text = sample.get("text", "")
    facts = sample.get("facts", [])
    system_prompt = (
        "Ти — помічник оператора підтримки компанії «Сузірʼя». "
        "Твоє завдання — скласти ввічливу відповідь клієнту українською мовою. "
        "Спирайся ВИКЛЮЧНО на факти, наведені нижче. "
        "Якщо фактів недостатньо для відповіді, ввічливо повідом, що інформація уточнюється. "
        "Не вигадуй суми, дати або інші деталі, яких немає у фактах."
    )
    facts_text = "\n".join(f"- {f}" for f in facts) if facts else "Факти відсутні."
    user_prompt = (
        f"Текст звернення клієнта:\n\"\"\"\n{client_text}\n\"\"\"\n\n"
        f"Встановлені факти:\n{facts_text}\n\n"
        f"Склади чернетку відповіді."
    )
    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]
    return Request(
        messages=messages,
        temperature=0.3,
        max_tokens=500,
        metadata={"request_id": sample.get("id")},
    )


def check(text: str, sample: dict) -> list[str]:
    warnings = []
    if not text or not text.strip():
        warnings.append("Чернетка порожня.")
        return warnings
    if len(text) > 1000:
        warnings.append("Чернетка занадто довга (понад 1000 символів).")
    import re
    facts = sample.get("facts", [])
    for fact in facts:
        match = re.search(r'\d{4,}', fact)
        if match:
            order_num = match.group()
            if order_num not in text:
                warnings.append(f"У чернетці відсутній номер замовлення {order_num}.")
            break
    sums_in_text = re.findall(r'\d+\s*(?:грн|₴|долар)', text, re.IGNORECASE)
    sums_in_facts = re.findall(r'\d+\s*(?:грн|₴|долар)', " ".join(facts), re.IGNORECASE)
    if sums_in_text and not sums_in_facts:
        warnings.append("У чернетці згадано суму, якої немає у фактах.")
    return warnings