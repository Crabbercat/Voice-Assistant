from app.core.config import settings
from .clarification_manager import ClarificationManager

clarification = ClarificationManager()
from app.services.smart_voice_history import (
    record_event,
    classify_result,
    utc_now
)
from app.ai.tts.service import voice_response_service
from .auto_action_manager import AutoAssistant, DIRECT_INTENTS
from .fusion_policy import SLEEP_WORDS
import json
import time
import queue
import math
import threading
from datetime import datetime, timezone

from collections import deque

import numpy as np
import sounddevice as sd

from scipy.signal import butter, sosfilt, resample_poly
from vosk import Model, KaldiRecognizer, SetLogLevel
import sherpa_onnx
from pathlib import Path
from .semantic_nlu_v2 import SemanticNLUV2

SetLogLevel(-1)

PROJECT_ROOT = Path(__file__).resolve().parents[4]
MODEL_LOG_DIR = PROJECT_ROOT / "tools" / "logs"
MODEL_LOG_LOCK = threading.Lock()


def write_model_log(category, payload):
    try:
        MODEL_LOG_DIR.mkdir(parents=True, exist_ok=True)
        entry = {
            "timestamp": datetime.now(timezone.utc).isoformat(
                timespec="milliseconds"
            ),
            **payload,
        }
        log_path = MODEL_LOG_DIR / f"smart_voice-{category}.jsonl"
        line = json.dumps(
            entry,
            ensure_ascii=False,
            separators=(",", ":"),
        )
        with MODEL_LOG_LOCK:
            with log_path.open("a", encoding="utf-8") as log_file:
                log_file.write(line + "\n")
    except Exception:
        pass

MIC_DEVICE = settings.SMART_VOICE_MIC_DEVICE
TARGET_RATE = settings.SMART_VOICE_SAMPLE_RATE
BLOCK_SECONDS = settings.SMART_VOICE_BLOCK_SECONDS
MIC_GAIN = settings.SMART_VOICE_MIC_GAIN
ZIPFORMER_GAIN = settings.SMART_VOICE_ZIPFORMER_GAIN
VOSK_GAIN = settings.SMART_VOICE_VOSK_GAIN
FUSION_MODE = settings.SMART_VOICE_FUSION_MODE
DRY_RUN = settings.SMART_VOICE_DRY_RUN

if FUSION_MODE == "wide" and not DRY_RUN:
    raise RuntimeError("Wide fusion requires dry-run testing")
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

WAKE_WORD = "trợ lý ơi"

