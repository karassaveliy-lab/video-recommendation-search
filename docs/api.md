# API

Машиночитаемая схема OpenAPI доступна на `/openapi.json`. Ошибки содержат `error` и `request_id`. Заголовок ответа `X-Request-ID` связывает запрос с журналом.

| Метод | Путь | Назначение |
|---|---|---|
| GET | /health | Проверка PostgreSQL, Qdrant и .NET ranker |
| POST | /users | Создание пользователя |
| PUT | /users/{id}/preferences | Категории и исключённые теги |
| GET | /users/{id}/profile | Снимок профиля |
| POST | /events | Идемпотентное событие |
| POST | /recommendations | Лента |
| POST | /search | Поиск |
| POST | /videos | Загрузка MP4 в live, multipart |
| GET | /videos/{id} | Анализ и статус |
| GET | /videos/{id}/frames/{number} | Кадр live-анализа |
| GET | /media/{id} | Готовое видео |
| GET | /jobs/{id} | Статус задания |
| POST | /jobs/{id}/retry | Повтор failed-задания |
| POST | /videos/{id}/hide | Скрытие видео |

## Примеры JSON

`POST /recommendations`

```json
{
  "user_id": "demo-food",
  "limit": 10,
  "strategy": "hybrid",
  "filters": {
    "location": {"lat": 55.75, "lon": 37.61},
    "radius_km": 15,
    "excluded_tags": ["technology"]
  },
  "session_context": {"mood": "romantic", "occasion": "couple"}
}
```

Ответ содержит `score_components`, `reason` и признак `exploration`.

`POST /search`

```json
{"query":"Компьютер на Ryzen","mode":"hybrid","limit":10}
```

Режимы — `lexical`, `dense`, `hybrid`. Результат содержит `source_ranks`, `exact_match` и `fusion_score`. Поле `fallback` объясняет отсутствие семантической ветки.

`POST /events`

```json
{
  "event_id": "211ca2f9-15b3-4f4a-9dd3-f343f6d85b82",
  "user_id": "demo-food",
  "video_id": "demo-001",
  "event_type": "like"
}
```

При повторной отправке UUID поле `inserted` равно false. Для нового действия нужен новый UUID. Для `view_end` передайте `active_watch_ms`, `duration_ms` и `playback_id` в `properties`.

## Загрузка

`POST /videos` принимает поля `file`, `title`, `category`, `processing_consent=true`, опционально `city`, `lat`, `lon`. Ответ 202 содержит `video_id` и `job_id`. Проверяйте статус задания через GET. При failed причина представлена кодом типа ошибки. После исправления причины можно повторить задание.

