# Преддипломная практика muiv

Отчетный проект по преддипломной практике

## Расширения админ-панели

Админка (`app/modules/admin`) — хост. Разделы каталога подключаются к ней как
расширения через реестр `app/registry.py`:

- `AdminExtension.blueprint_path` — блюпринт расширения (`модуль:имя`), его модели
  импортируются из `AdminExtension.models` до первого запроса;
- `AdminExtension.menu` — пункты сайдбара (секция, заголовок, endpoint и
  endpoint'ы для подсветки);
- `AdminExtension.breadcrumbs` — описание разделов для хлебных крошек.

Общие шаблоны лежат в `app/templates/structure/` (`admin_base.html`,
`admin_sidebar.html`, `pagination.html`). Шаблоны расширения — в его собственном
`templates/<ключ>/`, чтобы не было коллизий имён.

Чтобы добавить расширение, создайте блюпринт и добавьте один `AdminExtension`
в `ADMIN_EXTENSIONS`. Правки в сайдбаре и breadcrumbs не нужны.

## Импорт данных из Ozon

Кнопка «Обновить из Ozon» на вкладке «Цены» запрашивает
`/v5/product/info/prices` и сохраняет цены, все виды комиссий, логистику,
эквайринг, индексы цен и акции.

- В карточке магазина «Озон» заполните `Api-ключ` и `Client-Id`.
- В форме товара у каждой связи с магазином укажите `offer_id` — артикул
  товара в Ozon. Без него товар пропускается.
- Полный ответ API хранится в `ProductMarketplace.ozon_data` (JSON), а проценты
  комиссий, цена и дата обновления — в отдельных колонках. Значение `15`
  из API сохраняется как `0.15` (15 %).
- При ошибке API старые данные не затираются, а причина пишется в `ozon_error`.

Клиент API лежит в `app/modules/catalog/integrations/ozon.py`, сервис импорта —
в `app/modules/catalog/ozon_import.py`. Новые маркетплейсы подключаются записью
в `CLIENTS` в `app/modules/catalog/integrations/__init__.py`.

После обновления схемы примените миграции: `flask db upgrade`.

## Docker Compose

### Локально

```sh
cd muiv_vkr
cp .env.example .env
# Заполнить POSTGRES_PASSWORD, SECRET_KEY, MARKETPLACE_FERNET_KEY.
# Эадать POSTGRES_DB, POSTGRES_USER, APP_PORT, ADMINER_PORT.

docker compose build app
docker compose run --rm app flask db upgrade
docker compose up -d
```

Приложение открыть на `http://localhost:5000`, Adminer — на `http://127.0.0.1:8080`.
`APP_PORT` и `ADMINER_PORT` меняют внешние порты; app внутри контейнера всегда `5000`, Adminer внутри контейнера `8080`.
Если `.env` уже есть, `cp` пропустить. `.env` не коммитить; `.env.example` содержит только пустые placeholders.

### Сервер

```sh
git clone https://github.com/denkadove/muiv_vkr.git
cd muiv_vkr
cp .env.example .env
chmod 600 .env

# Заполнить production-значения ниже; secrets не хранить в Git.
docker compose build app
docker compose run --rm app flask db upgrade
docker compose up -d
```

Обязательные значения `.env`:

```text
POSTGRES_DB=my_database
POSTGRES_USER=my_user
POSTGRES_PASSWORD=<сильный-пароль>
SECRET_KEY=<отдельный-случайный-секрет>
MARKETPLACE_FERNET_KEY=<Fernet-key>
```

`POSTGRES_DB`, `POSTGRES_USER`, `POSTGRES_PASSWORD` должны совпадать с PostgreSQL; их Compose подставляет в `SQLALCHEMY_DATABASE_URI`.

`POSTGRES_PASSWORD` - `openssl rand -hex 32`.

На новом пустом инстансе первый `docker compose run` запускает `db` и создает PostgreSQL database/user/password из `POSTGRES_*`; `flask db upgrade` создает таблицы. 

Если `postgres_data` уже инициализирован, подключаться с существующей пустой базе; изменение `POSTGRES_*` не пересоздает db/user/password. 

На пустой базе `CREATE DATABASE`, `flask db init` не нужны.

`SECRET_KEY` — отдельное случайное значение, например `openssl rand -hex 32`.

`MARKETPLACE_FERNET_KEY` — один раз сгенерировать `Fernet.generate_key().decode("ascii")` (Python `cryptography`), сохранить key securely; без key сохраненные API-ключи маркетплейсов нельзя расшифровать.

`MAIL_*` задавать только для восстановления пароля. `SQLALCHEMY_DATABASE_URI` для Docker Compose не нужен; она нужна только при запуске Flask вне Compose.
### Adminer

Adminer доступен только на `127.0.0.1`, raw PostgreSQL наружу не публикуется; `db` не имеет `ports`.
Application и Adminer подключаются к `db`. Для Adminer указать:

```text
System: PostgreSQL
Server: db
Username: значение POSTGRES_USER
Password: значение POSTGRES_PASSWORD
Database: значение POSTGRES_DB
```

На server Adminer открыть локально или через SSH tunnel, например:

```sh
ssh -L 8080:127.0.0.1:8080 <user>@<server>
```

Затем `http://127.0.0.1:8080`. Если `ADMINER_PORT` изменен, использовать его. Не открывать Adminer публично без отдельной auth + HTTPS + access restriction.

### Redeploy и остановка

```sh
git pull
docker compose build app
docker compose run --rm app flask db upgrade
docker compose up -d --force-recreate app
```

Persistent volumes: `postgres_data`, `instance_data`, `uploads_data`, `logs_data`; `/app/instance/reports`, `/app/app/static/uploads`. 

Остановить без удаления данных: `docker compose down`. 

**Не использовать `docker compose down -v`.