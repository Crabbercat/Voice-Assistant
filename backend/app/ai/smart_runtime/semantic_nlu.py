import numpy as np
import onnxruntime as ort

from tokenizers import Tokenizer

INTENTS = {
    "FAN_ON": [
        "bật quạt",
        "trời nóng quá",
        "trong phòng nóng quá",
        "tôi muốn mát hơn",
        "ở đây thật oi bức"
    ],
    "FAN_OFF": [
        "tắt quạt",
        "dừng quạt",
        "tôi không cần quạt nữa",
        "cho quạt ngừng chạy"
    ],
    "FAN_INCREASE": [
        "tăng tốc độ quạt",
        "quạt yếu quá",
        "gió nhẹ quá",
        "cho quạt quay nhanh hơn"
    ],
    "FAN_DECREASE": [
        "giảm tốc độ quạt",
        "gió mạnh quá",
        "quạt quay nhanh quá",
        "cho quạt chạy chậm lại"
    ],
    "LIGHT_ON": [
        "bật đèn phòng khách",
        "trời tối quá",
        "ở đây thiếu ánh sáng",
        "tôi không nhìn thấy gì",
        "cho phòng khách sáng lên"
    ],
    "LIGHT_OFF": [
        "tắt đèn phòng khách",
        "phòng khách sáng quá",
        "ánh sáng chói mắt quá",
        "không cần đèn phòng khách nữa"
    ],
    "BED_LIGHT_ON": [
        "bật đèn phòng ngủ",
        "phòng ngủ tối quá",
        "tôi cần ánh sáng trong phòng ngủ"
    ],
    "BED_LIGHT_OFF": [
        "tắt đèn phòng ngủ",
        "tôi muốn phòng ngủ tối hơn",
        "không cần đèn phòng ngủ nữa"
    ],
    "TEMPERATURE": [
        "nhiệt độ hiện tại bao nhiêu",
        "bây giờ bao nhiêu độ",
        "trong phòng bao nhiêu độ"
    ],
    "HUMIDITY": [
        "độ ẩm hiện tại",
        "độ ẩm bao nhiêu",
        "không khí có độ ẩm bao nhiêu"
    ],
    "SLEEP": [
        "trợ lý nghỉ đi",
        "ngừng nghe",
        "kết thúc trợ lý",
        "không cần trợ lý nữa"
    ],
    "UNKNOWN": [
        "xin chào",
        "hôm nay là thứ mấy",
        "tôi đang học bài",
        "tôi muốn đi chơi",
        "đừng bật quạt",
        "đừng tắt đèn",
        "tôi đang nói chuyện",
        "ngoài đường trời nóng",
        "không được mở cửa",
        "mở cửa",
        "đóng cửa"
    ]
}


class SemanticNLU:
    def __init__(self):
        self.tokenizer = Tokenizer.from_file(
            "models/nlu/tokenizer.json"
        )

        self.tokenizer.enable_truncation(
            max_length=128
        )

        options = ort.SessionOptions()
        options.intra_op_num_threads = 2
        options.inter_op_num_threads = 1

        self.session = ort.InferenceSession(
            "models/nlu/onnx/model_qint8_arm64.onnx",
            sess_options=options,
            providers=["CPUExecutionProvider"]
        )

        self.input_names = {
            item.name
            for item in self.session.get_inputs()
        }

        self.labels = []
        embeddings = []

        for label, sentences in INTENTS.items():
            for sentence in sentences:
                self.labels.append(label)
                embeddings.append(
                    self.encode(sentence)
                )

        self.embeddings = np.stack(embeddings)

    def encode(self, text):
        encoded = self.tokenizer.encode(text)

        input_ids = np.array(
            [encoded.ids],
            dtype=np.int64
        )

        mask = np.array(
            [encoded.attention_mask],
            dtype=np.int64
        )

        inputs = {
            "input_ids": input_ids,
            "attention_mask": mask
        }

        if "token_type_ids" in self.input_names:
            inputs["token_type_ids"] = np.array(
                [encoded.type_ids],
                dtype=np.int64
            )

        output = self.session.run(None, inputs)[0]

        expanded_mask = mask[..., None]

        vector = (
            (output * expanded_mask).sum(axis=1)
            / expanded_mask.sum(axis=1).clip(min=1)
        )[0]

        return vector / max(
            np.linalg.norm(vector),
            1e-8
        )

    def predict(self, text):
        vector = self.encode(text)

        similarities = self.embeddings @ vector
        scores = {}

        for label, score in zip(
            self.labels, similarities
        ):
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
            "text": text,
            "intent": intent if accepted else "UNKNOWN",
            "similarity": round(score, 4),
            "margin": round(margin, 4),
            "accepted": accepted
        }


if __name__ == "__main__":
    import json
    import time

    print("Loading semantic model...")
    model = SemanticNLU()

    print("Semantic NLU ready")

    while True:
        try:
            text = input("You: ").strip()
        except UnicodeDecodeError:
            print("Invalid UTF-8 input. Please try again.")
            continue
        except (KeyboardInterrupt, EOFError):
            print("\\nStopped")
            break

        if text.lower() == "exit":
            break

        if not text:
            continue

        start = time.perf_counter()
        result = model.predict(text)

        print(json.dumps(
            result,
            ensure_ascii=False,
            indent=4
        ))

        print(
            "Time:",
            round(time.perf_counter() - start, 3),
            "seconds"
        )
