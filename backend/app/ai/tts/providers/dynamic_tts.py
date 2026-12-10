import io
import logging
import threading
import wave
from pathlib import Path
from typing import Any, Callable

from app.core.config import settings

logger = logging.getLogger(__name__)


class TTSUnavailableError(RuntimeError):
    """Raised when the local Piper voice cannot synthesize or play audio."""


class PiperVietnameseTTS:
    def __init__(
        self,
        engine_factory: Callable[[], Any] | None = None,
        model_path: str | None = None,
        config_path: str | None = None,
        rate: float | None = None,
    ) -> None:
        self._engine_factory = engine_factory
        self.model_path = self._resolve_path(
            settings.PIPER_MODEL_PATH if model_path is None else model_path
        )
        self.config_path = self._resolve_path(
            settings.PIPER_CONFIG_PATH if config_path is None else config_path
        )
        self.rate = settings.VOICE_TTS_RATE if rate is None else rate
        self._engine: Any | None = None
        self._lock = threading.Lock()

    @staticmethod
    def _resolve_path(path_value: str) -> Path:
        path = Path(path_value)
        if not path.is_absolute():
            project_root = Path(__file__).resolve().parents[5]
            path = project_root / path
        return path.resolve()

    def _create_engine(self) -> Any:
        if self._engine_factory is not None:
            try:
                return self._engine_factory()
            except Exception as error:
                raise TTSUnavailableError(
                    "Could not initialize the Piper speech engine."
                ) from error

        try:
            from piper_tts import PiperVoice
        except ImportError:
            try:
                from piper import PiperVoice
            except ImportError as error:
                raise TTSUnavailableError(
                    "Install Piper TTS with "
                    "'python -m pip install -r backend/requirements/tts.txt'."
                ) from error

        if not self.model_path.is_file():
            raise TTSUnavailableError(
                f"Piper model not found: {self.model_path}. "
                "Run 'tools/setup_piper_tts.ps1'."
            )
        if not self.config_path.is_file():
            raise TTSUnavailableError(
                f"Piper model config not found: {self.config_path}. "
                "Run 'tools/setup_piper_tts.ps1'."
            )

        try:
            try:
                return PiperVoice.load(
                    str(self.model_path),
                    config_path=str(self.config_path),
                )
            except TypeError:
                return PiperVoice.load(str(self.model_path))
        except Exception as error:
            raise TTSUnavailableError(
                "Could not load the Vietnamese Piper voice."
            ) from error

    def _get_engine(self) -> Any:
        if self._engine is not None:
            return self._engine
        self._engine = self._create_engine()
        return self._engine

    def check_available(self) -> bool:
        with self._lock:
            self._get_engine()
        return True

    def speak(self, text: str) -> None:
        if not text.strip():
            raise ValueError("TTS text cannot be empty.")

        with self._lock:
            engine = self._get_engine()
            try:
                output = io.BytesIO()
                with wave.open(output, "wb") as wav_file:
                    if not hasattr(engine, "synthesize_wav"):
                        raise TTSUnavailableError(
                            "The installed Piper package has no synthesis API."
                        )

                    try:
                        from piper_tts import SynthesisConfig

                        syn_config = SynthesisConfig(
                            length_scale=max(0.5, min(2.0, 1.0 / self.rate)),
                        )
                        engine.synthesize_wav(text, wav_file, syn_config)
                    except ImportError:
                        engine.synthesize_wav(text, wav_file)

                output.seek(0)
                with wave.open(output, "rb") as wav_file:
                    sample_rate = wav_file.getframerate()
                    sample_width = wav_file.getsampwidth()
                    channels = wav_file.getnchannels()
                    frames = wav_file.readframes(wav_file.getnframes())

                if sample_width != 2 or channels != 1:
                    raise TTSUnavailableError(
                        "Piper produced unsupported WAV format."
                    )

                try:
                    import numpy as np
                    import sounddevice as sd

                    samples = np.frombuffer(frames, dtype="<i2")
                    sd.play(samples, samplerate=sample_rate, blocking=True)
                except ImportError as error:
                    raise TTSUnavailableError(
                        "Install audio dependencies with "
                        "'python -m pip install -r backend/requirements/voice.txt'."
                    ) from error
            except TTSUnavailableError:
                raise
            except Exception as error:
                logger.exception("Piper Vietnamese TTS playback failed")
                raise TTSUnavailableError(
                    "The Piper Vietnamese voice could not play audio."
                ) from error


# Compatibility alias while legacy imports/tests are migrated.
LocalVietnameseTTS = PiperVietnameseTTS
