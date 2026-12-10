import re


NEGATIVE = (
    "đừng",
    "chớ",
    "không được",
    "không bật",
    "không tắt",
    "không tăng",
    "không giảm",
    "không muốn bật",
    "không muốn tắt"
)

BLOCKED = (
    "hôm qua",
    "ngày mai",
    "ngoài đường"
)

LEVELS = {
    "một": 1,
    "hai": 2,
    "ba": 3,
    "1": 1,
    "2": 2,
    "3": 3
}

ALIASES = {
    "bật cái quạt": "bật quạt",
    "tắt cái quạt": "tắt quạt",
    "dừng quạt": "tắt quạt"
}

SEMANTIC = {
    "trời nóng quá": "FAN_ON",
    "trời lạnh quá": "FAN_OFF"
}

DOMAIN_HINTS = (
    "quạt", "gió", "nóng", "lạnh", "mát",
    "oi bức", "ngột ngạt", "bí bách",
    "đèn", "tối", "sáng", "chói",
    "nhìn", "nhiệt độ", "độ ẩm",
    "bao nhiêu độ"
)

SLEEP_WORDS = {
    "nghỉ đi",
    "trợ lý nghỉ đi",
    "ngừng nghe",
    "dừng nghe",
    "tạm biệt trợ lý",
    "trợ lý nghĩ đi",
    "trợ lý nghỉ ngơi đi",
    "trợ lý dừng nghe",
    "trợ lý thôi nghe nhé",
    "trợ lý nghỉ nhé",
    "em nghỉ đi",
    "nghỉ ngơi đi",
    "ngừng nghe đi",
    "dừng nghe đi",
    "thôi nghe nhé",
    "tạm biệt",
    "tạm biệt nhé",
    "tạm biệt nha",
    "chào tạm biệt",
    "chào nhé",
    "hẹn gặp lại",
    "bye",
    "goodbye",
    "kết thúc phiên",
    "kết thúc đi",
    "tắt trợ lý",
    "đi ngủ đi",
    "ngủ đi nhé"
}

WAKE_WORDS = {
    "trợ lý",
    "trợ lý ơi",
    "trợ lí",
    "hello",
    "hi",
    "xin chào",
    "chào trợ lý",
    "chào em",
    "chào bạn",
    "chào bạn ơi",
    "chào bạn nhé",
    "chào bạn nha",
    "chào bạn ạ",
    "em yêu ơi"
}


def reject(reason):
    return "", "REJECTED", reason


def get_level(text):
    match = re.search(
        r"\b(?:cấp|mức)\s+(một|hai|ba|1|2|3)$",
        text
    )

    if match:
        return LEVELS[match.group(1)]

    return None


def strict_agreement(text, intent):
    if intent.startswith("FAN_LEVEL_"):
        match = re.fullmatch(
            r"(?:bật )?quạt (?:cấp|mức) "
            r"(một|hai|ba|1|2|3)(?: đi| nhé)?",
            text
        )

        if not match:
            return False

        level = LEVELS[match.group(1)]

        return intent == f"FAN_LEVEL_{level}"

    if intent == "FAN_ON":
        return bool(re.fullmatch(
            r"bật (?:cái )?quạt(?: lên| đi| nhé)?",
            text
        ))

    if intent == "FAN_OFF":
        return bool(re.fullmatch(
            r"(?:tắt|dừng|ngắt) (?:cái )?quạt(?: đi| nhé)?",
            text
        ))

    return False


def decide(
    zip_text,
    vosk_text,
    confidence,
    direct,
    predict,
    resolve_context=None,
    mode="strict",
    conflict_threshold=0.85,
    fallback_threshold=0.90
):
    if not zip_text:
        return reject("Empty Zipformer result")

    if any(x in zip_text for x in NEGATIVE):
        return reject("Negative Zipformer request")

    if any(x in vosk_text for x in NEGATIVE):
        return reject("Negative Vosk request")

    if any(x in zip_text for x in BLOCKED):
        return reject("Blocked request")

    if zip_text in SLEEP_WORDS | WAKE_WORDS:
        return zip_text, "SESSION_CONTROL", None

    if (
        "cửa" in zip_text.split()
        and zip_text not in {"mở cửa", "đóng cửa"}
    ):
        return reject("Unclear door command")

    if (
        " và " in zip_text
        and re.search(
            r"\b(bật|tắt|mở|đóng|tăng|giảm)\b",
            zip_text
        )
    ):
        return reject("Multiple actions unsupported")

    z = ALIASES.get(zip_text, zip_text)
    v = ALIASES.get(vosk_text, vosk_text)

    zi = direct.get(z) or SEMANTIC.get(z)
    vi = direct.get(v) or SEMANTIC.get(v)

    vosk_valid = (
        vi is not None
        and confidence >= conflict_threshold
    )

    if zi:
        if vosk_valid and zi != vi:
            return reject("Conflicting intents")

        method = (
            "ZIPFORMER_DIRECT"
            if z in direct
            else "ZIPFORMER_SEMANTIC"
        )

        return z, method, None

    context_intent = None

    if resolve_context is not None:
        context_intent = resolve_context(zip_text)

    if context_intent == "UNKNOWN":
        return reject("Unclear context")

    semantic_intent = context_intent

    if (
        semantic_intent is None
        and any(x in zip_text for x in DOMAIN_HINTS)
    ):
        result = predict(zip_text)

        if result.get("accepted"):
            semantic_intent = result["intent"]

    if semantic_intent not in {None, "UNKNOWN"}:
        if vosk_valid and semantic_intent != vi:
            return reject("Conflicting semantic intents")

        if zip_text.startswith("tắt "):
            if semantic_intent.endswith("_ON"):
                return reject("Conflicting OFF action")

        if zip_text.startswith("bật "):
            if semantic_intent.endswith("_OFF"):
                return reject("Conflicting ON action")

        return (
            zip_text,
            "ZIPFORMER_SEMANTIC",
            None
        )

    if (
        v not in direct
        or not vi
        or not vi.startswith("FAN_")
        or confidence < fallback_threshold
    ):
        return reject("Uncertain command")

    if zip_text.startswith("tắt "):
        if vi != "FAN_OFF":
            return reject("Conflicting OFF action")

    if zip_text.startswith("bật "):
        if vi == "FAN_OFF":
            return reject("Conflicting ON action")

    level = get_level(zip_text)

    if vi.startswith("FAN_LEVEL_") and level is not None:
        if vi != f"FAN_LEVEL_{level}":
            return reject("Conflicting fan levels")

    if mode == "strict":
        if not strict_agreement(zip_text, vi):
            return reject("Insufficient agreement")

    if set(zip_text.split()).intersection({
        "đèn", "cửa", "khóa", "phòng", "khách"
    }):
        return reject("Conflicting device")

    method = (
        "VOSK_FALLBACK_WIDE"
        if mode == "wide"
        else "VOSK_FALLBACK_STRICT"
    )

    return v, method, None
