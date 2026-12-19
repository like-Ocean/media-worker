# Media-worker

Фоновая обработка документов и изображений, презентаций, аудио и видео, генерация конспектов и обслуживание хранилища. Используется очередь в PostgreSQL. Для работы нужен API с миграцией `e267dd400e54` или новее. Схемой базы управляет API.

Для генерации конспектов worker обращается к Timeweb или OpenRouter. Генерацию тестов и обратную связь студентам выполняет API. Формат раздела конспекта описан в [схеме](contracts/summary_schemas.py).

## Локальная разработка

При расположении проектов рядом задайте в `.env.worker` значение `MEDIA_STORAGE_ROOT=../AI_Classes`. Контейнер получит только три каталога хранилища. На другом сервере укажите путь к общей файловой системе. Используйте один экземпляр или согласуйте число процессов с лимитами очереди.

## Два сервера

На хосте API используйте `docker-compose.yml` вместе с `compose.servers.yml` и инструкцию `docs/two-servers.md` из AI_Classes. На хосте worker используйте команды ниже. В `.env.worker` задайте `DB_HOST` равным приватному адресу хоста API и укажите `MEDIA_STORAGE_ROOT` с абсолютным путём к общему хранилищу. Миграции выполняет API. До проверки монтирования и межмашинных блокировок отключите очистку через `STORAGE_CLEANUP_ENABLED=false`.

В журналах worker события `job.started`, `job.completed` и `job.failed` содержат идентификатор `job_id`. Он совпадает с `task_id` ответа API. Для диагностики попыток используйте поле `attempt`.

## Запуск

1. Создайте в корне проекта файл `.env.worker` с параметрами подключения к общей базе. Укажите `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` и `DB_PASSWORD`. Для проверки на macOS в OrbStack можно использовать `host.docker.internal`. На отдельных серверах используйте приватную сеть.
2. Смонтируйте общие с API каталоги `uploads/`, `upload_staging/` и `processed/` в корне проекта. Проверьте поддержку блокировок и атомарного переименования. Установите `STORAGE_CLEANUP_ENABLED=false` до проверки общего хранилища. Внутренние пути контейнера оставьте как в [Compose](docker-compose.yml). Каталог `worker_models/` предназначен для локального кеша Whisper.
3. Согласуйте профили транскрибации, конвертации и конспектов с API. Для OpenRouter задайте `AI_PROVIDER=openrouter`, `OPENROUTER_MODEL` и `OPENROUTER_API_KEY`. Для отдельных экземпляров оставьте `WORKER_ID` пустым или задайте разные значения.

```bash
docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml build worker
docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml run --rm --no-deps worker python -m unittest discover -s tests
docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml up -d worker
docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml ps
docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml logs --tail 50 worker
```

После подключения к очереди ожидается статус `healthy`. Для остановки выполните `docker compose --env-file .env.worker -p lotos-media -f docker-compose.yml down`.

Проверки внутри образа выполняются без обращения к БД. Для интеграционной проверки через API загрузите текстовый файл, вызовите `POST /api/files/{id}/document`, дождитесь `done` через `GET /api/jobs/{task_id}` и запросите `GET /api/files/{id}/document/result` от имени владельца.

[Контракты очереди](contracts/media_jobs.py) и [интерфейс применения результатов](contracts/media_results.py) должны оставаться совместимыми с API. Сначала обновите схему базы, затем worker и API. Перед несовместимым изменением формата завершите старые задачи или сохраните поддержку обеих версий.
