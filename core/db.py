from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Optional

APP_DIR = Path(__file__).resolve().parents[1]
DATA_DIR = APP_DIR / "data"
DB_PATH = DATA_DIR / "supervisore.db"


def get_conn() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    conn.execute("PRAGMA journal_mode = WAL;")
    conn.execute("PRAGMA synchronous = NORMAL;")
    return conn


def init_db() -> None:
    conn = get_conn()
    try:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              username TEXT NOT NULL UNIQUE,
              role TEXT NOT NULL CHECK(role IN ('viewer','operator','maintenance','admin','superadmin')),
              password_hash TEXT NOT NULL,
              is_active INTEGER NOT NULL DEFAULT 1,
              idle_timeout_minutes INTEGER NOT NULL DEFAULT 0,
              created_at TEXT NOT NULL DEFAULT (datetime('now')),
              updated_at TEXT NOT NULL DEFAULT (datetime('now'))
            );

            CREATE TRIGGER IF NOT EXISTS users_updated_at
            AFTER UPDATE ON users
            FOR EACH ROW
            BEGIN
              UPDATE users SET updated_at = datetime('now') WHERE id = NEW.id;
            END;

            CREATE TABLE IF NOT EXISTS production_samples (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              plc_id TEXT NOT NULL,
              ts TEXT NOT NULL DEFAULT (datetime('now')),
              tcm REAL,
              oee REAL,
              good_count INTEGER,
              scrap_count INTEGER
            );

            CREATE INDEX IF NOT EXISTS ix_prod_samples_plc_ts
            ON production_samples(plc_id, ts);
            
            /* ===========================
               AUDIT LOGS (retention 365 gg)
               =========================== */
            CREATE TABLE IF NOT EXISTS audit_logs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL DEFAULT (datetime('now')),
              username TEXT,
              action TEXT NOT NULL,
              entity TEXT,
              detail TEXT
            );

            CREATE INDEX IF NOT EXISTS ix_audit_logs_ts
            ON audit_logs(ts);

            CREATE INDEX IF NOT EXISTS ix_audit_logs_user_ts
            ON audit_logs(username, ts);

            CREATE INDEX IF NOT EXISTS ix_audit_logs_action_ts
            ON audit_logs(action, ts);

            /* ===========================
               CHAT MESSAGES
               =========================== */
            CREATE TABLE IF NOT EXISTS chat_messages (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL DEFAULT (datetime('now')),
              username TEXT NOT NULL,
              message TEXT NOT NULL
            );

            CREATE INDEX IF NOT EXISTS ix_chat_messages_ts
            ON chat_messages(ts);

            /* ===========================
               PREVENTIVE ALARMS
               =========================== */
            CREATE TABLE IF NOT EXISTS preventive_alarm_state (
              alarm_id TEXT PRIMARY KEY,
              is_active INTEGER NOT NULL DEFAULT 0,
              first_ts TEXT,
              plc_id TEXT,
              source_var TEXT,
              trigger_value INTEGER,
              current_value INTEGER,
              text TEXT,
              tag TEXT
            );

            CREATE INDEX IF NOT EXISTS ix_prev_alarm_active
            ON preventive_alarm_state(is_active, first_ts);

            CREATE TABLE IF NOT EXISTS preventive_alarm_resets (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              ts TEXT NOT NULL DEFAULT (datetime('now')),
              alarm_id TEXT NOT NULL,
              tag TEXT,
              text TEXT,
              username TEXT
            );

            CREATE INDEX IF NOT EXISTS ix_prev_alarm_resets_ts
            ON preventive_alarm_resets(ts);

            CREATE INDEX IF NOT EXISTS ix_prev_alarm_resets_alarm_ts
            ON preventive_alarm_resets(alarm_id, ts);
