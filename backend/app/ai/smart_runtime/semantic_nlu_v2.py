import re
import unicodedata
import numpy as np

from .semantic_nlu import SemanticNLU

EXTRA_EXAMPLES = {
    "FAN_ON": [
        "căn phòng này thật ngột ngạt",
        "không khí nóng nực khó chịu",
        "giúp tôi cảm thấy mát mẻ hơn",
        "trong nhà bí bách quá",
        "tôi muốn có gió mát"
    ],
    "FAN_OFF": [
        "để quạt nghỉ đi",
        "không muốn dùng quạt nữa",
        "dừng làm mát căn phòng",
        "gió mát đủ rồi",
        "trời lạnh quá",
        "trong phòng lạnh quá",
        "lạnh quá rồi",
        "tôi thấy lạnh quá",
        "tôi cảm thấy lạnh",
        "gió lạnh quá",
        "không cần làm mát nữa",
        "phòng lạnh quá",
        "mát đủ rồi"
    ],
    "FAN_INCREASE": [
        "quạt đang quay quá chậm",
        "tốc độ quạt thấp quá",
        "gió thổi chưa đủ mạnh",
        "tôi cần nhiều gió hơn",
        "tăng thêm một mức gió"
    ],
    "FAN_DECREASE": [
        "quạt đang thổi quá mạnh",
        "gió lớn quá",
        "tôi cần gió nhẹ hơn",
        "hạ tốc độ quạt xuống",
        "giảm một mức gió"
    ],
    "LIGHT_ON": [
        "căn phòng thiếu ánh sáng",
        "ở phòng khách tối om",
        "tôi không thể nhìn rõ đồ vật",
        "chiếu sáng căn phòng giúp tôi"
    ],
    "LIGHT_OFF": [
        "phòng khách quá sáng",
        "tôi muốn bớt ánh sáng",
        "đèn làm tôi khó chịu"
    ],
    "BED_LIGHT_ON": [
        "trong phòng ngủ thiếu ánh sáng",
        "tôi muốn phòng ngủ sáng hơn",
        "không nhìn rõ đồ trong phòng ngủ"
    ],
    "BED_LIGHT_OFF": [
        "tôi muốn ngủ trong bóng tối",
        "đèn ngủ sáng quá",
        "giảm ánh sáng trong phòng ngủ"
    ],
    "TEMPERATURE": [
        "trong phòng nóng bao nhiêu độ",
        "đo nhiệt độ giúp tôi",
        "cho biết nhiệt độ trong nhà"
    ],
    "HUMIDITY": [
        "không khí trong nhà ẩm bao nhiêu",
        "đo độ ẩm giúp tôi",
        "cho biết phần trăm độ ẩm"
    ],
    "SLEEP": [
        "trợ lý dừng nghe đi",
        "quay lại chế độ chờ",
        "kết thúc phiên làm việc"
    ],
    "UNKNOWN": [
        "hôm qua trời rất nóng",
        "ngày mai trời có nóng không",
        "tôi đang xem phim",
        "tôi không muốn bật đèn",
        "không cần làm gì cả",
        "đừng thay đổi tốc độ quạt",
        "tôi đang kể chuyện về cái quạt",
        "ngoài đường tối rồi",
        "bật đèn và tắt quạt"
    ]
}


