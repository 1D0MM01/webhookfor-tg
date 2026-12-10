# Lead Bridge

Портфолио-проект: Python-сервер, который принимает данные формы заявки с
определенной части сайта (webhook) и пересылает их в Telegram-бота.

```
Сайт (форма) ──POST /webhook──▶ FastAPI-сервер ──▶ Telegram-бот
                                   │
                                   └──▶ SQLite (leads.db) + веб-панель
```

## Возможности

- `POST /webhook` — приём заявок (JSON или form-data), опциональная
  авторизация заголовком `X-Webhook-Secret`
- Отправка в Telegram через Bot API, повторная отправка из панели
- Локальная веб-панель: статистика, список заявок, статусы, удаление
- Заявки хранятся в SQLite даже при недоступном Telegram
- Демо-форма `/demo` для быстрой проверки

## Установка

```bash
python -m venv .venv
.venv\Scripts\activate        # Windows
pip install -r requirements.txt
copy .env.example .env        # и заполните
```

В `.env` укажите:

| Переменная | Описание |
|---|---|
| `TELEGRAM_BOT_TOKEN` | токен от @BotFather |
| `TELEGRAM_CHAT_ID` | id чата (узнать у @userinfobot) |
| `WEBHOOK_SECRET` | секрет для заголовка `X-Webhook-Secret` |
| `HOST`, `PORT` | адрес сервера (по умолчанию 127.0.0.1:8000) |

## Запуск

```bash
python app.py
# или
uvicorn app:app --reload
```

- Панель: http://127.0.0.1:8000/
- Демо-форма: http://127.0.0.1:8000/demo
- Health-check: http://127.0.0.1:8000/health

> Страница `/demo` подставляет `WEBHOOK_SECRET` прямо в HTML — это удобно для
> локального теста, но панель и демо лучше не выкладывать в публичный доступ.

## Запуск в Docker

```bash
cp .env.example .env     # заполните токен и chat_id
docker compose up -d --build
```

- Панель: http://127.0.0.1:8000/
- Логи: `docker compose logs -f`
- Стоп: `docker compose down` (заявки сохраняются в томе `leads-data`)

Что важно:

- `.env` не попадает в образ (исключён в `.dockerignore`) — значения
  передаются контейнеру через `env_file`
- база лежит в томе `/data`, поэтому `docker compose down -v` удалит заявки
- имя проекта задано в `docker-compose.yml` (`name: lead-bridge`), потому что
  имя папки с кириллицей не подходит Docker Compose
- эндпоинт `/health` используется как `HEALTHCHECK` контейнера

Пример запроса к контейнеру:

```bash
curl -X POST http://127.0.0.1:8000/webhook ^
  -H "Content-Type: application/json" ^
  -H "X-Webhook-Secret: change-me-please" ^
  -d "{\"name\":\"Иван\",\"phone\":\"+7 999 000-00-00\"}"
```

Ответ приходит сразу, отправка в Telegram выполняется в фоне:

```json
{"ok": true, "id": 1, "queued": true, "status": "new"}
```

## Подключение к сайту

Добавьте на нужную страницу (только в этот блок формы):

```html
<form id="lead-form">
  <input name="name"    placeholder="Имя">
  <input name="phone"   placeholder="Телефон">
  <input name="email"   type="email" placeholder="E-mail">
  <textarea name="message" placeholder="Сообщение"></textarea>
  <button type="submit">Отправить</button>
</form>

<script>
document.getElementById('lead-form').addEventListener('submit', async (e) => {
  e.preventDefault();
  const form = e.target;
  await fetch('https://ваш-домен/webhook', {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      'X-Webhook-Secret': 'change-me-please'   // == WEBHOOK_SECRET
    },
    body: JSON.stringify(Object.fromEntries(new FormData(form)))
  });
  form.reset();
  alert('Спасибо! Заявка отправлена.');
});
</script>
```

Пример запроса вручную (curl):

```bash
curl -X POST http://127.0.0.1:8000/webhook ^
  -H "Content-Type: application/json" ^
  -H "X-Webhook-Secret: change-me-please" ^
  -d "{\"name\":\"Иван\",\"phone\":\"+7 999 000-00-00\",\"message\":\"Нужен сайт\"}"
```

Сервер принимает и `application/json`, и обычную `application/x-www-form-urlencoded`
форму, а также понимает русские названия полей (`имя`, `телефон`, `сообщение`).

## Структура

```
app.py            # FastAPI: webhook + веб-панель + API
database.py       # работа с SQLite (путь задаётся переменной DB_FILE)
telegram.py       # отправка сообщений через Bot API
templates/index.html  # страница панели
templates/demo.html   # демо-форма для проверки
Dockerfile        # сборка образа
docker-compose.yml    # запуск + том для базы
.dockerignore     # что не попадает в образ
LICENSE           # лицензия MIT
leads.db          # создаётся автоматически (в Docker — в томе)
.env              # настройки (не коммитить)
```

## Статус и план развития

Работает: приём заявок (JSON/form-data), отправка в Telegram, хранение в
SQLite, веб-панель со статистикой, повторная отправка, Docker-развёртывание.

План развития:

- [ ] Авторизация веб-панели (сейчас панель рассчитана на локальный доступ)
- [ ] Rate-limit на `POST /webhook`
- [ ] Повторные отправки при недоступном Telegram (retry с backoff)
- [ ] Валидация `.env` при старте — сразу сообщать об ошибке, а не в рантайме
- [ ] Тесты и CI (GitHub Actions)
- [ ] Опция PostgreSQL вместо SQLite

## Лицензия

Проект распространяется по лицензии [MIT](LICENSE) — можно свободно
использовать как референс или основу для своего сервиса, с сохранением
уведомления об авторстве.