"""
        )
        conn.commit()

        # Migrazione: aggiungi plc_id al log reset preventiva se manca
        try:
            cols = [r[1] for r in conn.execute("PRAGMA table_info(preventive_alarm_resets);").fetchall()]
            if "plc_id" not in cols:
                conn.execute("ALTER TABLE preventive_alarm_resets ADD COLUMN plc_id TEXT;")
                conn.commit()
        except Exception:
            pass

        # Migrazione: aggiungi idle_timeout_minutes agli utenti se manca
        try:
            cols_u = [r[1] for r in conn.execute("PRAGMA table_info(users);").fetchall()]
            if "idle_timeout_minutes" not in cols_u:
                conn.execute("ALTER TABLE users ADD COLUMN idle_timeout_minutes INTEGER NOT NULL DEFAULT 0;")
                conn.commit()
        except Exception:
            pass

        # Migrazione: abilita ruolo superadmin (ricrea tabella users se vincolo CHECK non lo consente)
        try:
            row = conn.execute("SELECT sql FROM sqlite_master WHERE type='table' AND name='users';").fetchone()
            sql = (row["sql"] if row else "") or ""
            if "superadmin" not in sql:
                conn.execute("ALTER TABLE users RENAME TO users_old;")
                conn.executescript(
                    """
                    CREATE TABLE users (
                      id INTEGER PRIMARY KEY AUTOINCREMENT,
                      username TEXT NOT NULL UNIQUE,
                      role TEXT NOT NULL CHECK(role IN ('viewer','operator','maintenance','admin','superadmin')),
                      password_hash TEXT NOT NULL,
                      is_active INTEGER NOT NULL DEFAULT 1,
                      idle_timeout_minutes INTEGER NOT NULL DEFAULT 0,
                      created_at TEXT NOT NULL DEFAULT (datetime('now')),
                      updated_at TEXT NOT NULL DEFAULT (datetime('now'))
                    );
                    CREATE TRIGGER IF NOT EXISTS users_updated_at
                    AFTER UPDATE ON users
                    FOR EACH ROW
                    BEGIN
                      UPDATE users SET updated_at = datetime('now') WHERE id = NEW.id;
                    END;
                    """
                )
                cols_old = [r[1] for r in conn.execute("PRAGMA table_info(users_old);").fetchall()]
                if "idle_timeout_minutes" in cols_old:
                    conn.execute(
                        "INSERT INTO users(id, username, role, password_hash, is_active, idle_timeout_minutes, created_at, updated_at) "
                        "SELECT id, username, role, password_hash, is_active, idle_timeout_minutes, created_at, updated_at FROM users_old;"
                    )
                else:
                    conn.execute(
                        "INSERT INTO users(id, username, role, password_hash, is_active, idle_timeout_minutes, created_at, updated_at) "
                        "SELECT id, username, role, password_hash, is_active, 0, created_at, updated_at FROM users_old;"
                    )
                conn.execute("DROP TABLE users_old;")
                conn.commit()
        except Exception:
            pass

        # Seed: crea superadmin se non esiste (username/password: superadmin)
        try:
            r = conn.execute("SELECT 1 FROM users WHERE username=? LIMIT 1;", ("superadmin",)).fetchone()
            if not r:
                from .auth import hash_password  # import locale per evitare circolarità
                conn.execute(
                    "INSERT INTO users(username, role, password_hash, is_active, idle_timeout_minutes) VALUES (?,?,?,?,?);",
                    ("superadmin", "superadmin", hash_password("superadmin"), 1, 0),
                )
                conn.commit()
        except Exception:
            pass

    finally:
        conn.close()


# ============================================================
# PREVENTIVE ALARMS
# ============================================================


def get_preventive_alarm_state(alarm_id: str) -> Optional[dict]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT * FROM preventive_alarm_state WHERE alarm_id=?;",
            (alarm_id,),
        ).fetchone()
        return dict(row) if row else None
    finally:
        conn.close()


def set_preventive_alarm_active(
    *,
    alarm_id: str,
    plc_id: str,
    source_var: str,
    trigger_value: int,
    current_value: int,
    text: str,
    tag: str,
    first_ts: str,
) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO preventive_alarm_state(
              alarm_id, is_active, first_ts, plc_id, source_var, trigger_value, current_value, text, tag
            ) VALUES(?,1,?,?,?,?,?,?,?)
            ON CONFLICT(alarm_id) DO UPDATE SET
              is_active=1,
              first_ts=excluded.first_ts,
              plc_id=excluded.plc_id,
              source_var=excluded.source_var,
              trigger_value=excluded.trigger_value,
              current_value=excluded.current_value,
              text=excluded.text,
              tag=excluded.tag;
            """,
            (alarm_id, first_ts, plc_id, source_var, int(trigger_value), int(current_value), text, tag),
        )
        conn.commit()
    finally:
        conn.close()


