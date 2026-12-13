# Kittygram — контейнеры и CI/CD

Учебный проект: Django API, React, PostgreSQL и Nginx. Собственный репозиторий:
https://github.com/dogspace2004-eng/kittygram-final.

## Архитектура

Браузер обращается к gateway. Nginx направляет `/api/` и `/admin/` в backend,
раздаёт `/static/` из общего тома и `/media/` из тома фотографий. Остальные
маршруты обслуживает React. Django подключается к сервису `postgres`.

Тома `pg_data`, `static`, `media` сохраняются при пересоздании контейнеров.
Файлы React находятся в корне `static`, а JS/CSS React и статика Django —
в подпапке `static` этого тома. Поэтому backend получает `STATIC_ROOT=/static/static`,
а Nginx использует `alias /static/static/` для URL `/static/`.

Frontend-контейнер копирует собранный интерфейс в общий том и завершается с кодом 0.
Это штатный результат. Gateway запускается после завершения копирования.

## Переменные окружения

Полный пример без рабочих секретов: `_env.example` и идентичный `.env.example`.
Для локального запуска скопируйте пример в `.env` и задайте свои значения.
Файл `.env` исключён из Git.

| Переменная | Назначение |
|---|---|
| `POSTGRES_DB` | Название базы |
| `POSTGRES_USER` | Пользователь PostgreSQL |
| `POSTGRES_PASSWORD` | Пароль пользователя PostgreSQL |
| `DB_HOST` | Имя сервиса базы в сети Compose: `postgres` |
| `DB_PORT` | Порт базы в контейнерной сети: `5432` |
| `SECRET_KEY` | Постоянный секрет Django; рабочее значение не публикуется |
| `DEBUG` | `False` для сервера; строка явно преобразуется в bool |
| `ALLOWED_HOSTS` | Хосты через запятую, без схемы и порта |
| `CSRF_TRUSTED_ORIGINS` | Доверенные адреса со схемой и при необходимости портом, через запятую |
| `DOCKERHUB_USERNAME` | Владелец production-образов Docker Hub |

При отсутствии переменных настройки импортируются: `DEBUG=False`,
`ALLOWED_HOSTS=[]`, секрет создаётся через `get_random_secret_key()`.
В production нужен постоянный секрет: скрипт подготовки окружения сохраняет
существующий или создаёт его один раз, если он ещё не задан.

Пароли и прочие рабочие значения в `_env.example` вымышленные. Их нужно заменить.
Для генерации секрета можно использовать `python3 -c "import secrets; print(secrets.token_hex(32))"`.

## Локальный запуск

Выполнять из этой папки — `work/itmo/ci-cd/kittygram-final`.
Рядом находится другая, более ранняя копия проекта.

```sh
cp _env.example .env
# Заполните .env своими значениями.
docker compose up -d --build
docker compose exec backend python manage.py migrate --noinput
docker compose exec backend python manage.py collectstatic --noinput
```

Адрес локального сайта: http://localhost:9000.
В Compose сохранена публикация порта `9000:80` на всех интерфейсах хоста.

Создание администратора и тесты приложения:

```sh
docker compose exec backend python manage.py createsuperuser
docker compose exec backend python manage.py test
docker compose exec gateway nginx -t
```

Не удаляйте тома при обычном обновлении приложения.

## CI/CD

Пуш в `main` запускает:

1. PEP8, Django checks и API-тесты с PostgreSQL на Python 3.10, 3.11 и 3.12.
2. Отдельный job с готовыми тестами React.
3. Сборку и публикацию трёх образов Docker Hub после успешных тестов.
4. Копирование production Compose и скрипта окружения на сервер по SSH.
5. Подготовку `.env`, обновление контейнеров, миграции и сборку статики.
6. Проверку регистрации, входа, создания/редактирования кота, загрузки и выдачи
   фотографии, статики админки, маршрутов API и заголовка Server.
