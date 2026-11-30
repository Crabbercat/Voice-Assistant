from app.core.config import settings
from .auto_action_manager import AutoAssistant, DIRECT_INTENTS
import json
import time
import queue
import math
import threading

from collections import deque

import numpy as np
import sounddevice as sd

from scipy.signal import butter, sosfilt, resample_poly
from vosk import Model, KaldiRecognizer, SetLogLevel
import sherpa_onnx
from pathlib import Path
from .semantic_nlu_v2 import SemanticNLUV2

SetLogLevel(-1)

MIC_DEVICE = settings.SMART_VOICE_MIC_DEVICE
TARGET_RATE = settings.SMART_VOICE_SAMPLE_RATE
BLOCK_SECONDS = settings.SMART_VOICE_BLOCK_SECONDS
MIC_GAIN = settings.SMART_VOICE_MIC_GAIN
MAX_QUEUE = 16

SESSION_TIMEOUT = settings.SMART_VOICE_SESSION_TIMEOUT
SPEECH_THRESHOLD = settings.SMART_VOICE_SPEECH_THRESHOLD
SILENCE_SECONDS = settings.SMART_VOICE_SILENCE_SECONDS
MAX_COMMAND_SECONDS = settings.SMART_VOICE_MAX_COMMAND_SECONDS

MIN_SPEECH_BLOCKS = 2
SILENCE_BLOCKS = math.ceil(
    SILENCE_SECONDS / BLOCK_SECONDS
)
MAX_COMMAND_BLOCKS = math.ceil(
    MAX_COMMAND_SECONDS / BLOCK_SECONDS
)

VOSK_PATH = "models/vosk/vosk-model-small-vn-0.4"
WHISPER_MODEL = "tiny"

WAKE_WORD = "trợ lý ơi"

SLEEP_WORDS = {
    "nghỉ đi",
    "trợ lý nghỉ đi",
    "ngừng nghe",
    "dừng nghe",
    "tạm biệt trợ lý"
}

ACTIONS = {
    "FAN_ON": "Turn on fan",
    "FAN_OFF": "Turn off fan",
    "FAN_INCREASE": "Increase fan speed",
    "FAN_DECREASE": "Decrease fan speed",
    "LIGHT_ON": "Turn on living room light",
    "LIGHT_OFF": "Turn off living room light",
    "BED_LIGHT_ON": "Turn on bedroom light",
    "BED_LIGHT_OFF": "Turn off bedroom light",
    "TEMPERATURE": "Read temperature",
    "HUMIDITY": "Read humidity"
}

device = sd.query_devices(MIC_DEVICE, "input")

input_rate = int(device["default_samplerate"])
block_size = int(input_rate * BLOCK_SECONDS)

divisor = math.gcd(input_rate, TARGET_RATE)

up = TARGET_RATE // divisor
down = input_rate // divisor

audio_queue = queue.Queue(maxsize=MAX_QUEUE)
overflow = threading.Event()

sos = butter(
    4,
    [80, 7000],
    btype="bandpass",
    fs=TARGET_RATE,
    output="sos"
)

filter_state = np.zeros((sos.shape[0], 2))

preroll = deque(maxlen=3)

print("Loading Vosk wake word model...")

vosk_model = Model(VOSK_PATH)

wake_recognizer = KaldiRecognizer(
    vosk_model,
    TARGET_RATE,
    json.dumps(
        [WAKE_WORD, "[unk]"],
        ensure_ascii=False
    )
)

print("Loading Zipformer model...")

MODEL_DIR = Path(
    "models/sherpa/"
    "sherpa-onnx-zipformer-vi-30M-int8-2026-02-09"
)