def clear_preventive_alarm(*, alarm_id: str, username: str | None) -> None:
    """Spegne (ACK) e scrive nel log reset."""
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT alarm_id, plc_id, tag, text FROM preventive_alarm_state WHERE alarm_id=?;",
            (alarm_id,),
        ).fetchone()

        # aggiorna stato
        conn.execute(
            "UPDATE preventive_alarm_state SET is_active=0 WHERE alarm_id=?;",
            (alarm_id,),
        )

        if row:
            # Nota: plc_id può essere NULL per record vecchi
            conn.execute(
                """
                INSERT INTO preventive_alarm_resets(alarm_id, plc_id, tag, text, username)
                VALUES(?,?,?,?,?);
                """,
                # sqlite3.Row non ha .get(); plc_id può essere NULL
                (str(row["alarm_id"]), str(row["plc_id"] or ""), row["tag"], row["text"], username),
            )

        conn.commit()
    finally:
        conn.close()


def list_active_preventive_alarms(*, limit: int = 200) -> list[dict]:
    limit = max(1, min(int(limit), 1000))
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT alarm_id, first_ts, plc_id, source_var, trigger_value, current_value, text, tag
            FROM preventive_alarm_state
            WHERE is_active=1
            ORDER BY first_ts DESC;
            """
        ).fetchall()
        return [dict(r) for r in rows][:limit]
    finally:
        conn.close()


def list_preventive_alarm_resets(
    *,
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    since_ts: str | None = None,
    until_ts: str | None = None,
) -> dict:
    limit = max(1, min(int(limit), 1000))
    offset = max(0, int(offset))
    q = (q or "").strip()

    where_parts: list[str] = []
    params: list[object] = []

    if q:
        where_parts.append("(alarm_id LIKE ? OR tag LIKE ? OR text LIKE ? OR username LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like, like])

    if since_ts:
        where_parts.append("ts >= ?")
        params.append(since_ts)
    if until_ts:
        where_parts.append("ts <= ?")
        params.append(until_ts)

    where_sql = " WHERE " + " AND ".join(where_parts) if where_parts else ""

    conn = get_conn()
    try:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS c FROM preventive_alarm_resets{where_sql};",
            tuple(params),
        ).fetchone()
        total = int(total_row["c"]) if total_row else 0

        rows = conn.execute(
            f"""
            SELECT ts, username, alarm_id, plc_id, tag, text
            FROM preventive_alarm_resets
            {where_sql}
            ORDER BY ts DESC
            LIMIT ? OFFSET ?;
            """,
            tuple(params + [limit, offset]),
        ).fetchall()

        return {"items": [dict(r) for r in rows], "total": total}
    finally:
        conn.close()


def user_count_active() -> int:
    conn = get_conn()
    try:
        row = conn.execute("SELECT COUNT(*) AS c FROM users WHERE is_active=1;").fetchone()
        return int(row["c"]) if row else 0
    finally:
        conn.close()


def get_user(username: str) -> Optional[dict]:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT username, role, password_hash, is_active, idle_timeout_minutes FROM users WHERE username=?;",
            (username,),
        ).fetchone()
        if not row:
            return None
        d = dict(row)
        # SQLite is typeless; if older/broken data stored a string here, coerce safely.
        try:
            d["idle_timeout_minutes"] = int(d.get("idle_timeout_minutes") or 0)
        except Exception:
            d["idle_timeout_minutes"] = 0
        return d
    finally:
        conn.close()


def upsert_user(username: str, password_hash: str, role: str, is_active: int = 1, idle_timeout_minutes: int = 0) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO users(username, role, password_hash, is_active, idle_timeout_minutes)
            VALUES(?,?,?,?,?)
            ON CONFLICT(username) DO UPDATE SET
              role=excluded.role,
              password_hash=excluded.password_hash,
              is_active=excluded.is_active,
              idle_timeout_minutes=excluded.idle_timeout_minutes;
            """,
            (username, role, password_hash, is_active, int(idle_timeout_minutes or 0)),
        )
        conn.commit()
    finally:
        conn.close()


