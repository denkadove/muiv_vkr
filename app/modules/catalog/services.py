"""Сервисный слой каталога: бизнес-логика, независимая от HTTP."""

import os
import urllib.parse
import urllib.request
import uuid
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from flask import request
from sqlalchemy.exc import IntegrityError

from app.extensions import db
from app.modules.catalog.constants import (
    ALLOWED_CERT_EXTENSIONS,
    ALLOWED_IMAGE_EXTENSIONS,
    ALLOWED_MARKETPLACE_TYPES,
    CURRENCY_RUB,
    CURRENCY_USD,
    DEFAULT_PRODUCT_MARKETPLACE_STATUS,
    IMPORT_LINK_FIELDS,
    MAX_FEED_SIZE,
    MAX_PRODUCT_IMAGES,
    OZON_MARKETPLACE_TYPE,
    PRICE_FEED_MAPPING,
    PRICE_FIELD_OZON,
    PRICE_FIELD_WB,
    PRICE_FIELD_YANDEX,
    PRICE_TYPE_004,
    PRICE_TYPE_208,
    PRICE_TYPE_213,
    PRICE_TYPES,
    STOCK_FEED_MAPPING,
    WAREHOUSE_MSK,
    WAREHOUSE_SPB_BSHO,
    WAREHOUSE_SPB_OSH,
    WAREHOUSE_SPB_SVH,
    WAREHOUSE_SPB_TP,
    WB_LINK_FIELDS,
    WB_MARKETPLACE_TYPE,
    YANDEX_LINK_FIELDS,
    YANDEX_MARKETPLACE_TYPE,
)
from app.modules.catalog.forms import CategoryForm, MarketplaceForm, ProductForm
from app.modules.catalog.values import to_float
from app.modules.reports.constants import (
    COL_KB,
    COL_MARKETPLACE_ID,
    COL_NEW_PRICE,
    COL_PRODUCT_ID,
)
from app.modules.settings.constants import DEFAULT_CATEGORY_NAME
from app.modules.settings.services import get_default_category_name

from app.modules.catalog.models import (
    Category,
    Marketplace,
    Primitive,
    PrimitivePrice,
    PrimitiveStock,
    PriceType,
    Product,
    ProductImage,
    ProductMarketplace,
    Warehouse,
    product_primitives,
)

def _upload_dir() -> str:
    """Возвращает директорию загрузок товара (создаёт её при необходимости)."""
    from flask import current_app

    path = os.path.join(current_app.root_path, "static", "uploads", "products")
    os.makedirs(path, exist_ok=True)
    return path


def _save_product_images(product_id: int, files, existing_count: int = 0) -> None:
    """Сохраняет новые фото товара, не превышая лимит и сохраняя порядок."""
    for file in files:
        if existing_count >= MAX_PRODUCT_IMAGES:
            break
        if not file or not file.filename:
            continue
        ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
        if ext not in ALLOWED_IMAGE_EXTENSIONS:
            continue
        filename = f"{uuid.uuid4().hex}.{ext}"
        file.save(os.path.join(_upload_dir(), filename))
        db.session.add(ProductImage(
            product_id=product_id,
            filename=filename,
            is_main=(existing_count == 0),
            sort_order=existing_count,
        ))
        existing_count += 1


def _save_certificate(product: Product, certificate) -> None:
    """Сохраняет сертификат, если он был загружен."""
    if not certificate or not certificate.filename:
        return
    ext = certificate.filename.rsplit(".", 1)[-1].lower() if "." in certificate.filename else ""
    if ext not in ALLOWED_CERT_EXTENSIONS:
        return
    filename = f"{uuid.uuid4().hex}.{ext}"
    certificate.save(os.path.join(_upload_dir(), filename))
    product.certificate = filename


def _form_lines(form, field: str) -> list:
    """Возвращает строки FieldList формы (или пустой список)."""
    container = getattr(form, field, None)
    return container.data if container is not None else []


def _line_value(line, field: str):
    """Читает поле строки формы независимо от её типа."""
    return line.get(field) if isinstance(line, dict) else getattr(line, field, None)