class SemanticNLUV2(SemanticNLU):
    def __init__(self):
        super().__init__()

        extra_embeddings = []

        for label, examples in EXTRA_EXAMPLES.items():
            for example in examples:
                self.labels.append(label)
                extra_embeddings.append(
                    self.encode(example)
                )

        self.embeddings = np.vstack([
            self.embeddings,
            np.stack(extra_embeddings)
        ])

    def normalize(self, text):
        text = unicodedata.normalize("NFC", text)
        text = text.lower().strip()
        text = re.sub(r"[^\w\s]", " ", text)
        return " ".join(text.split())

    def rule_result(self, text, intent, method):
        return {
            "text": text,
            "intent": intent,
            "similarity": None,
            "margin": None,
            "accepted": intent != "UNKNOWN",
            "method": method
        }

    def semantic_guard(self, text):
        blocked = [
            "đừng",
            "không được",
            "chớ",
            "không bật",
            "không tắt",
            "không tăng",
            "không giảm",
            "không muốn bật",
            "không muốn tắt",
            "không cần làm gì",
            "hôm qua",
            "ngày mai",
            "ngoài đường"
        ]

        if any(word in text for word in blocked):
            return "UNKNOWN"

        if re.search(r"\b(cửa|khóa cửa)\b", text):
            return "UNKNOWN"

        if " và " in text or " rồi " in text:
            if re.search(r"\b(bật|tắt|tăng|giảm)\b", text):
                return "UNKNOWN"

        if "độ ẩm" in text:
            if any(x in text for x in [
                "bao nhiêu", "đo", "cho biết"
            ]):
                return "HUMIDITY"

        if "quạt" in text:
            if any(x in text for x in [
                "không cần",
                "không muốn dùng"
            ]):
                return "FAN_OFF"

        cold_requests = {
            "trời lạnh quá",
            "trong phòng lạnh quá",
            "lạnh quá",
            "lạnh quá rồi",
            "tôi thấy lạnh quá",
            "tôi cảm thấy lạnh",
            "gió lạnh quá",
            "phòng lạnh quá",
            "không cần làm mát nữa",
            "mát đủ rồi"
        }

        if text in cold_requests:
            return "FAN_OFF"

        if text in {
            "ta cuộc",
            "tắt cuộc",
            "tắt word",
            "tắc của",
            "tác của",
            "tắc ngọt",
            "tác quạt",
            "tắt gộp",
            "hoặc cấp một",
            "dừng bọt",
            "dừng gọt",
            "bắt buộc",
            "bạc cuọt"
        }:
            return "UNKNOWN"

        fan_context = "quạt" in text or "gió" in text

        if fan_context:
            increase = [
                r"(chậm|yếu|nhẹ)\s+(quá|thật)",
                r"(tăng|thêm).*(tốc độ|gió|mức)",
                r"(nhanh|mạnh)\s+hơn",
                r"chưa đủ mạnh"
            ]

            decrease = [
                r"(nhanh|mạnh|lớn)\s+(quá|thật)",
                r"(giảm|hạ).*(tốc độ|gió|mức)",
                r"(chậm|nhẹ)\s+(lại|hơn)"
            ]

            up = any(
                re.search(p, text) for p in increase
            )

            down = any(
                re.search(p, text) for p in decrease
            )

            if up and down:
                return "UNKNOWN"

            if up:
                return "FAN_INCREASE"

            if down:
                return "FAN_DECREASE"

        return None

    def get_candidates(self, text):
        if "độ ẩm" in text:
            return {"HUMIDITY", "UNKNOWN"}

        if "nhiệt độ" in text or "bao nhiêu độ" in text:
            return {"TEMPERATURE", "UNKNOWN"}

        if "quạt" in text or "gió" in text:
            return {
                "FAN_ON",
                "FAN_OFF",
                "FAN_INCREASE",
                "FAN_DECREASE",
                "UNKNOWN"
            }

        light_words = [
            "đèn", "tối", "sáng",
            "ánh sáng", "chói", "nhìn"
        ]

        if any(word in text for word in light_words):
            if "phòng ngủ" in text or "đèn ngủ" in text:
                return {
                    "BED_LIGHT_ON",
                    "BED_LIGHT_OFF",
                    "UNKNOWN"
                }

            return {
                "LIGHT_ON",
                "LIGHT_OFF",
                "UNKNOWN"
            }

        return set(self.labels)

    def predict(self, text):
        original = text
        text = self.normalize(text)

        guard = self.semantic_guard(text)

        if guard is not None:
            return self.rule_result(
                original,
                guard,
                "semantic_guard"
            )

        candidates = self.get_candidates(text)

        vector = self.encode(text)
        similarities = self.embeddings @ vector

        scores = {}

        for label, score in zip(
            self.labels, similarities
        ):
            if label not in candidates:
                continue

            scores[label] = max(
                scores.get(label, -1.0),
                float(score)
            )

        ranked = sorted(
            scores.items(),
            key=lambda item: item[1],
            reverse=True
        )

        intent, score = ranked[0]
        margin = score - ranked[1][1]

        accepted = (
            intent != "UNKNOWN"
            and score >= 0.70
            and margin >= 0.08
        )

        return {
            "text": original,
            "intent": intent if accepted else "UNKNOWN",
            "similarity": round(score, 4),
            "margin": round(margin, 4),
            "accepted": accepted,
            "method": "semantic_embedding"
        }