zipformer = sherpa_onnx.OfflineRecognizer.from_transducer(
    encoder=str(MODEL_DIR / "encoder.int8.onnx"),
    decoder=str(MODEL_DIR / "decoder.onnx"),
    joiner=str(MODEL_DIR / "joiner.int8.onnx"),
    tokens=str(MODEL_DIR / "tokens.txt"),
    num_threads=3,
    sample_rate=16000,
    feature_dim=80,
    decoding_method="modified_beam_search",
    max_active_paths=4,
    modeling_unit="bpe",
    bpe_vocab=str(MODEL_DIR / "bpe.vocab"),
    hotwords_file="hardware/configs/smart_voice_hotwords.txt",
    hotwords_score=settings.SMART_VOICE_HOTWORDS_SCORE,
    provider="cpu",
    debug=False
)

print("Loading Semantic NLU...")

nlu = SemanticNLUV2()

assistant = AutoAssistant(nlu)

state = "STANDBY"
last_activity = 0.0


def callback(indata, frames, time_info, status):
    if status.input_overflow:
        overflow.set()

    try:
        audio_queue.put_nowait(bytes(indata))
    except queue.Full:
        overflow.set()


def preprocess(data):
    global filter_state

    audio = np.frombuffer(
        data,
        dtype=np.int16
    ).astype(np.float32) / 32768.0

    if input_rate != TARGET_RATE:
        audio = resample_poly(audio, up, down)

    audio, filter_state = sosfilt(
        sos,
        audio,
        zi=filter_state
    )

    audio = np.clip(
        audio * MIC_GAIN,
        -1.0,
        1.0
    )

    return audio.astype(np.float32)


DIRECT_COMMANDS = {
    "bật quạt": "FAN_ON",
    "tắt quạt": "FAN_OFF",
    "bật đèn": "LIGHT_ON",
    "tắt đèn": "LIGHT_OFF",
    "bật đèn phòng khách": "LIGHT_ON",
    "tắt đèn phòng khách": "LIGHT_OFF",
    "bật đèn phòng ngủ": "BED_LIGHT_ON",
    "tắt đèn phòng ngủ": "BED_LIGHT_OFF"
}

DIRECT_COMMANDS.update(DIRECT_INTENTS)

NEGATIVE_COMMANDS = {
    "đừng bật quạt",
    "đừng tắt quạt",
    "đừng bật đèn",
    "đừng tắt đèn",
    "không được bật quạt",
    "không được tắt quạt",
    "không được bật đèn",
    "không được tắt đèn"
}

VOSK_CONFIDENCE = settings.SMART_VOICE_VOSK_CONFIDENCE

command_grammar = (
    [
        text for text in DIRECT_COMMANDS
        if not any(
            word.isdigit()
            for word in text.split()
        )
        and text not in {"mở cửa", "đóng cửa"}
    ]
    + sorted(NEGATIVE_COMMANDS)
    + ["[unk]"]
)


def decode_vosk(audio):
    recognizer = KaldiRecognizer(
        vosk_model,
        TARGET_RATE,
        json.dumps(
            command_grammar,
            ensure_ascii=False
        )
    )

    recognizer.SetWords(True)

    pcm = (
        np.clip(audio, -1.0, 1.0) * 32767
    ).astype(np.int16)

    results = []

    for i in range(0, len(pcm), 4000):
        block = pcm[i:i + 4000].tobytes()

        if recognizer.AcceptWaveform(block):
            results.append(
                json.loads(recognizer.Result())
            )

    results.append(
        json.loads(recognizer.FinalResult())
    )

    text = " ".join(
        x.get("text", "")
        for x in results
    ).strip()

    words = [
        word
        for result in results
        for word in result.get("result", [])
    ]

    confidence = min(
        (word.get("conf", 0.0) for word in words),
        default=0.0
    )

    return nlu.normalize(text), confidence


def decode_zipformer(audio):
    stream = zipformer.create_stream()

    stream.accept_waveform(
        TARGET_RATE,
        np.ascontiguousarray(
            audio,
            dtype=np.float32
        )
    )

    zipformer.decode_stream(stream)

    return nlu.normalize(
        stream.result.text
    )


