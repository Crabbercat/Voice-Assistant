# Vietnamese voice responses

The backend owns audio playback (`VOICE_PLAYBACK_MODE=server`). Static
recordings belong under `assets/static/`; the manifest is
`assets/manifest.json`. All 16 manifest keys currently have matching WAV
files in the required format. Keep the stable response keys and relative
paths; do not add silent or generated placeholder files as recordings.

## Manifest recording inventory

- `common/ready.wav` — “VietHome đã sẵn sàng.”
- `common/understood.wav` — “Tôi đã nhận được yêu cầu.”
- `common/action_success.wav` — “Đã thực hiện yêu cầu.”
- `common/action_failed.wav` — “Xin lỗi, tôi chưa thể thực hiện yêu cầu.”
- `common/device_unavailable.wav` — “Thiết bị hiện không khả dụng.”
- `common/partial_success.wav` — “Một số thiết bị chưa thể thực hiện yêu cầu.”
- `lights/turned_on.wav` — “Đã bật đèn.”
- `lights/turned_off.wav` — “Đã tắt đèn.”
- `fans/turned_on.wav` — “Đã bật quạt.”
- `fans/turned_off.wav` — “Đã tắt quạt.”
- `door/door_opened.wav` — “Đã mở cửa.”
- `door/door_closed.wav` — “Đã đóng cửa.”
- `devices/all_turned_on.wav` — “Đã bật tất cả thiết bị.”
- `devices/all_turned_off.wav` — “Đã tắt tất cả thiết bị.”
- `sensors/unavailable.wav` — “Hiện tại chưa có dữ liệu cảm biến.”
- `sensors/stale.wav` — “Dữ liệu cảm biến đã cũ, vui lòng thử lại sau.”

Files must be mono, signed 16-bit PCM WAV at 16 kHz. Keep clips short,
consistently leveled, and free of long leading/trailing silence. After
deploying assets, test every key using
`POST /api/voice/response/play/{response_key}` and verify
`audio_played=true`.

## Piper Vietnamese TTS

The dynamic provider uses the local `piper-tts` package and an offline
Vietnamese ONNX voice. It does not call a cloud service.

Install Piper and download the default `vais1000` medium voice on Windows:

```powershell
.\tools\setup_piper_tts.ps1
```

The model is stored under `models/piper/` and is ignored by Git. Manual
configuration is available through:

- `PIPER_MODEL_PATH`
- `PIPER_CONFIG_PATH`
- `VOICE_TTS_VOICE`
- `VOICE_TTS_RATE`

Check the `tts_available` field at `GET /api/voice/response/status`.
Missing model files, missing Piper dependencies or unavailable speakers
are reported through the existing controlled unavailable result.

Keep `MOCK_HARDWARE=true` during demo setup. Audio output and TTS are
optional; missing speakers, recordings, or voices must not prevent the
regular API from starting.
