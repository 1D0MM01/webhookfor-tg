"""Отправка заявок в Telegram через Bot API."""

import html
import os
import time

import requests

API = "https://api.telegram.org"

# Кэш результата getMe: страница панели не должна ждать сеть при каждой загрузке
_INFO_CACHE = {"at": 0.0, "data": None}
_INFO_TTL = 60  # сек


def _token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def _chat_id():
    return os.getenv("TELEGRAM_CHAT_ID", "").strip()


def _esc(value) -> str:
    if value is None:
        return "—"
    return html.escape(str(value))


def _safe_err(text) -> str:
    """Текст ошибки для панели: без токена и без простыни из urllib3."""
    text = str(text or "")
    token = _token()
    if token:
        text = text.replace(token, "***")
    if "Max retries exceeded" in text or "Network is unreachable" in text:
        return "не удалось подключиться к api.telegram.org"
    return text[:200] + ("…" if len(text) > 200 else "")


def format_lead(lead: dict) -> str:
    """Красивое сообщение о заявке."""
    lines = [
        "🆕 <b>Новая заявка</b> #" + str(lead.get("id", "?")),
        "",
        f"👤 Имя: <b>{_esc(lead.get('name'))}</b>",
        f"📞 Телефон: <code>{_esc(lead.get('phone'))}</code>",
        f"✉️ E-mail: {_esc(lead.get('email'))}",
        "",
        f"💬 Сообщение:\n{_esc(lead.get('message')) or '—'}",
        "",
        f"🌐 Источник: {_esc(lead.get('source', 'site'))}",
        f"🕐 Время: {_esc(lead.get('created_at'))}",
    ]
    return "\n".join(lines)


def bot_info() -> dict:
    """Проверка подключения бота (getMe) с кэшированием на 60 секунд."""
    cached = _INFO_CACHE["data"]
    if cached is not None and time.time() - _INFO_CACHE["at"] < _INFO_TTL:
        return cached

    data = _fetch_bot_info()
    _INFO_CACHE["at"] = time.time()
    _INFO_CACHE["data"] = data
    return data


def _fetch_bot_info() -> dict:
    if not _token():
        return {"ok": False, "error": "TELEGRAM_BOT_TOKEN не задан в .env"}
    try:
        r = requests.get(f"{API}/bot{_token()}/getMe", timeout=(4, 6))
        data = r.json()
        if data.get("ok"):
            u = data["result"]
            return {
                "ok": True,
                "username": "@" + u.get("username", ""),
                "name": u.get("first_name", ""),
            }
        return {"ok": False, "error": data.get("description", "ошибка API")}
    except requests.RequestException as e:
        return {"ok": False, "error": _safe_err(e)}


def send_lead(lead: dict) -> tuple[bool, str]:
    """Отправляет заявку в чат. Возвращает (успех, описание ошибки)."""
    if not _token() or not _chat_id():
        return False, "не заданы TELEGRAM_BOT_TOKEN или TELEGRAM_CHAT_ID"

    try:
        r = requests.post(
            f"{API}/bot{_token()}/sendMessage",
            json={
                "chat_id": _chat_id(),
                "text": format_lead(lead),
                "parse_mode": "HTML",
                "disable_web_page_preview": True,
            },
            timeout=(5, 10),
        )
        data = r.json()
        if data.get("ok"):
            return True, ""
        return False, _safe_err(data.get("description", "неизвестная ошибка Telegram"))
    except requests.RequestException as e:
        return False, _safe_err(e)