7. Полный набор приёмочных тестов `pytest` из корня проекта.
8. Telegram-уведомление только после успешных проверок развёрнутого сайта.

Pull request выполняет проверки без публикации и деплоя.
Для ручного повтора используется Workflow dispatch в GitHub Actions.
`kittygram_workflow.yml` — идентичная копия workflow для ревьюера.

### GitHub Secrets

Нужны `DOCKERHUB_USERNAME`, `DOCKERHUB_TOKEN`, `SSH_HOST`, `SSH_USER`, `SSH_KEY`,
`ENV_FILE`, `TELEGRAM_CHAT_ID`, `TELEGRAM_TOKEN`.

`ENV_FILE` содержит строки в формате `.env`, минимум три `POSTGRES_*` переменные.
Предпочтительно заполнить все переменные по примеру. Скрипт `scripts/prepare_env.py`
дополняет отсутствующие DB_HOST/DB_PORT, хосты из `tests.yml`, CSRF и постоянный
секрет, сохраняет `.env` с правами 0600. Значения секретов в лог не выводятся.
При пустом или неполном ENV_FILE прежний `.env` не перезаписывается.

Docker Hub-образы должны быть публичными. На сервере должны быть установлены
Docker, Compose и Python 3; SSH-пользователь должен иметь доступ к Docker.

### Переход со старого SQLite

Если запущенный backend использует SQLite, workflow перед заменой контейнера
сохраняет JSON-резервную копию данных в `~/kittygram-final/backups/` с закрытыми
правами. После миграций копия загружается в PostgreSQL только при отсутствии
пользователей и котов в новой базе. При наличии данных автоматическое слияние
останавливается, резервная копия сохраняется для ручного разбора. Сами media-файлы
остаются в томе. Эту ветку нужно проверить при первом обновлении старого проекта.

## Ручная проверка развёрнутого сайта

С установленными зависимостями backend:

```sh
python scripts/check_deployment.py http://51.250.73.102:9000
python scripts/check_deployment.py http://51.250.73.102:9000 --functional
pytest
```

Первая команда выполняет проверки чтения. Флаг `--functional` дополнительно
создаёт временного пользователя и кота с изображением, проверяет редактирование
и выдачу фотографии, затем удаляет созданные записи. Загруженный файл фотографии
может остаться в media: Django по умолчанию не удаляет файлы вместе с моделью.

`server_tokens off` скрывает номер версии Nginx, но заголовок `Server: nginx`
может остаться. Если перед контейнером работает ещё один системный Nginx,
отключить выдачу версии нужно и в его конфигурации, затем выполнить
`sudo nginx -t` и `sudo systemctl reload nginx`.

## Учебная ВМ и окно ревью

- Шаблон: `cse-linux`, ресурс `workspace`.
- ID пользователя в сервисе учебных окружений: `s14642078`.
- UUID окружения: `b35fb0e6-0b8e-4801-89f5-490881cd9741`.
- Адрес из `tests.yml`: http://51.250.73.102:9000.
- Согласованное окно: **14 декабря 2026 года, 08:00–10:00, Europe/Moscow**.
- Кабинет: https://infra.education-services.ru/activate/cse-linux.

В `EDU_PROVISIONING_ID` указывается ID пользователя, а не UUID окружения
с добавленной буквой `s`.

Учебная ВМ автоматически останавливается по окончании сеанса. Для ревью нужно
запустить её в нужное утро, дождаться готовности и проверить, что срок сеанса
покрывает окно проверки. Создание расписания само по себе здесь не выполнено.
Наличие `restart: unless-stopped` помогает контейнерам стартовать после
включения Docker, но не включает выключенную ВМ в облаке.

После запуска проверьте сайт указанными выше командами. Если контейнеры не
поднялись, на сервере выполните из `~/kittygram-final`:

```sh
docker compose -f docker-compose.production.yml up -d
docker compose -f docker-compose.production.yml ps
docker compose -f docker-compose.production.yml logs --tail=80 backend gateway
```
