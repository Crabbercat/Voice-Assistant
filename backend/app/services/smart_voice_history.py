import json
import sqlite3

from pathlib import Path
from datetime import datetime, timezone, timedelta
from contextlib import contextmanager


PROJECT_ROOT = Path(__file__).resolve().parents[3]

DB_PATH = PROJECT_ROOT / "data/smart_voice.sqlite3"

FIELDS = (
    "timestamp",
    "session_id",
    "zipformer_text",
    "vosk_text",
    "final_text",
    "intent",
    "device",
    "fusion_method",
    "vosk_confidence",
    "similarity",
    "zipformer_ms",
    "vosk_ms",
    "stt_ms",
    "nlu_action_ms",
    "queue_wait_ms",
    "total_ms",
    "status",
    "reason",
    "result_json"
)


def utc_now():
    return datetime.now(timezone.utc).isoformat(
        timespec="milliseconds"
    )


@contextmanager
def database(path=None):
    path = Path(path or DB_PATH)
    path.parent.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(path, timeout=2.0)
    conn.row_factory = sqlite3.Row

    try:
        with conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS voice_history (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    timestamp TEXT NOT NULL,
                    session_id INTEGER,
                    zipformer_text TEXT,
                    vosk_text TEXT,
                    final_text TEXT,
                    intent TEXT,
                    device TEXT,
                    fusion_method TEXT,
                    vosk_confidence REAL,
                    similarity REAL,
                    zipformer_ms REAL,
                    vosk_ms REAL,
                    stt_ms REAL,
                    nlu_action_ms REAL,
                    queue_wait_ms REAL,
                    total_ms REAL,
                    status TEXT NOT NULL,
                    reason TEXT,
                    result_json TEXT
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_voice_timestamp
                ON voice_history(timestamp)
            """)

            yield conn

    finally:
        conn.close()


def record_event(event, path=None):
    data = dict(event)

    data.setdefault("timestamp", utc_now())

    data["result_json"] = json.dumps(
        data.get("result", {}),
        ensure_ascii=False
    )

    columns = ", ".join(FIELDS)
    placeholders = ", ".join("?" for _ in FIELDS)

    with database(path) as conn:
        cursor = conn.execute(
            f"INSERT INTO voice_history ({columns}) "
            f"VALUES ({placeholders})",
            [data.get(field) for field in FIELDS]
        )

        return cursor.lastrowid


def classify_result(result):
    if not result.get("accepted"):
        if result.get("error"):
            return "failed"

        return "rejected"

    execution = result.get("execution")

    if execution == "executed":
        return "executed"

    if execution == "sensor_read":
        if result.get("action", {}).get("available"):
            return "sensor_read"

        return "sensor_unavailable"

    return "not_executed"


def get_history(limit=50, offset=0, path=None):
    with database(path) as conn:
        rows = conn.execute("""
            SELECT *
            FROM voice_history
            ORDER BY id DESC
            LIMIT ? OFFSET ?
        """, (limit, offset)).fetchall()

    items = []

    for row in rows:
        item = dict(row)

        item["result"] = json.loads(
            item.pop("result_json") or "{}"
        )

        items.append(item)

    return items


def get_statistics(days=7, path=None):
    since = (
        datetime.now(timezone.utc)
        - timedelta(days=days)
    ).isoformat(timespec="milliseconds")

    with database(path) as conn:
        conn.execute("BEGIN")

        summary = dict(conn.execute("""
            SELECT
                COUNT(*) AS total,
                COUNT(CASE WHEN status IN
                    ('executed', 'sensor_read')
                    THEN 1 END) AS successful,
                COUNT(CASE WHEN status = 'executed'
                    THEN 1 END) AS executed,
                COUNT(CASE WHEN status = 'rejected'
                    THEN 1 END) AS rejected,
                COUNT(CASE WHEN status = 'failed'
                    THEN 1 END) AS failed,
                COUNT(CASE WHEN status = 'sensor_read'
                    THEN 1 END) AS sensor_reads,
                COUNT(CASE WHEN status = 'sensor_unavailable'
                    THEN 1 END) AS sensor_unavailable,
                ROUND(AVG(zipformer_ms), 2) AS avg_zipformer_ms,
                ROUND(AVG(vosk_ms), 2) AS avg_vosk_ms,
                ROUND(AVG(stt_ms), 2) AS avg_stt_ms,
                ROUND(AVG(nlu_action_ms), 2) AS avg_nlu_action_ms,
                ROUND(AVG(queue_wait_ms), 2) AS avg_queue_wait_ms,
                ROUND(AVG(total_ms), 2) AS avg_total_ms
            FROM voice_history
            WHERE timestamp >= ?
        """, (since,)).fetchone())

        devices = conn.execute("""
            SELECT device, COUNT(*) AS count
            FROM voice_history
            WHERE timestamp >= ?
                AND status = 'executed'
                AND device IS NOT NULL
            GROUP BY device
            ORDER BY count DESC
        """, (since,)).fetchall()

        intents = conn.execute("""
            SELECT intent, COUNT(*) AS count
            FROM voice_history
            WHERE timestamp >= ?
                AND intent IS NOT NULL
            GROUP BY intent
            ORDER BY count DESC
        """, (since,)).fetchall()

        fusion = conn.execute("""
            SELECT fusion_method, COUNT(*) AS count
            FROM voice_history
            WHERE timestamp >= ?
                AND fusion_method IS NOT NULL
            GROUP BY fusion_method
            ORDER BY count DESC
        """, (since,)).fetchall()

        statuses = conn.execute("""
            SELECT status, COUNT(*) AS count
            FROM voice_history
            WHERE timestamp >= ?
            GROUP BY status
        """, (since,)).fetchall()

    total = summary["total"]

    summary["success_rate"] = round(
        summary["successful"] / total * 100, 2
    ) if total else None

    return {
        "period_days": days,
        "since": since,
        "summary": summary,
        "devices": [dict(row) for row in devices],
        "intents": [dict(row) for row in intents],
        "fusion_methods": [dict(row) for row in fusion],
        "statuses": [dict(row) for row in statuses]
    }