def list_users() -> list[dict]:
    conn = get_conn()
    try:
        rows = conn.execute(
            """
            SELECT username, role, is_active, idle_timeout_minutes, created_at, updated_at
            FROM users
            ORDER BY username COLLATE NOCASE;
            """
        ).fetchall()
        out: list[dict] = []
        for r in rows:
            d = dict(r)
            try:
                d["idle_timeout_minutes"] = int(d.get("idle_timeout_minutes") or 0)
            except Exception:
                d["idle_timeout_minutes"] = 0
            out.append(d)
        return out
    finally:
        conn.close()


def update_user(username: str, *, role: str | None = None, is_active: int | None = None, idle_timeout_minutes: int | None = None) -> None:
    sets: list[str] = []
    params: list[object] = []

    if role is not None:
        sets.append("role=?")
        params.append(role)
    if is_active is not None:
        sets.append("is_active=?")
        params.append(int(is_active))
    if idle_timeout_minutes is not None:
        sets.append("idle_timeout_minutes=?")
        params.append(int(idle_timeout_minutes))

    if not sets:
        return

    params.append(username)

    conn = get_conn()
    try:
        conn.execute(
            f"UPDATE users SET {', '.join(sets)} WHERE username=?;",
            tuple(params),
        )
        conn.commit()
    finally:
        conn.close()


def update_user_password(username: str, password_hash: str) -> None:
    conn = get_conn()
    try:
        conn.execute(
            "UPDATE users SET password_hash=? WHERE username=?;",
            (password_hash, username),
        )
        conn.commit()
    finally:
        conn.close()


def insert_production_sample(
    *,
    plc_id: str,
    tcm: float | None,
    oee: float | None,
    good_count: int | None,
    scrap_count: int | None,
) -> None:
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO production_samples(plc_id, tcm, oee, good_count, scrap_count)
            VALUES(?,?,?,?,?);
            """,
            (plc_id, tcm, oee, good_count, scrap_count),
        )
        conn.commit()
    finally:
        conn.close()


# ============================================================
# AUDIT LOGS
# ============================================================

def add_audit_log(*, username: str | None, action: str, entity: str | None = None, detail: str | None = None) -> None:
    """Inserisce una riga nel log audit."""
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO audit_logs(username, action, entity, detail)
            VALUES(?,?,?,?);
            """,
            (username, action, entity, detail),
        )
        conn.commit()
    finally:
        conn.close()


def list_audit_logs(
    *,
    limit: int = 200,
    offset: int = 0,
    q: str | None = None,
    since_ts: str | None = None,
    until_ts: str | None = None,
) -> dict:
    """
    Ritorna: { items: [...], total: int }
    Ricerca semplice (LIKE) su username/action/entity/detail.
    """
    limit = max(1, min(int(limit), 1000))
    offset = max(0, int(offset))
    q = (q or "").strip()

    where_parts: list[str] = []
    params: list[object] = []

    if q:
        where_parts.append("(username LIKE ? OR action LIKE ? OR entity LIKE ? OR detail LIKE ?)")
        like = f"%{q}%"
        params.extend([like, like, like, like])

    if since_ts:
        where_parts.append("ts >= ?")
        params.append(since_ts)

    if until_ts:
        where_parts.append("ts <= ?")
        params.append(until_ts)

    where_sql = ("WHERE " + " AND ".join(where_parts)) if where_parts else ""

    conn = get_conn()
    try:
        total_row = conn.execute(
            f"SELECT COUNT(*) AS c FROM audit_logs {where_sql};",
            tuple(params),
        ).fetchone()
        total = int(total_row["c"]) if total_row else 0

        rows = conn.execute(
            f"""
            SELECT ts, username, action, entity, detail
            FROM audit_logs
            {where_sql}
            ORDER BY ts DESC, id DESC
            LIMIT ? OFFSET ?;
            """,
            tuple(params + [limit, offset]),
        ).fetchall()
        items = [dict(r) for r in rows]
        return {"items": items, "total": total}
    finally:
        conn.close()


