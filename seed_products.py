"""Скрипт заполнения БД товарами из файла товары.xlsx.

Запуск из корня проекта:
    python seed_products.py
    python seed_products.py --xlsx путь/к/файлу.xlsx
    python seed_products.py --database-url postgresql+psycopg://...
    python seed_products.py --db путь/к/sqlite.db

Файл товары.xlsx должен лежать в папке проекта (на уровень выше приложения).
Перед запуском применить `flask db upgrade`. Внимание: `clean_db()` удаляет товары,
связи, изображения и обращения; использовать только на отдельной пустой БД.
"""

import argparse
import math
import os
import random
import sys
from datetime import datetime, timezone
from typing import Optional

# Путь к приложению
PROJECT_DIR = os.path.dirname(os.path.abspath(__file__))
APP_DIR = os.path.join(PROJECT_DIR, "./")
sys.path.insert(0, APP_DIR)

from openpyxl import load_workbook

from app import create_app
from app.extensions import db
from app.modules.catalog.constants import DEFAULT_PRODUCT_MARKETPLACE_STATUS, PRICE_TYPES, PRODUCT_MARKETPLACE_STATUS_CODES, PRODUCT_MARKETPLACE_STATUS_NOT_PLACED, WAREHOUSES, WB_MARKETPLACE_TYPE
from app.modules.catalog.models import (
    Category,
    Marketplace,
    Primitive,
    Product,
    ProductMarketplace,
    ProductImage,
    Warehouse,
    PriceType,
    product_primitives,
)
from app.modules.settings.constants import DEFAULT_CATEGORY_NAME
from app.modules.auth.models import User
from app.modules.feedback.models import Feedback

DEFAULT_XLSX = os.path.join(PROJECT_DIR, "товары.xlsx")

# Магазины: (имя, тип, short_name)
SHOPS: list[tuple[str, str, str]] = [
    ("Яндекс ПШТ", "Яндекс", "Я_ПШТ"),
    ("Озон ПШТ", "Озон", "О_ПШТ"),
    ("WB ПШТ", "WB", "WB_ПШТ"),
    ("Яндекс Соловьев", "Яндекс", "Я_Сол"),
    ("Озон Соловьев", "Озон", "О_Сол"),
    ("WB Соловьев", "WB", "WB_Сол"),
]

# Соответствие колонок файла магазинам
SHOP_COLUMNS: dict[str, int] = {
    "Я_ПШТ": 6,
    "О_ПШТ": 7,
    "WB_ПШТ": 8,
    "Я_Сол": 9,
    "О_Сол": 10,
    "WB_Сол": 11,
}


def get_or_create_shop(name: str, mtype: str, short_name: str) -> Marketplace:
    """Возвращает существующий или создаёт новый маркетплейс."""
    shop = Marketplace.query.filter_by(name=name).first()
    if shop is None:
        shop = Marketplace(
            name=name,
            marketplace_type=mtype,
            short_name=short_name,
        )
        db.session.add(shop)
        db.session.flush()
    else:
        shop.marketplace_type = mtype
        shop.short_name = short_name
    return shop


def get_or_create_category(name: Optional[str]) -> Category:
    """Возвращает существующую или создаёт новую категорию."""
    if not name:
        name = DEFAULT_CATEGORY_NAME
    name = str(name).strip()
    category = Category.query.filter_by(name=name).first()
    if category is None:
        category = Category(name=name)
        db.session.add(category)
        db.session.flush()
    return category


def get_or_create_primitive(sku) -> Optional[Primitive]:
    """Возвращает существующий или создаёт новый примитив с ценой 0."""
    if not sku or str(sku).strip() in ("", "0", "-"):
        return None
    sku = str(sku).strip()
    primitive = Primitive.query.filter_by(sku=sku).first()
    if primitive is None:
        primitive = Primitive(
            sku=sku,
            name=sku,
            price=0,
        )
        db.session.add(primitive)
        db.session.flush()
    return primitive


def _column_index(header: list[object], name: str) -> int | None:
    """Возвращает индекс колонки; `header`, `name`; `int | None`; нет колонки -> `None`."""
    if name not in header:
        return None
    return header.index(name)


def _optional_float(value: object) -> float | None:
    """Приводит значение ячейки к float или возвращает None.

    Особенности работы: пустые, некорректные, NaN и inf -> None; запятая как десятичный разделитель.

    Аргументы:
        value (object): значение ячейки xlsx.

    Возвращает:
        float | None: число или None.

    Исключения:
        нет.
    """
    if value is None:
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        number = float(str(value).strip().replace(",", "."))
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number):
        return None
    return number