def reject_stt(reason):
    assistant.reset()
    print("Fusion: REJECTED")
    print("Reason:", reason)
    return ""


def transcribe(audio):
    audio = np.ascontiguousarray(
        audio,
        dtype=np.float32
    )

    print("Audio peak:", round(
        float(np.max(np.abs(audio))), 4
    ))

    print("Clipping:", round(
        float(np.mean(np.abs(audio) >= 0.999)) * 100,
        4
    ), "%")

    start = time.perf_counter()

    zip_text = decode_zipformer(audio)

    zip_time = time.perf_counter() - start

    start = time.perf_counter()

    vosk_text, confidence = decode_vosk(audio)

    vosk_time = time.perf_counter() - start

    print("-" * 40)
    print("Zipformer:", zip_text)
    print("Zipformer time:", round(zip_time, 3), "s")
    print("Vosk:", vosk_text)
    print("Vosk time:", round(vosk_time, 3), "s")
    print("Vosk confidence:", round(confidence, 4))
    print("Total STT time:", round(
        zip_time + vosk_time, 3
    ), "s")

    if not zip_text:
        return reject_stt("Empty Zipformer result")

    if "cửa" in zip_text.split():
        if zip_text not in {"mở cửa", "đóng cửa"}:
            return reject_stt("Unclear door command")

    negative_words = [
        "đừng",
        "không được",
        "chớ",
        "không bật",
        "không tắt",
        "không muốn bật",
        "không muốn tắt"
    ]

    if any(x in zip_text for x in negative_words):
        return reject_stt("Negative Zipformer request")

    if any(x in vosk_text for x in negative_words):
        if vosk_text in NEGATIVE_COMMANDS:
            return reject_stt("Negative Vosk request")

        semantic = nlu.predict(zip_text)

        if (
            semantic["accepted"]
            and not zip_text.startswith(
                ("bật ", "tắt ", "mở ", "đóng ",
                 "tăng ", "giảm ")
            )
        ):
            print("Fusion: Ignoring incomplete Vosk phrase")
        else:
            return reject_stt("Ambiguous negative request")

    if vosk_text in NEGATIVE_COMMANDS:
        return reject_stt("Possible negative request")

    vosk_intent = DIRECT_COMMANDS.get(vosk_text)
    zip_intent = DIRECT_COMMANDS.get(zip_text)

    vosk_valid = (
        vosk_intent is not None
        and confidence >= VOSK_CONFIDENCE
    )

    if zip_intent is not None:
        if vosk_valid and vosk_intent != zip_intent:
            return reject_stt("Conflicting commands")

        print("Fusion: ZIPFORMER_DIRECT")
        return zip_text

    if zip_text:
        result = nlu.predict(zip_text)
        semantic_intent = result["intent"]
    else:
        semantic_intent = "UNKNOWN"

    if vosk_intent in {"DOOR_OPEN", "DOOR_CLOSE"}:
        vosk_valid = False

    if vosk_valid:
        if (
            zip_text.startswith("tắt ")
            and vosk_intent.endswith("_ON")
        ):
            return reject_stt("Conflicting ON/OFF actions")

        if (
            zip_text.startswith("bật ")
            and vosk_intent.endswith("_OFF")
        ):
            return reject_stt("Conflicting ON/OFF actions")

        if semantic_intent not in {
            "UNKNOWN",
            vosk_intent
        }:
            return reject_stt("Conflicting intents")

        context_intent = assistant.context.resolve(
            zip_text
        )

        if context_intent not in {
            None,
            "UNKNOWN",
            vosk_intent
        }:
            return reject_stt("Conflicting context")

        print("Fusion: VOSK_FALLBACK")
        print("Warning: automatic execution candidate")

        return vosk_text

    if zip_text.startswith(
        ("bật ", "tắt ", "tăng ", "giảm ")
    ):
        known_device = any(
            x in zip_text.split()
            for x in ["quạt", "gió", "đèn"]
        )

        context_intent = assistant.context.resolve(
            zip_text
        )

        if not known_device and context_intent in {
            None,
            "UNKNOWN"
        }:
            return reject_stt("Unclear device")

    print("Fusion: ZIPFORMER_SEMANTIC")

    return zip_text