def cleanup_audit_logs(days: int = 365) -> int:
    """Elimina i log più vecchi di N giorni (audit + reset preventiva). Ritorna righe cancellate (somma)."""
    days = int(days)
    if days <= 0:
        return 0
    conn = get_conn()
    try:
        cur1 = conn.execute(
            "DELETE FROM audit_logs WHERE ts < datetime('now', ?);",
            (f"-{days} days",),
        )
        cur2 = conn.execute(
            "DELETE FROM preventive_alarm_resets WHERE ts < datetime('now', ?);",
            (f"-{days} days",),
        )
        conn.commit()
        return int((cur1.rowcount or 0) + (cur2.rowcount or 0))
    finally:
        conn.close()




def clear_audit_logs(*, username: str) -> dict:
    """Azzera solo i log audit e inserisce il messaggio di reset come prima riga."""
    conn = get_conn()
    try:
        cur = conn.execute("SELECT COUNT(*) AS c FROM audit_logs;").fetchone()
        n = int((cur["c"] if cur else 0) or 0)
        conn.execute("DELETE FROM audit_logs;")
        conn.execute(
            "INSERT INTO audit_logs(username, action, entity, detail) VALUES(?,?,?,?);",
            (username, "LOGS_RESET", "*", f"I log sono stati resettati da {username}"),
        )
        conn.commit()
        return {"audit_deleted": n}
    finally:
        conn.close()


def clear_preventive_logs(*, username: str) -> dict:
    """Azzera solo il log reset preventiva e inserisce il messaggio di reset come prima riga."""
    conn = get_conn()
    try:
        cur = conn.execute("SELECT COUNT(*) AS c FROM preventive_alarm_resets;").fetchone()
        n = int((cur["c"] if cur else 0) or 0)
        conn.execute("DELETE FROM preventive_alarm_resets;")
        conn.execute(
            "INSERT INTO preventive_alarm_resets(alarm_id, plc_id, tag, text, username) VALUES(?,?,?,?,?);",
            ("*", "", "SYSTEM", f"I log sono stati resettati da {username}", username),
        )
        conn.commit()
        return {"preventive_deleted": n}
    finally:
        conn.close()


def clear_all_logs() -> dict:
    """Azzera completamente i log (audit + reset preventiva). Ritorna conteggi cancellati."""
    conn = get_conn()
    try:
        cur1 = conn.execute("SELECT COUNT(*) AS c FROM audit_logs;").fetchone()
        cur2 = conn.execute("SELECT COUNT(*) AS c FROM preventive_alarm_resets;").fetchone()
        n1 = int((cur1["c"] if cur1 else 0) or 0)
        n2 = int((cur2["c"] if cur2 else 0) or 0)
        conn.execute("DELETE FROM audit_logs;")
        conn.execute("DELETE FROM preventive_alarm_resets;")
        conn.commit()
        return {"audit_deleted": n1, "preventive_deleted": n2, "total_deleted": n1+n2}
    finally:
        conn.close()

def delete_user(username: str) -> bool:
    """Elimina definitivamente un utente dal DB. Ritorna True se eliminato."""
    init_db()
    username = (username or "").strip()
    if not username:
        return False

    conn = get_conn()
    try:
        cur = conn.execute("DELETE FROM users WHERE username=?", (username,))
        conn.commit()
        return cur.rowcount > 0
    finally:
        try:
            conn.close()
        except Exception:
            pass



def add_chat_message(username: str, message: str) -> int:
    init_db()
    username = (username or "").strip()
    message = (message or "").strip()
    if not username or not message:
        return 0
    conn = get_conn()
    try:
        cur = conn.execute(
            "INSERT INTO chat_messages(username, message) VALUES(?, ?)",
            (username, message),
        )
        conn.commit()
        return int(cur.lastrowid or 0)
    finally:
        try:
            conn.close()
        except Exception:
            pass


def list_chat_messages(limit: int = 200) -> list[dict]:
    init_db()
    lim = max(1, min(int(limit or 200), 500))
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT id, ts, username, message FROM chat_messages ORDER BY id DESC LIMIT ?",
            (lim,),
        ).fetchall()
        # reverse to chronological
        out = []
        for r in reversed(rows):
            out.append(
                {
                    "id": int(r["id"]),
                    "ts": str(r["ts"]),
                    "username": str(r["username"]),
                    "message": str(r["message"]),
                }
            )
        return out
    finally:
        try:
            conn.close()
        except Exception:
            pass





