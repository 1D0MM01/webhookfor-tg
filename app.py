"""Lead Bridge — сервер заявок: приём webhook со сайта -> Telegram.

Запуск:  uvicorn app:app --reload
Или:     python app.py
"""

import json
import os
import secrets

from contextlib import asynccontextmanager

from dotenv import load_dotenv
from fastapi import BackgroundTasks, FastAPI, Header, HTTPException, Request
from fastapi.responses import HTMLResponse, JSONResponse
from fastapi.templating import Jinja2Templates

import database as db
import telegram as tg

load_dotenv()


@asynccontextmanager
async def lifespan(_: FastAPI):
    db.init_db()
    yield


app = FastAPI(title="Lead Bridge", docs_url=None, redoc_url=None, lifespan=lifespan)
templates = Jinja2Templates(directory="templates")

WEBHOOK_SECRET = os.getenv("WEBHOOK_SECRET", "")


# страницы

@app.get("/", response_class=HTMLResponse)
def index(request: Request):
    return templates.TemplateResponse(
        request,
        "index.html",
        {
            "leads": db.list_leads(),
            "stats": db.stats(),
            "bot": tg.bot_info(),
            "secret_set": bool(WEBHOOK_SECRET),
        },
    )


@app.get("/demo", response_class=HTMLResponse)
def demo(request: Request):
    """Демо-форма сайта: показывает, как подключить webhook."""
    return templates.TemplateResponse(
        request, "demo.html", {"secret": WEBHOOK_SECRET}
    )


#API

@app.get("/api/leads")
def api_leads():
    return {"ok": True, "leads": db.list_leads()}


@app.get("/api/status")
def api_status():
    return {"ok": True, "bot": tg.bot_info(), "stats": db.stats()}


@app.post("/api/leads/{lead_id}/resend")
def api_resend(lead_id: int):
    """Повторная отправка. Обычная def — запрос к Telegram не блокирует event loop."""
    lead = db.get_lead(lead_id)
    if not lead:
        raise HTTPException(404, "заявка не найдена")
    ok, err = tg.send_lead(lead)
    if ok:
        db.mark_sent(lead_id)
    else:
        db.mark_error(lead_id, err)
    return {"ok": ok, "error": err or None}


@app.delete("/api/leads/{lead_id}")
async def api_delete(lead_id: int):
    with db.get_conn() as conn:
        conn.execute("DELETE FROM leads WHERE id=?", (lead_id,))
    return {"ok": True}


# вебхук

def _deliver(lead_id: int, lead: dict):
    """Отправляет заявку в Telegram и фиксирует результат в базе.

    Запускается в фоне после ответа сайту: форма клиента не должна ждать
    Telegram (иначе при недоступном API страница подвисает).
    """
    ok, err = tg.send_lead(lead)
    if ok:
        db.mark_sent(lead_id)
    else:
        db.mark_error(lead_id, err)


@app.post("/webhook")
async def webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_webhook_secret: str = Header(default=""),
):
    """Эндпоинт, на который сайт отправляет данные формы заявки."""
    if WEBHOOK_SECRET and not secrets.compare_digest(
        x_webhook_secret or "", WEBHOOK_SECRET
    ):
        raise HTTPException(status_code=401, detail="неверный секрет webhook'а")

    ctype = request.headers.get("content-type", "")
    if "json" in ctype:
        payload = await request.json()
    else:
        form = await request.form()
        payload = dict(form)

    if not isinstance(payload, dict) or not payload:
        raise HTTPException(status_code=400, detail="пустое тело запроса")

    # Унифицируем поля формы -> стандартные имена
    def pick(*keys):
        for k in keys:
            for name, val in payload.items():
                if str(name).lower() == k and str(val).strip():
                    return str(val).strip()
        return None

    lead = {
        "name": pick("name", "имя", "fullname", "fio"),
        "phone": pick("phone", "телефон", "tel"),
        "email": pick("email", "почта", "mail"),
        "message": pick("message", "сообщение", "comment", "text", "комментарий"),
        "source": pick("source", "источник") or "site",
        "raw_json": json.dumps(payload, ensure_ascii=False),
    }

    if not any([lead["name"], lead["phone"], lead["email"], lead["message"]]):
        raise HTTPException(
            status_code=400, detail="в запросе нет ни имени, ни телефона, ни e-mail"
        )

    lead_id = db.add_lead(lead)
    lead["id"] = lead_id

    # ответ сайту в тг сразу
    background_tasks.add_task(_deliver, lead_id, lead)

    return JSONResponse(
        {"ok": True, "id": lead_id, "queued": True, "status": "new"}
    )


@app.get("/webhook")
def webhook_info():
    return {
        "ok": True,
        "endpoint": "POST /webhook",
        "auth": "заголовок X-Webhook-Secret" if WEBHOOK_SECRET else "без секрета",
    }


@app.get("/health")
def health():
    """Лёгкий эндпоинт для проверки живости контейнера."""
    return {"ok": True}


def main():
    import uvicorn

    # Инициализация БД — в lifespan (работает и при uvicorn, и при python app.py)
    uvicorn.run(
        "app:app",
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "8000")),
    )


if __name__ == "__main__":
    main()