def _optional_int(value) -> int | None:
    """Возвращает int или None; пустое/ошибка -> None."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None


def _apply_product_fields(product: Product, form: ProductForm, category: Category) -> None:
    """Переносит общие поля формы в товар."""
    barcode = form.barcode.data.strip() if form.barcode.data else ""
    product.name = form.name.data
    product.sku = form.sku.data.strip() if form.sku.data else None
    product.barcode = int(barcode) if barcode else None
    # Пустая цена → 0: колонки цен NOT NULL. Цены независимы, без автокопирования.
    product.price_ozon = form.price_ozon.data if form.price_ozon.data is not None else 0
    product.price_yandex = form.price_yandex.data if form.price_yandex.data is not None else 0
    product.price_wb = form.price_wb.data if form.price_wb.data is not None else 0
    product.yandex_category_id = form.yandex_category_id.data
    product.weight = form.weight.data
    product.length = form.length.data
    product.width = form.width.data
    product.height = form.height.data
    product.brand = form.brand.data.strip() if form.brand.data else None
    product.country = form.country.data.strip() if form.country.data else None
    product.warranty = form.warranty.data.strip() if form.warranty.data else None
    product.video_url = form.video_url.data.strip() if form.video_url.data else None
    product.description = form.description.data
    product.active = form.active.data
    product.category_id = category.id


def _sync_marketplace_links(product_id: int, lines: list) -> None:
    """Пересоздаёт связи товара, сохраняя данные импорта Ozon и Яндекс Маркета."""
    existing = {
        link.marketplace_id: {field: getattr(link, field) for field in IMPORT_LINK_FIELDS}
        for link in ProductMarketplace.query.filter_by(product_id=product_id).all()
    }
    ProductMarketplace.query.filter_by(product_id=product_id).delete(
        synchronize_session=False
    )
    product = db.session.get(Product, product_id)
    if product is not None:
        db.session.expire(product, ["marketplace_links"])

    for line in lines:
        mp_id = _line_value(line, "marketplace_id")
        if not mp_id:
            continue
        mp_id = int(mp_id)
        data = dict(existing.get(mp_id, {}))
        data["external_offer_id"] = (
            str(_line_value(line, "external_offer_id") or "").strip() or None
        )
        # WB per-link; не ставить wb_* для не-WB, при форме значения приходят только для WB-строк.
        data["wb_subject_id"] = _optional_int(_line_value(line, "wb_subject_id"))
        data["wb_parent_id"] = _optional_int(_line_value(line, "wb_parent_id"))
        data["wb_chrt_id"] = _optional_int(_line_value(line, "wb_chrt_id"))
        db.session.add(ProductMarketplace(
            product_id=product_id,
            marketplace_id=mp_id,
            status=_line_value(line, "status") or DEFAULT_PRODUCT_MARKETPLACE_STATUS,
            **data,
        ))


def _sync_composition(product_id: int, lines: list) -> None:
    """Полностью пересоздаёт состав товара."""
    if not lines:
        raise ValueError("Товар должен состоять хотя бы из одного примитива.")
    db.session.execute(
        product_primitives.delete().where(product_primitives.c.product_id == product_id)
    )
    for line in lines:
        primitive_id = _line_value(line, "primitive_id")
        if not primitive_id:
            continue
        primitive = db.session.get(Primitive, int(primitive_id))
        if primitive is None:
            raise ValueError("Указан несуществующий примитив.")
        qty = int(_line_value(line, "quantity") or 1)
        if qty < 1:
            raise ValueError("Количество примитива должно быть не меньше 1.")
        db.session.execute(
            product_primitives.insert().values(
                product_id=product_id, primitive_id=primitive.id, quantity=qty
            )
        )


def get_categories() -> list[Category]:
    """Возвращает список категорий в порядке создания."""
    if Category.query.count() == 0:
        db.session.add(Category(name=get_default_category_name()))
        db.session.commit()
    return Category.query.order_by(Category.sort_order, Category.id).all()


def create_category(form: CategoryForm) -> Category:
    """Создаёт категорию."""
    if Category.query.filter_by(name=form.name.data).first() is not None:
        raise ValueError("Категория с таким названием уже существует.")

    category = Category(
        name=form.name.data,
        active=form.active.data,
        sort_order=form.sort_order.data or 0,
        processing_cost=form.processing_cost.data or 0,
        coinvest_factor=form.coinvest_factor.data or 0.5,
    )

    db.session.add(category)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Категория с таким названием уже существует.")
    return category


def update_category(category_id: int, form: CategoryForm) -> Category:
    """Переименовывает категорию."""
    category: Category | None = db.session.get(Category, category_id)
    if category is None:
        raise LookupError("Категория не найдена.")
    if category.name == get_default_category_name():
        raise ValueError(f"Нельзя переименовать категорию «{get_default_category_name()}».")
    if (
        Category.query.filter(Category.name == form.name.data, Category.id != category_id)
        .first()
        is not None
    ):
        raise ValueError("Категория с таким названием уже существует.")

    category.name = form.name.data
    category.active = form.active.data
    category.sort_order = form.sort_order.data or 0
    category.processing_cost = form.processing_cost.data or 0
    category.coinvest_factor = form.coinvest_factor.data or 0.5
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Категория с таким названием уже существует.")
    return category


def delete_category(category_id: int) -> None:
    """Удаляет категорию, перенося её товары в категорию по умолчанию."""
    category: Category | None = db.session.get(Category, category_id)
    if category is None:
        raise LookupError("Категория не найдена.")
    if category.name == get_default_category_name():
        raise ValueError(f"Нельзя удалить категорию «{get_default_category_name()}».")

    default_category: Category | None = Category.query.filter_by(
        name=get_default_category_name()
    ).first()
    if default_category is None:
        default_category = Category(name=get_default_category_name())
        db.session.add(default_category)
        db.session.flush()

    Product.query.filter_by(category_id=category_id).update(
        {"category_id": default_category.id}
    )
    db.session.delete(category)
    db.session.commit()


def create_product(form: ProductForm) -> Product:
    """Создаёт товар."""
    from flask import request

    category: Category | None = db.session.get(Category, form.category_id.data)
    if category is None:
        raise ValueError("Указанная категория не существует.")

    lines = _form_lines(form, "composition")
    if not lines:
        raise ValueError("Товар должен состоять хотя бы из одного примитива.")

    product = Product()
    _apply_product_fields(product, form, category)
    db.session.add(product)
    db.session.flush()

    files = request.files.getlist("images") if request.files else []
    _save_product_images(product.id, files)
    _save_certificate(product, request.files.get("certificate") if request.files else None)

    _sync_marketplace_links(product.id, _form_lines(form, "marketplace_statuses"))
    _sync_composition(product.id, lines)

    db.session.commit()
    return product


def update_product(product_id: int, form: ProductForm) -> Product:
    """Обновляет товар."""
    from flask import request

    product: Product | None = db.session.get(Product, product_id)
    if product is None:
        raise LookupError("Товар не найден.")
    category: Category | None = db.session.get(Category, form.category_id.data)
    if category is None:
        raise ValueError("Указанная категория не существует.")

    lines = _form_lines(form, "composition")
    if not lines:
        raise ValueError("Товар должен состоять хотя бы из одного примитива.")

    _apply_product_fields(product, form, category)

    files = request.files.getlist("images") if request.files else []
    existing_count = ProductImage.query.filter_by(product_id=product.id).count()
    _save_product_images(product.id, files, existing_count=existing_count)
    _save_certificate(product, request.files.get("certificate") if request.files else None)

    _sync_marketplace_links(product.id, _form_lines(form, "marketplace_statuses"))
    _sync_composition(product.id, lines)

    db.session.commit()
    return product


def delete_product(product_id: int) -> None:
    """Удаляет товар."""
    product: Product | None = db.session.get(Product, product_id)
    if product is None:
        raise LookupError("Товар не найден.")
    db.session.delete(product)
    db.session.commit()


def create_marketplace(form: MarketplaceForm) -> Marketplace:
    """Создаёт маркетплейс."""
    if form.marketplace_type.data not in ALLOWED_MARKETPLACE_TYPES:
        raise ValueError("Недопустимый тип маркетплейса.")
    marketplace = Marketplace(
        name=form.name.data,
        marketplace_type=form.marketplace_type.data,
        api_key=(form.api_key.data or "").strip() or None,
        client_id=(form.client_id.data or "").strip() or None,
        description=form.description.data,
        yandex_campaign_id=form.yandex_campaign_id.data,
        yandex_business_id=form.yandex_business_id.data,
        yandex_selling_program=form.yandex_selling_program.data or "FBS",
        yandex_frequency=form.yandex_frequency.data or "DAILY",
        yandex_payment_delay_weeks=form.yandex_payment_delay_weeks.data if form.yandex_payment_delay_weeks.data is not None else 0,
        yandex_currency=form.yandex_currency.data or "RUR",
        wb_warehouse_id=form.wb_warehouse_id.data,
        wb_selling_program=form.wb_selling_program.data or "FBS",
        wb_currency=form.wb_currency.data or "RUR",
        wb_locale=form.wb_locale.data or "ru",
    )
    db.session.add(marketplace)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Маркетплейс с таким названием уже существует.")
    return marketplace


def update_marketplace(marketplace_id: int, form: MarketplaceForm) -> Marketplace:
    """Обновляет маркетплейс."""
    marketplace: Marketplace | None = db.session.get(Marketplace, marketplace_id)
    if marketplace is None:
        raise LookupError("Маркетплейс не найден.")

    if form.marketplace_type.data not in ALLOWED_MARKETPLACE_TYPES:
        raise ValueError("Недопустимый тип маркетплейса.")
    marketplace.name = form.name.data
    marketplace.marketplace_type = form.marketplace_type.data
    marketplace.description = form.description.data

    # Conditional rendering не очищает скрытые/неотображаемые поля при POST.
    if form.clear_api_key.data:
        marketplace.api_key = None
    elif (form.api_key.data or "").strip():
        marketplace.api_key = (form.api_key.data or "").strip()
    # Пустое api_key + clear_api_key=false не меняет сохранённый ключ.
    if "client_id" in request.form:
        marketplace.client_id = (form.client_id.data or "").strip() or None
    if "yandex_campaign_id" in request.form:
        marketplace.yandex_campaign_id = form.yandex_campaign_id.data
    if "yandex_business_id" in request.form:
        marketplace.yandex_business_id = form.yandex_business_id.data
    if "yandex_selling_program" in request.form:
        marketplace.yandex_selling_program = form.yandex_selling_program.data or "FBS"
    if "yandex_frequency" in request.form:
        marketplace.yandex_frequency = form.yandex_frequency.data or "DAILY"
    if "yandex_payment_delay_weeks" in request.form:
        marketplace.yandex_payment_delay_weeks = form.yandex_payment_delay_weeks.data if form.yandex_payment_delay_weeks.data is not None else 0
    if "yandex_currency" in request.form:
        marketplace.yandex_currency = form.yandex_currency.data or "RUR"
    if "wb_warehouse_id" in request.form:
        marketplace.wb_warehouse_id = form.wb_warehouse_id.data
    if "wb_selling_program" in request.form:
        marketplace.wb_selling_program = form.wb_selling_program.data or "FBS"
    if "wb_currency" in request.form:
        marketplace.wb_currency = form.wb_currency.data or "RUR"
    if "wb_locale" in request.form:
        marketplace.wb_locale = form.wb_locale.data or "ru"
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Маркетплейс с таким названием уже существует.")
    return marketplace


def delete_marketplace(marketplace_id: int) -> None:
    """Удаляет маркетплейс."""
    marketplace: Marketplace | None = db.session.get(Marketplace, marketplace_id)
    if marketplace is None:
        raise LookupError("Маркетплейс не найден.")

    db.session.delete(marketplace)
    db.session.commit()


def get_primitives() -> list[Primitive]:
    """Возвращает список примитивов."""
    return Primitive.query.order_by(Primitive.id).all()


def create_primitive(form) -> Primitive:
    """Создаёт примитив."""
    if Primitive.query.filter_by(sku=form.sku.data).first() is not None:
        raise ValueError("Примитив с таким артикулом уже существует.")

    primitive = Primitive(
        sku=form.sku.data,
        name=form.name.data,
        price=form.price.data,
    )
    db.session.add(primitive)
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Примитив с таким артикулом уже существует.")
    return primitive


def update_primitive(primitive_id: int, form) -> Primitive:
    """Обновляет примитив."""
    primitive: Primitive | None = db.session.get(Primitive, primitive_id)
    if primitive is None:
        raise LookupError("Примитив не найден.")

    if Primitive.query.filter(Primitive.sku == form.sku.data, Primitive.id != primitive_id).first() is not None:
        raise ValueError("Примитив с таким артикулом уже существует.")

    primitive.sku = form.sku.data
    primitive.name = form.name.data
    primitive.price = form.price.data
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        raise ValueError("Примитив с таким артикулом уже существует.")
    return primitive


def delete_primitive(primitive_id: int) -> None:
    """Удаляет примитив, если он не используется в товарах."""
    primitive: Primitive | None = db.session.get(Primitive, primitive_id)
    if primitive is None:
        raise LookupError("Примитив не найден.")

    used_in = Product.query.filter(Product.primitives.any(id=primitive_id)).first()
    if used_in is not None:
        raise ValueError("Нельзя удалить примитив, используемый в товарах.")

    db.session.delete(primitive)
    db.session.commit()


def _to_int(value) -> int:
    """Преобразует значение в `int`; `value`; возвращает `int`; ошибка -> 0."""
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def _ensure_warehouse(code: str) -> Warehouse:
    """Гарантирует склад по `code`; возвращает `Warehouse`."""
    warehouse = Warehouse.query.filter_by(code=code).first()
    if warehouse is not None:
        return warehouse
    warehouse = Warehouse(code=code, name=code, active=True)
    db.session.add(warehouse)
    db.session.flush()
    return warehouse


def _ensure_primitive_stock(primitive: Primitive, warehouse: Warehouse) -> PrimitiveStock:
    """Гарантирует строку `primitive_stock`; `primitive`, `warehouse`; возвращает `PrimitiveStock`."""
    stock = PrimitiveStock.query.filter_by(
        primitive_id=primitive.id,
        warehouse_id=warehouse.id,
    ).first()
    if stock is not None:
        return stock
    stock = PrimitiveStock(
        primitive=primitive,
        warehouse=warehouse,
        remainder=0,
        reserve=0,
    )
    db.session.add(stock)
    return stock


def _ensure_primitive_price(
    primitive: Primitive,
    price_type: PriceType,
    currency: str,
) -> PrimitivePrice:
    """Гарантирует `primitive_prices`; `primitive`, `price_type`, `currency`; возвращает `PrimitivePrice`."""
    price = PrimitivePrice.query.filter_by(
        primitive_id=primitive.id,
        price_type_id=price_type.id,
        currency=currency,
    ).first()
    if price is not None:
        return price
    price = PrimitivePrice(
        primitive=primitive,
        price_type=price_type,
        currency=currency,
        price=0,
    )
    db.session.add(price)
    primitive.prices.append(price)
    return price


def _ensure_price_type(code: str) -> PriceType:
    """Гарантирует `price_types`; `code`; возвращает `PriceType`."""
    price_type = PriceType.query.filter_by(code=code).first()
    if price_type is not None:
        return price_type
    price_type = PriceType(code=code, name=code, active=True)
    db.session.add(price_type)
    db.session.flush()
    return price_type





# Совместимость: `_to_float` сохранён, реализация в `app.modules.catalog.values.to_float`.
def _to_float(value) -> float:
    """Преобразует значение в `float`; `value`; возвращает `float`; ошибка -> 0.0."""
    return to_float(value)


def _download_feed(feed_url: str, file_path: str) -> None:
    """Скачивает фид с ограничением размера и таймаутом."""
    parsed = urllib.parse.urlparse(feed_url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("Недопустимый URL фида: разрешены только http и https.")

    with urllib.request.urlopen(feed_url, timeout=30) as response:
        data = response.read(MAX_FEED_SIZE + 1)
    if len(data) > MAX_FEED_SIZE:
        raise ValueError("Фид слишком большой (более 50 МБ).")

    with open(file_path, "wb") as feed_file:
        feed_file.write(data)


def import_primitives_from_feed(feed_url: str) -> tuple[int, int, str]:
    """Скачивает фид, парсит и upsert-ит примитивы.
    Возвращает (created, updated, file_path).
    """
    if not feed_url:
        raise ValueError("URL фида не задан в настройках.")

    logs_dir = os.path.join(
        os.path.dirname(os.path.dirname(os.path.dirname(os.path.dirname(__file__)))),
        "logs",
    )
    os.makedirs(logs_dir, exist_ok=True)

    timestamp = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
    file_path = os.path.join(logs_dir, f"{timestamp}_primitives.xml")

    _download_feed(feed_url, file_path)

    tree = ET.parse(file_path)
    root = tree.getroot()

    created = 0
    updated = 0

    for offer in root.iter("offer"):
        def get(tag):
            """Читает текст тега фида; `tag`; возвращает `str | None`."""
            el = offer.find(tag)
            return el.text.strip() if el is not None and el.text else None

        offer_id = _to_int(get("offer_id")) # id карточкм
        product_id = _to_int(get("product_id")) # sku карточки
        if not offer_id and not product_id:
            continue
        sku = str(offer_id) if offer_id else str(product_id)

        price_only = get("update_price_only") == "true"
        stock_only = get("update_stock_only") == "true"

        primitive = Primitive.query.filter_by(sku=sku).first()
        is_new = primitive is None
        if is_new:
            name = get("name") or "sku"
            primitive = Primitive(sku=sku, name=name or sku)
            db.session.add(primitive)
            db.session.flush()

        # Оба флага вместе или оба отсутствуют означают полное обновление.
        full_update = is_new or price_only == stock_only

        primitive.site_id = product_id
        primitive.product_id = product_id
        if full_update:
            primitive.name = get("name") or "sku"
            primitive.url = get("url")
            primitive.update_price_only = price_only
            primitive.update_stock_only = stock_only
        if full_update or price_only:
            for feed_tag, converter, price_type_code, currency in PRICE_FEED_MAPPING:
                price_type = _ensure_price_type(price_type_code)
                price = _ensure_primitive_price(primitive, price_type, currency)
                price.price = converter(get(feed_tag))
            primitive.price = primitive.price_004_usd or 0
        if full_update or stock_only:
            for warehouse_code, remainder_tag, reserve_tag in STOCK_FEED_MAPPING:
                warehouse = _ensure_warehouse(warehouse_code)
                stock = _ensure_primitive_stock(primitive, warehouse)
                stock.remainder = _to_int(get(remainder_tag))
                stock.reserve = _to_int(get(reserve_tag))
        primitive.updated_at = datetime.now(timezone.utc)
        if is_new:
            primitive.created_at = datetime.now(timezone.utc)
            created += 1
        else:
            updated += 1

    db.session.commit()
    return created, updated, file_path


@dataclass
class PriceUpdateResult:
    """Результат обновления цен из отчёта."""

    updated: int = 0
    skipped: int = 0
    errors: list[str] = field(default_factory=list)


# Поле цены на Product по типу магазина (как price_for_marketplace).
def _price_field(marketplace_type: str) -> str | None:
    """Поле цены Product по типу магазина; `marketplace_type: str`; возвращает `str | None`."""
    if marketplace_type == OZON_MARKETPLACE_TYPE:
        return PRICE_FIELD_OZON
    if marketplace_type == YANDEX_MARKETPLACE_TYPE:
        return PRICE_FIELD_YANDEX
    if marketplace_type == WB_MARKETPLACE_TYPE:
        return PRICE_FIELD_WB
    return None


def _cell_str(value) -> str:
    """Нормализует значение ячейки в строку; `value`; возвращает `str`."""
    if value is None:
        return ""
    return str(value).strip()


def _cell_int(value) -> int | None:
    """Парсит int из ячейки; `value`; возвращает `int | None`."""
    text = _cell_str(value)
    if not text:
        return None
    try:
        return int(Decimal(text.replace(",", ".")))
    except (InvalidOperation, ValueError):
        return None


def _parse_new_price(value) -> Decimal | None:
    """Парсит «новая цена»; `value`; возвращает `Decimal | None`; невалидное -> `ValueError`."""
    text = _cell_str(value)
    if not text:
        return None
    # Суммы из Excel не должны содержать текст вроде «Ошибка 0».
    normalized = text.replace("\u00a0", "").replace(" ", "").replace(",", ".")
    try:
        price = Decimal(normalized)
    except InvalidOperation as error:
        raise ValueError(f"не число: {text!r}") from error
    if not price.is_finite():
        raise ValueError(f"не конечное число: {text!r}")
    if price < 0:
        raise ValueError(f"отрицательная цена: {text!r}")
    return price.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _find_product(product_id: int | None, kb: str) -> Product | None:
    """Находит товар по id, иначе по kb=SKU; `product_id`, `kb`; возвращает `Product | None`."""
    if product_id is not None:
        product = db.session.get(Product, product_id)
        if product is not None:
            return product
    if kb:
        return Product.query.filter(Product.sku == kb).first()
    return None


def update_prices_from_report(stream, filename: str = "") -> PriceUpdateResult:
    """Обновляет цены товаров из отчёта xlsx; `stream`, `filename`; `PriceUpdateResult`; `ValueError`"""
    from io import BytesIO

    from openpyxl import load_workbook

    result = PriceUpdateResult()

    if filename and not filename.lower().endswith(".xlsx"):
        raise ValueError("Поддерживается только файл .xlsx.")

    data = stream.read()
    workbook = load_workbook(BytesIO(data), data_only=True, read_only=True)

    proposals: dict[tuple[int, str], tuple[Decimal, str, str, int]] = {}
    conflicts: set[tuple[int, str]] = set()

    for ws in workbook.worksheets:
        rows = ws.iter_rows(values_only=True)
        try:
            header = next(rows)
        except StopIteration:
            continue
        header = [_cell_str(cell) for cell in header]
        # «новая цена» hardcode col15 (index14); пропускаем листы без нужной структуры.
        if len(header) < COL_NEW_PRICE:
            continue
        # дубли товара — брать нижний (последний). Собираем последние по товару.
        sheet_last: dict[tuple[int, str], tuple[Decimal, str, int]] = {}
        for row_idx, row in enumerate(rows, start=2):
            if row is None:
                continue
            def cell(col_1based: int):
                """Достаёт ячейку по 1-based индексу; `col_1based`; возвращает значение или `None`."""
                idx = col_1based - 1
                return row[idx] if idx < len(row) else None

            new_price_raw = cell(COL_NEW_PRICE)
            if not _cell_str(new_price_raw):
                result.skipped += 1
                continue

            try:
                new_price = _parse_new_price(new_price_raw)
            except ValueError as error:
                result.errors.append(f"лист «{ws.title}», строка {row_idx}: {error}")
                continue
            if new_price is None:
                result.skipped += 1
                continue

            marketplace_id = _cell_int(cell(COL_MARKETPLACE_ID))
            marketplace = db.session.get(Marketplace, marketplace_id) if marketplace_id is not None else None
            if marketplace is None:
                result.errors.append(f"лист «{ws.title}», строка {row_idx}: магазин id={marketplace_id!r} не найден")
                continue
            price_field = _price_field(marketplace.marketplace_type)
            if price_field is None:
                result.errors.append(f"лист «{ws.title}», строка {row_idx}: тип магазина «{marketplace.marketplace_type}» не поддерживается")
                continue

            product_id = _cell_int(cell(COL_PRODUCT_ID))
            kb = _cell_str(cell(COL_KB))
            product = _find_product(product_id, kb)
            if product is None:
                result.errors.append(f"лист «{ws.title}», строка {row_idx}: товар id={product_id!r}/kb={kb!r} не найден")
                continue

            # последний (нижний) дубль на листе побеждает
            sheet_key = (product.id, price_field)
            sheet_last[sheet_key] = (new_price, marketplace.name, row_idx)

        # собрать предложения листа в общие proposals с детекцией конфликтов
        for (product_id, price_field), (new_price, mp_name, row_idx) in sheet_last.items():
            key = (product_id, price_field)
            if key in proposals and proposals[key][0] != new_price:
                conflicts.add(key)
            proposals[key] = (new_price, mp_name, ws.title, row_idx)

    workbook.close()

    # конфликтующие ключи не применяем
    for key in sorted(conflicts):
        product_id, price_field = key
        result.errors.append(
            f"конфликт: товар id={product_id}, поле {price_field} — разные значения на разных листах, не применено"
        )

    # частично применить все валидные + неконфликтные
    applied_any = False
    for key in sorted(proposals):
        if key in conflicts:
            continue
        product_id, price_field = key
        product = db.session.get(Product, product_id)
        if product is None:
            continue
        setattr(product, price_field, proposals[key][0])
        applied_any = True
        result.updated += 1

    if applied_any:
        db.session.commit()
    return result