# ===========================
# SHIFT API (configurabili) - CRUD semplice (senza versioning)
# ===========================
def ensure_shift_tables(conn: sqlite3.Connection) -> None:
    """Crea le tabelle dei turni se mancano (migrazione runtime)."""
    conn.execute(
        """CREATE TABLE IF NOT EXISTS shift_def (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              name TEXT NOT NULL,
              start_time TEXT NOT NULL,
              end_time   TEXT NOT NULL,
              days_mask  INTEGER NOT NULL DEFAULT 127,
              version    INTEGER NOT NULL DEFAULT 1
            );"""
    )
    conn.execute(
        """CREATE TABLE IF NOT EXISTS shift_config (
              id INTEGER PRIMARY KEY CHECK(id=1),
              active_version INTEGER NOT NULL
            );"""
    )
    conn.execute("INSERT OR IGNORE INTO shift_config(id, active_version) VALUES (1, 1);")
    conn.execute("CREATE INDEX IF NOT EXISTS ix_shift_def_version ON shift_def(version);")


def get_active_shift_version() -> int:
    """Compatibilità: teniamo active_version=1 fisso."""
    return 1


def list_shifts() -> list[dict]:
    init_db()
    conn = get_conn()
    try:
        ensure_shift_tables(conn)
        conn.commit()
        rows = conn.execute(
            "SELECT id, name, start_time, end_time, days_mask FROM shift_def ORDER BY start_time, id;"
        ).fetchall()
        return [dict(r) for r in rows]
    finally:
        conn.close()


def upsert_shift(*, shift_id: int | None, name: str, start_time: str, end_time: str, days_mask: int) -> int:
    init_db()
    conn = get_conn()
    try:
        ensure_shift_tables(conn)
        if shift_id is None:
            cur = conn.execute(
                "INSERT INTO shift_def(name,start_time,end_time,days_mask,version) VALUES (?,?,?,?,1);",
                (name, start_time, end_time, int(days_mask)),
            )
            conn.commit()
            return int(cur.lastrowid)
        else:
            cur = conn.execute(
                "UPDATE shift_def SET name=?, start_time=?, end_time=?, days_mask=? WHERE id=?;",
                (name, start_time, end_time, int(days_mask), int(shift_id)),
            )
            if cur.rowcount == 0:
                # se non esiste, lo ricreiamo (nuovo id)
                cur2 = conn.execute(
                    "INSERT INTO shift_def(name,start_time,end_time,days_mask,version) VALUES (?,?,?,?,1);",
                    (name, start_time, end_time, int(days_mask)),
                )
                conn.commit()
                return int(cur2.lastrowid)
            conn.commit()
            return int(shift_id)
    finally:
        conn.close()


def delete_shift(*, shift_id: int) -> None:
    init_db()
    conn = get_conn()
    try:
        ensure_shift_tables(conn)
        conn.execute("DELETE FROM shift_def WHERE id=?;", (int(shift_id),))
        conn.commit()
    finally:
        conn.close()


def validate_shifts_no_overlap(shifts: list[dict]) -> tuple[bool, str]:
    """Ritorna (ok,msg). Controlla sovrapposizioni per giorno.

    days_mask: bitmask Lun=1 ... Dom=64 (0=Mon..6=Sun).
    """
    def to_min(hhmm: str) -> int:
        h, m = hhmm.split(":")
        return int(h) * 60 + int(m)

    per_day = {d: [] for d in range(7)}  # 0=Mon..6=Sun
    for sh in shifts:
        st = to_min(str(sh.get("start_time","")))
        en = to_min(str(sh.get("end_time","")))
        mask = int(sh.get("days_mask", 0))
        name = str(sh.get("name",""))
        if st == en:
            return False, f"Turno '{name}' ha inizio e fine uguali."
        for d in range(7):
            if not (mask & (1 << d)):
                continue
            if st < en:
                per_day[d].append((st, en, name))
            else:
                per_day[d].append((st, 1440, name))
                per_day[(d + 1) % 7].append((0, en, name))

    for d, intervals in per_day.items():
        intervals.sort(key=lambda x: x[0])
        for i in range(1, len(intervals)):
            prev = intervals[i - 1]
            cur = intervals[i]
            if cur[0] < prev[1]:
                return False, f"Sovrapposizione turni (giorno {d+1}) tra '{prev[2]}' e '{cur[2]}'."
    return True, ""