MAX_PENDING = settings.SMART_VOICE_MAX_PENDING
MAX_JOB_AGE = settings.SMART_VOICE_MAX_JOB_AGE

jobs = queue.Queue(maxsize=MAX_PENDING)

stop_event = threading.Event()
session_lock = threading.Lock()

session = {
    "id": 0,
    "active": False,
    "last": 0.0
}


def snapshot():
    with session_lock:
        return (
            session["id"],
            session["active"],
            session["last"]
        )


def switch_session(active, expected=None, reason=""):
    with session_lock:
        if expected is not None:
            if session["id"] != expected:
                return False

        session["id"] += 1
        session["active"] = active
        session["last"] = time.monotonic()

    if reason:
        print(reason)

    print(
        "State:",
        "ACTIVE_LISTENING" if active else "STANDBY"
    )

    return True


def valid_session(sid):
    with session_lock:
        return (
            not stop_event.is_set()
            and session["active"]
            and session["id"] == sid
        )


def touch(sid):
    with session_lock:
        if not session["active"]:
            return False

        if session["id"] != sid:
            return False

        session["last"] = time.monotonic()

        return True


def drain(q):
    count = 0

    while True:
        try:
            q.get_nowait()

        except queue.Empty:
            return count

        q.task_done()
        count += 1


def ai_worker():
    current_sid = None

    sleep_words = SLEEP_WORDS | {
        "trợ lý nghĩ đi",
        "trợ lý nghỉ ngơi đi",
        "trợ lý dừng nghe",
        "trợ lý thôi nghe nhé"
    }

    while not stop_event.is_set():
        try:
            sid, queued_at, audio = jobs.get(
                timeout=0.2
            )

        except queue.Empty:
            continue

        try:
            if not valid_session(sid):
                continue

            if current_sid != sid:
                assistant.reset()
                current_sid = sid

            wait = time.monotonic() - queued_at

            if wait > MAX_JOB_AGE:
                switch_session(
                    False,
                    sid,
                    "Expired audio job"
                )
                continue

            print("=" * 40)
            print("Worker: PROCESSING")
            print(
                "Queue wait:",
                round(wait * 1000, 2),
                "ms"
            )

            text = transcribe(audio)

            text = nlu.normalize(text or "")

            if not valid_session(sid):
                continue

            if time.monotonic() - queued_at > MAX_JOB_AGE:
                switch_session(
                    False,
                    sid,
                    "Expired transcription"
                )
                continue

            if not text:
                continue

            if text in sleep_words:
                assistant.reset()

                switch_session(
                    False,
                    sid,
                    "Session ended"
                )

                continue

            if text in {
                "trợ lý",
                "trợ lý ơi",
                "trợ lí"
            }:
                print("Assistant is listening")
                touch(sid)
                continue

            if not valid_session(sid):
                continue

            start = time.perf_counter()

            result = assistant.process(text)

            elapsed = time.perf_counter() - start

            print(json.dumps(
                result,
                ensure_ascii=False,
                indent=4
            ))

            print(
                "NLU and action:",
                round(elapsed * 1000, 2),
                "ms"
            )

            print(
                "After segmentation:",
                round(
                    (time.monotonic() - queued_at)
                    * 1000,
                    2
                ),
                "ms"
            )

            touch(sid)

        except Exception as error:
            print("Worker error:", error)

            assistant.reset()

            switch_session(
                False,
                sid,
                "Session reset"
            )

        finally:
            jobs.task_done()

            print(
                "Worker: READY | Pending:",
                jobs.qsize()
            )

    assistant.reset()