ACTIONS = {
    "FAN_ON": "Turn on fan",
    "FAN_OFF": "Turn off fan",
    "FAN_INCREASE": "Increase fan speed",
    "FAN_DECREASE": "Decrease fan speed",
    "LIGHT_ON": "Turn on living room light",
    "LIGHT_OFF": "Turn off living room light",
    "BED_LIGHT_ON": "Turn on bedroom light",
    "BED_LIGHT_OFF": "Turn off bedroom light",
    "ALL_LIGHTS_ON": "Turn on both lights",
    "ALL_LIGHTS_OFF": "Turn off both lights",
    "ALL_DEVICES_ON": "Turn on all controllable devices",
    "ALL_DEVICES_OFF": "Turn off all controllable devices",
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
    max_active_paths=settings.SMART_VOICE_BEAM_PATHS,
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
assistant.actions.execute = not DRY_RUN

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

    return audio.astype(np.float32)


DIRECT_COMMANDS = {
    "bật quạt": "FAN_ON",
    "tắt quạt": "FAN_OFF",
    "bật đèn": "LIGHT_ON",
    "tắt đèn": "LIGHT_OFF",
    "bật đèn phòng khách": "LIGHT_ON",
    "tắt đèn phòng khách": "LIGHT_OFF",
    "bật đèn phòng ngủ": "BED_LIGHT_ON",
    "tắt đèn phòng ngủ": "BED_LIGHT_OFF",
    "bật cả hai": "ALL_LIGHTS_ON",
    "bật cả hai đèn": "ALL_LIGHTS_ON",
    "tắt cả hai": "ALL_LIGHTS_OFF",
    "tắt cả hai đèn": "ALL_LIGHTS_OFF",
    "bật tất cả": "ALL_DEVICES_ON",
    "bật tất cả thiết bị": "ALL_DEVICES_ON",
    "tắt tất cả": "ALL_DEVICES_OFF",
    "tắt tất cả thiết bị": "ALL_DEVICES_OFF",
    "tắt tắt cả": "ALL_DEVICES_OFF"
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
    + [
        "trời nóng quá",
        "trời lạnh quá",
        "dừng quạt"
    ]
    + ["[unk]"]
)


command_grammar = list(dict.fromkeys(
    command_grammar + [
        "xác nhận",
        "hủy lệnh",
        "không xác nhận",
        "không đồng ý"
    ]
))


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
    write_model_log("stt", {
        "event": "fusion",
        "method": "REJECTED",
        "reason": reason,
    })
    return ""


def transcribe(audio, metrics, sid, queued_at):
    def reject(reason):
        metrics["fusion_method"] = "REJECTED"
        metrics["reason"] = reason
        return reject_stt(reason)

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
    write_model_log("stt", {
        "event": "audio",
        "session_id": sid,
        "audio_peak": round(float(np.max(np.abs(audio))), 4),
        "clipping_percent": round(
            float(np.mean(np.abs(audio) >= 0.999)) * 100,
            4,
        ),
    })

    start = time.perf_counter()

    zip_audio = np.clip(
        audio * ZIPFORMER_GAIN, -1.0, 1.0
    ).astype(np.float32)

    zip_text = decode_zipformer(zip_audio)

    zip_time = time.perf_counter() - start
    metrics["zipformer_text"] = zip_text
    metrics["zipformer_ms"] = round(zip_time * 1000, 2)


    start = time.perf_counter()

    vosk_audio = np.clip(
        audio * VOSK_GAIN, -1.0, 1.0
    ).astype(np.float32)

    vosk_text, confidence = decode_vosk(vosk_audio)

    vosk_time = time.perf_counter() - start
    metrics["vosk_text"] = vosk_text
    metrics["vosk_ms"] = round(vosk_time * 1000, 2)
    metrics["vosk_confidence"] = float(confidence)


    print("-" * 40)
    print("Zipformer:", zip_text)
    print("Zipformer time:", round(zip_time, 3), "s")
    print("Vosk:", vosk_text)
    print("Vosk time:", round(vosk_time, 3), "s")
    print("Vosk confidence:", round(confidence, 4))
    print("Total STT time:", round(
        zip_time + vosk_time, 3
    ), "s")

    write_model_log("stt", {
        "event": "decoded",
        "session_id": sid,
        "zipformer_text": zip_text,
        "zipformer_ms": round(zip_time * 1000, 2),
        "vosk_text": vosk_text,
        "vosk_ms": round(vosk_time * 1000, 2),
        "vosk_confidence": round(float(confidence), 4),
        "stt_ms": round((zip_time + vosk_time) * 1000, 2),
    })

    final_text, method, reason = clarification.decide(
        session_id=sid,
        queued_at=queued_at,
        zip_text=zip_text,
        vosk_text=vosk_text,
        confidence=confidence,
        direct=DIRECT_COMMANDS,
        predict=nlu.predict,
        resolve_context=assistant.context.resolve,
        mode=FUSION_MODE,
        conflict_threshold=VOSK_CONFIDENCE,
        fallback_threshold=settings.SMART_VOICE_FALLBACK_CONFIDENCE
    )

    metrics["fusion_method"] = method

    if not final_text:
        metrics["reason"] = reason
        return reject_stt(reason)

    print("Fusion:", method)
    write_model_log("stt", {
        "event": "fusion",
        "session_id": sid,
        "method": method,
        "reason": reason,
        "final_text": final_text,
        "zipformer_text": zip_text,
        "vosk_text": vosk_text,
        "vosk_confidence": round(float(confidence), 4),
    })
    return final_text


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

    while not stop_event.is_set():
        try:
            sid, queued_at, audio = jobs.get(
                timeout=0.2
            )

        except queue.Empty:
            continue

        event = None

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

            event = {
                "timestamp": utc_now(),
                "session_id": sid,
                "queue_wait_ms": round(wait * 1000, 2),
                "status": "cancelled"
            }

            stt_start = time.perf_counter()

            try:
                text = transcribe(audio, event, sid, queued_at)
            finally:
                event["stt_ms"] = round(
                    (time.perf_counter() - stt_start) * 1000,
                    2
                )

            text = nlu.normalize(text or "")
            event["final_text"] = text

            if not valid_session(sid):
                event["reason"] = "SESSION_INVALID"
                continue

            if time.monotonic() - queued_at > MAX_JOB_AGE:
                event["status"] = "expired"
                event["reason"] = "EXPIRED_TRANSCRIPTION"
                switch_session(
                    False,
                    sid,
                    "Expired transcription"
                )
                continue

            if not text:
                event["status"] = "rejected"
                event.setdefault("reason", "EMPTY_TRANSCRIPT")
                continue

            if text in SLEEP_WORDS:
                event = None
                assistant.reset()

                session_ended = switch_session(
                    False,
                    sid,
                    "Session ended"
                )
                if session_ended:
                    response = voice_response_service.play_static(
                        "common.goodbye"
                    )
                    write_model_log("runtime", {
                        "event": "sleep_acknowledgement",
                        "transcript": text,
                        "status": response.status,
                        "audio_played": response.audio_played,
                        "error": response.error,
                    })

                continue

            if text in {
                "trợ lý",
                "trợ lý ơi",
                "trợ lí"
            }:
                event = None
                print("Assistant is listening")
                touch(sid)
                continue

            if not valid_session(sid):
                continue

            start = time.perf_counter()

            try:
                result = assistant.process(text)

                if (
                    DRY_RUN
                    and result.get("execution") == "executed"
                ):
                    result["execution"] = "dry_run"

                result["stt_config"] = {
                    "zipformer_gain": ZIPFORMER_GAIN,
                    "vosk_gain": VOSK_GAIN,
                    "hotwords_score": settings.SMART_VOICE_HOTWORDS_SCORE,
                    "beam_paths": settings.SMART_VOICE_BEAM_PATHS,
                    "fusion_mode": FUSION_MODE,
                    "dry_run": DRY_RUN
                }
            finally:
                elapsed = time.perf_counter() - start

                event["nlu_action_ms"] = round(
                    elapsed * 1000, 2
                )

            action = result.get("action") or {}

            event.update({
                "intent": result.get("intent"),
                "device": (
                    action.get("device")
                    or action.get("sensor")
                ),
                "similarity": result.get("similarity"),
                "status": classify_result(result),
                "reason": (
                    result.get("reason")
                    or result.get("error")
                    or (
                        "SENSOR_UNAVAILABLE"
                        if classify_result(result)
                        == "sensor_unavailable"
                        else None
                    )
                ),
                "result": result
            })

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

            write_model_log("nlu", {
                "event": "recognized",
                "session_id": sid,
                "text": text,
                "result": result,
                "nlu_action_ms": round(elapsed * 1000, 2),
            })

            touch(sid)

        except Exception as error:
            if event is not None:
                event["status"] = "failed"
                event["reason"] = str(error)

            print("Worker error:", error)
            write_model_log("runtime", {
                "event": "worker_error",
                "session_id": sid,
                "error": str(error),
            })

            assistant.reset()

            switch_session(
                False,
                sid,
                "Session reset"
            )

        finally:
            if event is not None:
                event["total_ms"] = round(
                    (time.monotonic() - queued_at) * 1000,
                    2
                )

                try:
                    history_id = record_event(event)
                    print("History saved:", history_id)

                except Exception as error:
                    print("History error:", error)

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
                wake_audio = np.clip(
                    audio * MIC_GAIN, -1.0, 1.0
                )

                pcm = (
                    wake_audio * 32767
                ).astype(np.int16).tobytes()

                if wake_recognizer.AcceptWaveform(pcm):

                    result = json.loads(
                        wake_recognizer.Result()
                    )

                    text = result.get(
                        "text", ""
                    ).strip()

                    if text == WAKE_WORD:
                        session_started = switch_session(
                            True,
                            sid,
                            "Wake word detected"
                        )
                        if session_started:
                            voice_response_service.play_static(
                                "common.im_listening"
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
print("Execution:", "DRY RUN" if DRY_RUN else "AUTO EXECUTE")
print("Mode: THREADED")
print("Microphone:", device["name"])
print("Wake gain:", MIC_GAIN)
print("Zipformer gain:", ZIPFORMER_GAIN)
print("Vosk gain:", VOSK_GAIN)
print("Fusion mode:", FUSION_MODE)
print("Hotwords score:", settings.SMART_VOICE_HOTWORDS_SCORE)
print("Beam paths:", settings.SMART_VOICE_BEAM_PATHS)
print("Speech threshold:", SPEECH_THRESHOLD)
print("Max pending:", MAX_PENDING)
print("Max job age:", MAX_JOB_AGE)
print("State: STANDBY")
print("=" * 40)
write_model_log("runtime", {
    "event": "startup",
    "stt_model": "Hybrid Vosk + Zipformer",
    "execution": "DRY RUN" if DRY_RUN else "AUTO EXECUTE",
    "microphone": device["name"],
    "microphone_device": MIC_DEVICE,
    "vosk_model": VOSK_PATH,
    "zipformer_model": str(MODEL_DIR),
    "fusion_mode": FUSION_MODE,
    "speech_threshold": SPEECH_THRESHOLD,
})

worker = threading.Thread(
    target=ai_worker,
    name="ai-worker"
)

worker.start()

try:
    capture_loop()

except KeyboardInterrupt:
    print("Stopping assistant...")
    write_model_log("runtime", {
        "event": "stopping",
        "reason": "KeyboardInterrupt",
    })

finally:
    stop_event.set()

    switch_session(False)

    drain(jobs)

    worker.join()

    print("Assistant stopped")
    write_model_log("runtime", {
        "event": "stopped",
    })