def _optional_int(value: object) -> int | None:
    """Приводит значение ячейки к int >= 1 или возвращает None.

    Особенности работы: пустые, bool, некорректные, NaN/inf, дробные и `<1` -> None.

    Аргументы:
        value (object): значение ячейки xlsx.

    Возвращает:
        int | None: целое число >=1 или None.

    Исключения:
        нет.
    """
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, str) and not value.strip():
        return None
    try:
        number = float(str(value).strip())
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number < 1 or not number.is_integer():
        return None
    return int(number)


def clean_db() -> None:
    """Очищает товары и связи (примитивы и категории не удаляем)."""
    db.session.execute(product_primitives.delete())
    ProductMarketplace.query.delete()
    ProductImage.query.delete()
    Product.query.delete()
    Feedback.query.delete()
    db.session.commit()


def seed(xlsx_path: str) -> None:
    """Основная функция заполнения БД."""
    if not os.path.exists(xlsx_path):
        print(f"Файл не найден: {xlsx_path}")
        sys.exit(1)

    app = create_app()
    with app.app_context():
        try:
            clean_db()

            # Склады для `primitive_stock`; clean_db не удаляет `warehouses`.
            for code, name in WAREHOUSES:
                if Warehouse.query.filter_by(code=code).first() is None:
                    db.session.add(Warehouse(code=code, name=name, active=True))

            # Типы цены для `primitive_prices`; не склады.
            for code, name in PRICE_TYPES:
                if PriceType.query.filter_by(code=code).first() is None:
                    db.session.add(PriceType(code=code, name=name, active=True))
            db.session.commit()

            # Создаём магазины
            shops: dict[str, Marketplace] = {}
            for name, mtype, short_name in SHOPS:
                shop = get_or_create_shop(name, mtype, short_name)
                shops[short_name] = shop
            db.session.commit()

            wb = load_workbook(xlsx_path, data_only=True)
            ws = wb.active

            header = [cell.value for cell in ws[1]]
            idx_sku = header.index("кб")
            idx_name = header.index("Название")
            idx_price = header.index("фиксированная цена, USD")
            idx_cat = header.index("Категория")
            idx_prim = [header.index(f"Примитив {i}") for i in (1, 2, 3)]
            # Габариты для обмена с маркетплейсами; вес кг, размеры см.
            idx_weight = _column_index(header, "weight")
            idx_length = _column_index(header, "length")
            idx_width = _column_index(header, "width")
            idx_height = _column_index(header, "height")
            # WB subjectID для комиссии WB; опциональная колонка, старый xlsx не ломается.
            idx_wb_subject_id = _column_index(header, "wb_subject_id")

            created_products = 0
            skipped = 0
            seen_skus: set[str] = set()

            for row in ws.iter_rows(min_row=2, values_only=True):
                sku = row[idx_sku]
                if not sku:
                    continue
                sku = str(sku).strip()
                if sku in ("", "-", "0") or sku in seen_skus:
                    skipped += 1
                    continue
                seen_skus.add(sku)

                name = row[idx_name] or sku
                price = row[idx_price]
                category_name = row[idx_cat]

                category = get_or_create_category(category_name)
                product_wb_subject_id = _optional_int(row[idx_wb_subject_id]) if idx_wb_subject_id is not None else None

                product = Product(
                    sku=sku,
                    name=str(name).strip(),
                    # NOT NULL: пустая цена → 0. В источнике только цена Озона; остальные цены копируем из неё.
                    price_ozon=price or 0,
                    price_yandex=price or 0,
                    price_wb=price or 0,
                    category_id=category.id,
                    weight=_optional_float(row[idx_weight]) if idx_weight is not None else None,
                    length=_optional_float(row[idx_length]) if idx_length is not None else None,
                    width=_optional_float(row[idx_width]) if idx_width is not None else None,
                    height=_optional_float(row[idx_height]) if idx_height is not None else None,
                )
                db.session.add(product)
                db.session.flush()

                # Состав (дедупликация примитивов внутри товара)
                prim_qty: dict[int, int] = {}
                for pi in idx_prim:
                    prim_sku = row[pi]
                    primitive = get_or_create_primitive(prim_sku)
                    if primitive is not None:
                        prim_qty[primitive.id] = prim_qty.get(primitive.id, 0) + 1
                for prim_id, qty in prim_qty.items():
                    db.session.execute(
                        product_primitives.insert().values(
                            product_id=product.id,
                            primitive_id=prim_id,
                            quantity=qty,
                        )
                    )

                # Размещения
                for short_name, col_idx in SHOP_COLUMNS.items():
                    status = row[col_idx]
                    if status is None:
                        status = DEFAULT_PRODUCT_MARKETPLACE_STATUS
                    status = str(status).strip()
                    if status not in PRODUCT_MARKETPLACE_STATUS_CODES:
                        status = PRODUCT_MARKETPLACE_STATUS_NOT_PLACED
                    shop = shops[short_name]
                    link = ProductMarketplace(
                        product_id=product.id,
                        marketplace_id=shop.id,
                        status=status,
                        external_offer_id=sku,
                        # WB per-link; source `wb_subject_id` копируется на каждую WB-связь.
                        wb_subject_id=product_wb_subject_id if shop.marketplace_type == WB_MARKETPLACE_TYPE else None,
                    )
                    db.session.add(link)

                created_products += 1

                if created_products % 100 == 0:
                    db.session.commit()
                    print(f"Создано товаров: {created_products}")

            # Демонстрационные обращения обратной связи
            demo_feedbacks = [
                ("Не работает кнопка отправки", "При нажатии на кнопку отправки формы ничего не происходит.", "question"),
                ("Предлагаю добавить экспорт в Excel", "Было бы удобно выгружать список товаров в Excel.", "suggestion"),
                ("Ошибка при сохранении товара", "При сохранении товара с пустым SKU появляется ошибка 500.", "bug"),
                ("Как изменить цену?", "Не могу найти, где изменить цену продажи товара.", "question"),
                ("Добавьте фильтр по категории", "В списке товаров нужен фильтр по категории.", "suggestion"),
                ("Неверный расчёт комиссии", "Комиссия FBS считается неверно для товара с ценой 0.", "bug"),
                ("Где посмотреть остатки?", "Не вижу остатков на складах в карточке товара.", "question"),
                ("Сделайте тёмную тему", "Хотелось бы тёмную тему интерфейса.", "suggestion"),
                ("Страница 404 не работает", "При переходе на несуществующую страницу нет редиректа.", "bug"),
                ("Как добавить фото?", "Не понятно, как загрузить фото товара.", "question"),
                ("Улучшите поиск", "Поиск не находит товары по части названия.", "suggestion"),
                ("Ошибка в пагинации", "На последней странице пагинация показывает лишнюю страницу.", "bug"),
                ("Где настройки магазина?", "Не могу найти настройки магазина Ozon.", "question"),
                ("Добавьте массовое редактирование", "Нужна возможность массового изменения цен.", "suggestion"),
                ("Неверный курс доллара", "Курс доллара не обновляется автоматически.", "bug"),
                ("Как удалить товар?", "Кнопка удаления не работает для обычного пользователя.", "question"),
                ("Сделайте мобильную версию", "Интерфейс неудобен на телефоне.", "suggestion"),
                ("Ошибка CSRF при отправке формы", "При отправке формы обратной связи ошибка CSRF.", "bug"),
                ("Как импортировать товары?", "Не понятно, как импортировать товары из файла.", "question"),
                ("Добавьте уведомления", "Хотелось бы получать уведомления о новых заказах.", "suggestion"),
                ("Ошибка при удалении категории", "При удалении категории товары не переезжают в дефолтную.", "bug"),
                ("Где список пользователей?", "Не вижу список пользователей в админке.", "question"),
                ("Улучшите фильтры", "Фильтры в каталоге не сохраняются при переходе.", "suggestion"),
                ("Неверный расчёт наценки", "Наценка в % считается от цены продажи, а не от входа.", "bug"),
            ]

            statuses = ["new", "viewed", "in_progress", "done"]
            all_users = User.query.all()
            for i, (title, text, ftype) in enumerate(demo_feedbacks):
                user = random.choice(all_users) if all_users and random.random() > 0.3 else None
                fb = Feedback(
                    title=title,
                    text=text,
                    email=user.email if user else f"user{i}@example.com",
                    type=ftype,
                    status=random.choice(statuses),
                    active=True,
                    user_id=user.id if user else None,
                    created_at=datetime.now(timezone.utc),
                )
                db.session.add(fb)

            db.session.commit()
            print(f"Готово. Всего товаров: {created_products}, пропущено: {skipped}, обращений: {len(demo_feedbacks)}")

        except Exception as error:
            db.session.rollback()
            print(f"Ошибка: {error}")
            sys.exit(1)


def main() -> None:
    """Точка входа."""
    parser = argparse.ArgumentParser(description="Заполнение БД товарами из xlsx")
    parser.add_argument(
        "--xlsx",
        default=DEFAULT_XLSX,
        help="Путь к файлу товары.xlsx",
    )
    parser.add_argument(
        "--db",
        default=None,
        help="Путь к SQLite-базе (только если явно выбрана SQLite)",
    )
    parser.add_argument(
        "--database-url",
        default=None,
        help="Database URL (например, PostgreSQL); переопределяет SQLALCHEMY_DATABASE_URI",
    )
    args = parser.parse_args()

    # Без явного переопределения сохраняем SQLALCHEMY_DATABASE_URI, в том числе PostgreSQL.
    if args.database_url:
        os.environ["SQLALCHEMY_DATABASE_URI"] = args.database_url
    elif args.db:
        db_path = os.path.abspath(args.db)
        os.environ["SQLALCHEMY_DATABASE_URI"] = f"sqlite:///{db_path}"

    seed(args.xlsx)


if __name__ == "__main__":
    main()