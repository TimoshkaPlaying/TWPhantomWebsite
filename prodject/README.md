# Minecraft AutoDonate (Plugin Queue Edition)

Сайт автодоната для Minecraft-сервера с выдачей через плагин и очередью.

## Что реализовано

- Витрина товаров и оформление заказа.
- Статусы заказа по UUID.
- Скидки:
  - глобальная (на все товары);
  - индивидуальная (на конкретный товар).
- Админ-панель:
  - вход по паролю;
  - добавление/удаление товара;
  - установка скидок;
  - тестовая выдача без оплаты.
- Выдача через плагин:
  - при оплате создается запись в очереди `grants`;
  - если сервер неактивен, ничего не теряется, выдача ждет;
  - если игрок оффлайн и товар требует онлайн, выдача ждет входа игрока.

## Запуск

```bash
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload
```

Сайт: `http://127.0.0.1:8000`  
Админка: `http://127.0.0.1:8000/adminpanel`

## Переменные окружения

- `WEBHOOK_SECRET` - секрет для callback от платежки.
- `PLUGIN_TOKEN` - токен, которым плагин авторизуется к API сайта.
- `ADMIN_PASSWORD` - пароль входа в админ-панель.
- `SESSION_SECRET` - секрет cookie-сессий админки.
- `SERVER_IP` - IP/домен в виджете справа снизу.
- `SERVER_ONLINE` - онлайн сервера в виджете справа снизу.

## Безопасность (prodject)

- Документация FastAPI (`/docs`, `/redoc`, `/openapi.json`) отключена.
- Добавлены security headers (CSP, X-Frame-Options, X-Content-Type-Options и др.).
- Админ-панель перенесена на `/adminpanel`.
- Полностью скрыть фронтенд-код от просмотра в браузере технически нельзя: HTML/CSS/JS всегда отдаются клиенту.

## Как работает выдача через плагин

1. После успешной оплаты сайт переводит заказ в `paid` и кладет задачу в `grants (pending)`.
2. Плагин периодически запрашивает выдачи:
   - `POST /api/plugin/fetch`
   - передает `online_players`.
3. Сайт возвращает только выдачи, которые можно выполнить сейчас.
4. Плагин выполняет выдачу и отправляет подтверждение:
   - `POST /api/plugin/ack`
   - `success=true` или `false` с текстом ошибки.
5. При `success=false` задача возвращается в `pending` и повторится позже.
6. Если сервер выключен, очередь остается на сайте и не теряется.
7. Если игрок оффлайн и товар `requires_online=true`, задача будет ждать его входа.

### Пример `fetch`

```json
{
  "token": "PLUGIN_TOKEN",
  "online_players": ["Player_123", "Nick2"],
  "limit": 50
}
```

### Пример `ack`

```json
{
  "token": "PLUGIN_TOKEN",
  "grant_id": 10,
  "success": true
}
```

## Тест без оплаты

В админке есть блок "Тестовая выдача":
- укажи ник;
- укажи ID товара;
- запись сразу попадет в очередь `grants` с источником `admin_test`.

## Тест webhook оплаты

1. Создай заказ на сайте.
2. Скопируй `order_uid`.
3. Вызови:

```bash
curl -X POST http://127.0.0.1:8000/api/webhook/payment ^
  -H "Content-Type: application/json" ^
  -d "{\"secret\":\"super_secret_token\",\"order_uid\":\"UUID_ИЗ_ЗАКАЗА\",\"status\":\"paid\"}"
```

После этого выдача попадет в очередь плагина.

## Готовый плагин (Paper/Spigot)

Папка плагина: `minecraft-plugin/`

### Что умеет плагин

- Каждые N секунд отправляет список онлайн-игроков в сайт.
- Получает доступные выдачи (`/api/plugin/fetch`).
- Выполняет `resolved_command` от имени консоли сервера.
- Отправляет `ack` об успехе или ошибке (`/api/plugin/ack`).

### Сборка `.jar`

Требования: Java 17 + Maven.

```bash
cd minecraft-plugin
mvn -DskipTests package
```

Готовый файл: `minecraft-plugin/target/autodonate-plugin-1.0.0.jar`

### Установка

1. Положи jar в папку `plugins/` сервера Paper/Spigot.
2. Запусти сервер один раз.
3. Открой `plugins/TWAutoDonate/config.yml` и заполни:
   - `api-base-url` (URL твоего сайта),
   - `plugin-token` (должен совпадать с `PLUGIN_TOKEN` в `.env` сайта).
4. Перезапусти сервер.
