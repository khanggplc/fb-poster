"""Quản lý cơ sở dữ liệu PostgreSQL cho công cụ đăng bài nhóm Facebook."""

import os
from pathlib import Path
from typing import Any

import psycopg
from psycopg.rows import dict_row

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"


def _load_database_url() -> str:
    if os.getenv("DATABASE_URL"):
        return os.environ["DATABASE_URL"]
    if ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#") and line.startswith("DATABASE_URL="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    return "postgresql://postgres:postgres@localhost:5432/fb_group_poster"


DATABASE_URL = _load_database_url()


def get_conn() -> psycopg.Connection:
    return psycopg.connect(DATABASE_URL, row_factory=dict_row)


def init_db() -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                CREATE TABLE IF NOT EXISTS groups (
                    id SERIAL PRIMARY KEY,
                    name TEXT NOT NULL DEFAULT '',
                    url TEXT NOT NULL UNIQUE,
                    enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMP NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS posts (
                    id SERIAL PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    enabled BOOLEAN NOT NULL DEFAULT TRUE,
                    created_at TIMESTAMP NOT NULL DEFAULT NOW()
                );

                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                );

                CREATE TABLE IF NOT EXISTS history (
                    id SERIAL PRIMARY KEY,
                    group_url TEXT NOT NULL,
                    post_title TEXT NOT NULL,
                    status TEXT NOT NULL,
                    message TEXT NOT NULL DEFAULT '',
                    created_at TIMESTAMP NOT NULL DEFAULT NOW()
                );
                """
            )

            defaults = {
                "min_delay_seconds": "120",
                "max_delay_seconds": "240",
                "max_groups_per_run": "10",
                "dry_run": "true",
                "use_installed_chrome": "true",
            }
            for k, v in defaults.items():
                cur.execute(
                    "INSERT INTO settings (key, value) VALUES (%s, %s) ON CONFLICT (key) DO NOTHING",
                    (k, v),
                )

            cur.execute("SELECT COUNT(*) AS cnt FROM posts")
            count = cur.fetchone()["cnt"]
            if count == 0:
                cur.execute(
                    "INSERT INTO posts (title, content, enabled) VALUES (%s, %s, TRUE)",
                    (
                        "Mẫu phòng trọ 1",
                        "CHO THUÊ PHÒNG TRỌ MỚI ĐẸP - GIÁ TỐT - DỌN VÀO Ở NGAY\n"
                        "- Diện tích: 25m2, có gác / ban công thoáng mát\n"
                        "- Nội thất: Máy lạnh, tủ lạnh, giường, tủ đồ đầy đủ\n"
                        "- Giờ giấc tự do, không chung chủ, khóa vân tay an toàn\n"
                        "- Giá thuê: 3.xxx.000đ/tháng\n"
                        "Liên hệ xem phòng trực tiếp: 09xx.xxx.xxx (Zalo/Call)",
                    ),
                )
        conn.commit()


def list_groups() -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM groups ORDER BY id DESC")
            return list(cur.fetchall())


def add_group(name: str, url: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO groups (name, url, enabled) VALUES (%s, %s, TRUE) RETURNING *",
                (name.strip(), url.strip()),
            )
            row = cur.fetchone()
        conn.commit()
        return dict(row)


def toggle_group(group_id: int, enabled: bool) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("UPDATE groups SET enabled = %s WHERE id = %s", (enabled, group_id))
        conn.commit()


def delete_group(group_id: int) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM groups WHERE id = %s", (group_id,))
        conn.commit()


def list_posts() -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM posts ORDER BY id DESC")
            return list(cur.fetchall())


def add_post(title: str, content: str) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO posts (title, content, enabled) VALUES (%s, %s, TRUE) RETURNING *",
                (title.strip(), content.strip()),
            )
            row = cur.fetchone()
        conn.commit()
        return dict(row)


def update_post(post_id: int, title: str, content: str, enabled: bool) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "UPDATE posts SET title = %s, content = %s, enabled = %s WHERE id = %s",
                (title.strip(), content.strip(), enabled, post_id),
            )
        conn.commit()


def delete_post(post_id: int) -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM posts WHERE id = %s", (post_id,))
        conn.commit()


def get_settings() -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT key, value FROM settings")
            raw = {r["key"]: r["value"] for r in cur.fetchall()}
            return {
                "min_delay_seconds": int(raw.get("min_delay_seconds", 120)),
                "max_delay_seconds": int(raw.get("max_delay_seconds", 240)),
                "max_groups_per_run": int(raw.get("max_groups_per_run", 10)),
                "dry_run": raw.get("dry_run", "true").lower() == "true",
                "use_installed_chrome": raw.get("use_installed_chrome", "true").lower() == "true",
            }


def save_settings(data: dict[str, Any]) -> dict[str, Any]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            for k in (
                "min_delay_seconds",
                "max_delay_seconds",
                "max_groups_per_run",
                "dry_run",
                "use_installed_chrome",
            ):
                if k in data:
                    val = str(data[k]).lower() if isinstance(data[k], bool) else str(data[k])
                    cur.execute(
                        "INSERT INTO settings (key, value) VALUES (%s, %s) "
                        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
                        (k, val),
                    )
        conn.commit()
    return get_settings()


def add_history(group_url: str, post_title: str, status: str, message: str = "") -> None:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute(
                "INSERT INTO history (group_url, post_title, status, message) VALUES (%s, %s, %s, %s)",
                (group_url, post_title, status, message),
            )
        conn.commit()


def list_history(limit: int = 100) -> list[dict[str, Any]]:
    with get_conn() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT * FROM history ORDER BY id DESC LIMIT %s", (limit,))
            return list(cur.fetchall())