def capture_loop():
    seen_sid = -1

    recorded = []
    recording = False

    speech_blocks = 0
    silence_blocks = 0

    with sd.RawInputStream(
        device=MIC_DEVICE,
        samplerate=input_rate,
        blocksize=block_size,
        dtype="int16",
        channels=1,
        callback=callback
    ):
        while not stop_event.is_set():

            try:
                data = audio_queue.get(
                    timeout=0.2
                )

                audio_queue.task_done()

            except queue.Empty:
                data = None

            if overflow.is_set():
                overflow.clear()

                drain(audio_queue)

                filter_state.fill(0)

                switch_session(
                    False,
                    reason="Audio overflow; wake again"
                )

                continue

            sid, active, last = snapshot()

            if sid != seen_sid:
                seen_sid = sid

                recorded.clear()
                preroll.clear()

                recording = False
                speech_blocks = 0
                silence_blocks = 0

                wake_recognizer.Reset()

                dropped = drain(jobs)

                if dropped:
                    print(
                        "Discarded old jobs:",
                        dropped
                    )

            if (
                active
                and not recording
                and time.monotonic() - last
                >= SESSION_TIMEOUT
            ):
                switch_session(
                    False,
                    sid,
                    "Session expired"
                )

                continue

            if data is None:
                continue

            audio = preprocess(data)

            if not active:
                pcm = (
                    audio * 32767
                ).astype(np.int16).tobytes()

                if wake_recognizer.AcceptWaveform(pcm):

                    result = json.loads(
                        wake_recognizer.Result()
                    )

                    text = result.get(
                        "text", ""
                    ).strip()

                    if text == WAKE_WORD:
                        switch_session(
                            True,
                            sid,
                            "Wake word detected"
                        )

                continue

            rms = float(
                np.sqrt(np.mean(audio ** 2))
            )

            has_speech = rms >= SPEECH_THRESHOLD

            if not recording:
                preroll.append(audio)

                if has_speech:
                    recorded = list(preroll)

                    preroll.clear()

                    recording = True
                    speech_blocks = 1
                    silence_blocks = 0

                    print("Capture: SPEECH")

                continue

            recorded.append(audio)

            if has_speech:
                speech_blocks += 1
                silence_blocks = 0

            else:
                silence_blocks += 1

            if silence_blocks < SILENCE_BLOCKS:

                if len(recorded) >= MAX_COMMAND_BLOCKS:

                    switch_session(
                        False,
                        sid,
                        "Utterance too long; wake again"
                    )

                continue

            if (
                speech_blocks >= MIN_SPEECH_BLOCKS
                and touch(sid)
            ):
                command_audio = np.concatenate(
                    recorded
                )

                try:
                    jobs.put_nowait((
                        sid,
                        time.monotonic(),
                        command_audio
                    ))

                    print(
                        "Capture: QUEUED | Pending:",
                        jobs.qsize()
                    )

                except queue.Full:
                    switch_session(
                        False,
                        sid,
                        "Utterance queue full; wake again"
                    )

            recorded.clear()
            preroll.clear()

            recording = False
            speech_blocks = 0
            silence_blocks = 0


print("=" * 40)
print("STT model: Hybrid Vosk + Zipformer")
print("Execution: AUTO EXECUTE")
print("Mode: THREADED")
print("Microphone:", device["name"])
print("Microphone gain:", MIC_GAIN)
print("Speech threshold:", SPEECH_THRESHOLD)
print("Max pending:", MAX_PENDING)
print("Max job age:", MAX_JOB_AGE)
print("State: STANDBY")
print("=" * 40)

worker = threading.Thread(
    target=ai_worker,
    name="ai-worker"
)

worker.start()

try:
    capture_loop()

except KeyboardInterrupt:
    print("Stopping assistant...")

finally:
    stop_event.set()

    switch_session(False)

    drain(jobs)

    worker.join()

    print("Assistant stopped")
