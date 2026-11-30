import os
import sys
import signal
import subprocess
import threading
import logging

from pathlib import Path
from app.core.config import settings

logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parents[3]
BACKEND_ROOT = PROJECT_ROOT / "backend"


class SmartVoiceService:
    def __init__(self):
        self._process = None
        self._lock = threading.RLock()
        self._last_exit_code = None

    def get_status(self):
        with self._lock:
            process = self._process

            running = (
                process is not None
                and process.poll() is None
            )

            if process is not None and not running:
                self._last_exit_code = process.returncode

            return {
                "enabled": settings.SMART_VOICE_ENABLED,
                "auto_start": settings.SMART_VOICE_AUTO_START,
                "running": running,
                "state": "RUNNING" if running else "STOPPED",
                "pid": process.pid if running else None,
                "exit_code": self._last_exit_code,
                "engine": "vosk-zipformer-minilm",
                "execution": "auto",
                "threaded": True
            }

    def start(self):
        with self._lock:
            if not settings.SMART_VOICE_ENABLED:
                raise RuntimeError(
                    "Smart voice is disabled"
                )

            if self._process is not None:
                if self._process.poll() is None:
                    return {
                        "success": True,
                        **self.get_status()
                    }

            env = os.environ.copy()

            paths = [str(BACKEND_ROOT)]

            if env.get("PYTHONPATH"):
                paths.append(env["PYTHONPATH"])

            env["PYTHONPATH"] = os.pathsep.join(paths)
            env["PYTHONUNBUFFERED"] = "1"

            self._last_exit_code = None

            self._process = subprocess.Popen(
                [
                    sys.executable,
                    "-u",
                    "-m",
                    "app.ai.smart_runtime.runtime"
                ],
                cwd=str(PROJECT_ROOT),
                env=env,
                start_new_session=True
            )

            logger.info(
                "Smart voice process started: PID=%s",
                self._process.pid
            )

            return {
                "success": True,
                **self.get_status()
            }

    def stop(self):
        with self._lock:
            process = self._process

            if process is not None:
                if process.poll() is None:
                    try:
                        process.send_signal(signal.SIGINT)

                        process.wait(timeout=10)

                    except subprocess.TimeoutExpired:
                        process.terminate()

                        try:
                            process.wait(timeout=5)

                        except subprocess.TimeoutExpired:
                            process.kill()
                            process.wait(timeout=5)

                    except ProcessLookupError:
                        process.wait()

                self._last_exit_code = process.poll()

                self._process = None

            logger.info("Smart voice process stopped")

            return {
                "success": True,
                **self.get_status()
            }


smart_voice_service = SmartVoiceService()
