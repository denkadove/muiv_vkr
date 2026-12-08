"""Модели каталога: категории, товары, маркетплейсы, примитивы."""

from datetime import datetime, timezone
from decimal import Decimal, ROUND_HALF_UP

from app.modules.catalog.constants import (
    CURRENCY_RUB,
    CURRENCY_USD,
    DEFAULT_PRODUCT_MARKETPLACE_STATUS,
    MARKETPLACE_TYPE_CHECK,
    OZON_MARKETPLACE_TYPE,
    PRICE_TYPE_004,
    PRICE_TYPE_208,
    PRICE_TYPE_213,
    PRICE_TYPES,
    WAREHOUSE_MSK,
    WAREHOUSE_SPB_BSHO,
    WAREHOUSE_SPB_OSH,
    WAREHOUSE_SPB_SVH,
    WAREHOUSE_SPB_TP,
    WAREHOUSES,
    WB_MARKETPLACE_TYPE,
    YANDEX_MARKETPLACE_TYPE,
)
from app.crypto import EncryptedText
from app.extensions import db
from app.modules.catalog.commission import calculate_fbs_commissions
from app.modules.catalog.pricing import get_exchange_rate, rub_to_usd, usd_to_rub
from app.modules.catalog.values import as_decimal


class Category(db.Model):
    """Категория товара."""

    __tablename__ = "categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), unique=True, nullable=False)
    active = db.Column(db.Boolean, default=True)
    sort_order = db.Column(db.Integer, default=0)
    processing_cost = db.Column(db.Numeric(10, 2), default=0)
    coinvest_factor = db.Column(db.Numeric(5, 2), default=0.5)
    products = db.relationship("Product", backref="category")


class ProductMarketplace(db.Model):
    """Связь товара и маркетплейса: статус, артикул и данные из API Ozon."""

    __tablename__ = "product_marketplaces"
    __table_args__ = (
        db.Index(
            "ix_product_marketplaces_marketplace_id_status",
            "marketplace_id",
            "status",
        ),
    )

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), primary_key=True)
    marketplace_id = db.Column(db.Integer, db.ForeignKey("marketplaces.id"), primary_key=True)
    status = db.Column(db.String(10), nullable=False, default=DEFAULT_PRODUCT_MARKETPLACE_STATUS)

    # Идентификатор товара в маркетплейсе (offer_id для Ozon)
    external_offer_id = db.Column(db.String(255), nullable=True, index=True)

    # Данные /v5/product/info/prices. ozon_data — полный ответ по товару,
    # остальные поля — проекция для фильтрации, сортировки и таблицы.
    ozon_product_id = db.Column(db.BigInteger, nullable=True)
    ozon_data = db.Column(db.JSON, nullable=True)
    commission_fbo = db.Column(db.Numeric(5, 2), nullable=True)
    commission_fbs = db.Column(db.Numeric(5, 2), nullable=True)
    commission_fbp = db.Column(db.Numeric(5, 2), nullable=True)
    commission_rfbs = db.Column(db.Numeric(5, 2), nullable=True)
    ozon_price = db.Column(db.Numeric(10, 2), nullable=True)
    ozon_updated_at = db.Column(db.DateTime, nullable=True)
    ozon_error = db.Column(db.String(255), nullable=True)
    ozon_fbs_stock = db.Column(db.Integer, nullable=True)

    # Данные интеграции с Яндекс.Маркетом для связи товара и магазина.
    yandex_stock = db.Column(db.Integer, nullable=True)
    yandex_data = db.Column(db.JSON, nullable=True)
    yandex_agency_commission = db.Column(db.Numeric(10, 2), nullable=True)
    yandex_total_tariffs = db.Column(db.Numeric(10, 2), nullable=True)
    yandex_updated_at = db.Column(db.DateTime, nullable=True)
    yandex_error = db.Column(db.String(255), nullable=True)

    # Данные интеграции с Wildberries для связи товара и магазина.
    wb_stock = db.Column(db.Integer, nullable=True)
    wb_data = db.Column(db.JSON, nullable=True)
    wb_commission_percent = db.Column(db.Numeric(10, 4), nullable=True)
    wb_updated_at = db.Column(db.DateTime, nullable=True)
    wb_error = db.Column(db.String(255), nullable=True)

    # WB per-link: свои для каждого маркетплейса/магазина; заполняются только для WB.
    wb_subject_id = db.Column(db.Integer, nullable=True)  # subjectID WB, для комиссии
    wb_parent_id = db.Column(db.Integer, nullable=True)  # parentID WB
    wb_chrt_id = db.Column(db.BigInteger, nullable=True)  # chrtId WB для этой связи

    product = db.relationship("Product", back_populates="marketplace_links")
    marketplace = db.relationship("Marketplace", back_populates="product_links")

    def price_for_marketplace(self) -> Decimal | None:
        """Возвращает цену продажи в USD; аргументы нет; возвращает `Decimal | None`."""
        if self.product is None or self.marketplace is None:
            return None
        marketplace_type = self.marketplace.marketplace_type
        if marketplace_type == OZON_MARKETPLACE_TYPE:
            return as_decimal(self.product.price_ozon)
        if marketplace_type == YANDEX_MARKETPLACE_TYPE:
            return as_decimal(self.product.price_yandex)
        if marketplace_type == WB_MARKETPLACE_TYPE:
            return as_decimal(self.product.price_wb)
        return None

    def _fbs_commission(self, index: int) -> Decimal | None:
        """Считает комиссию FBS, ₽; `index: int` 0/1; возвращает `Decimal | None`."""
        if self.marketplace is None:
            return None

        marketplace_type = self.marketplace.marketplace_type
        if marketplace_type == YANDEX_MARKETPLACE_TYPE:
            total = as_decimal(self.yandex_total_tariffs)
            if total is None:
                return None
            if index in (0, 1):
                return total
            return None

        if marketplace_type == WB_MARKETPLACE_TYPE:
            percent = as_decimal(self.wb_commission_percent)
            price = self.price_for_marketplace()
            rate = get_exchange_rate()
            subject_id = self.wb_subject_id
            if subject_id is None or subject_id < 1:
                return None
            rub_price = usd_to_rub(price, rate)
            if (
                percent is None
                or rub_price is None
                or not percent.is_finite()
                or not rub_price.is_finite()
                or percent < 0
            ):
                return None
            commission = (rub_price * percent / Decimal("100")).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
            if index in (0, 1):
                return commission
            return None

        if marketplace_type != OZON_MARKETPLACE_TYPE:
            # TODO: расчёт комиссии по магазину
            return None

        rate = get_exchange_rate()
        price = self.price_for_marketplace()
        rub_price = usd_to_rub(price, rate)
        return calculate_fbs_commissions(
            self.ozon_data, rub_price, self.commission_fbs
        )[index]

    @property
    def fbs_commission_min(self) -> Decimal | None:
        """Минимальная комиссия FBS, ₽; аргументы нет; возвращает `Decimal | None`."""
        return self._fbs_commission(0)

    @property
    def fbs_commission_max(self) -> Decimal | None:
        """Максимальная комиссия FBS, ₽; аргументы нет; возвращает `Decimal | None`."""
        return self._fbs_commission(1)

    @property
    def markup_min_usd(self) -> Decimal | None:
        """Минимальная наценка в USD; аргументы нет; возвращает `Decimal | None`."""
        rate = get_exchange_rate()
        selling = self.price_for_marketplace()
        cost = as_decimal(self.product.cost_price) if self.product else None
        commission_max = rub_to_usd(self.fbs_commission_max, rate)
        if selling is None or cost is None or commission_max is None:
            return None
        return (selling - cost - commission_max).quantize(Decimal("0.01"))

    @property
    def markup_max_usd(self) -> Decimal | None:
        """Максимальная наценка в USD; аргументы нет; возвращает `Decimal | None`."""
        rate = get_exchange_rate()
        selling = self.price_for_marketplace()
        cost = as_decimal(self.product.cost_price) if self.product else None
        commission_min = rub_to_usd(self.fbs_commission_min, rate)
        if selling is None or cost is None or commission_min is None:
            return None
        return (selling - cost - commission_min).quantize(Decimal("0.01"))

    @property
    def markup_min_percent(self) -> Decimal | None:
        """Минимальная наценка в % от цены входа; аргументы нет; возвращает `Decimal | None`."""
        cost = as_decimal(self.product.cost_price) if self.product else None
        value = self.markup_min_usd
        if cost is None or cost == 0 or value is None:
            return None
        return (value / cost * 100).quantize(Decimal("0.01"))

    @property
    def markup_max_percent(self) -> Decimal | None:
        """Максимальная наценка в % от цены входа; аргументы нет; возвращает `Decimal | None`."""
        cost = as_decimal(self.product.cost_price) if self.product else None
        value = self.markup_max_usd
        if cost is None or cost == 0 or value is None:
            return None
        return (value / cost * 100).quantize(Decimal("0.01"))


product_primitives = db.Table(
    "product_primitives",
    db.Column("product_id", db.Integer, db.ForeignKey("products.id"), primary_key=True),
    db.Column("primitive_id", db.Integer, db.ForeignKey("primitives.id"), primary_key=True),
    db.Column("quantity", db.Integer, nullable=False, default=1),
    db.Index("ix_product_primitives_primitive_id_product_id", "primitive_id", "product_id"),
)


class Product(db.Model):
    """Товар, состоящий из примитивов."""

    __tablename__ = "products"

    id = db.Column(db.Integer, primary_key=True)
    sku = db.Column(db.String(255), unique=True, nullable=True)
    name = db.Column(db.String(255), nullable=False)
    barcode = db.Column(db.BigInteger, nullable=True)
    # Цены продажи в USD по маркетплейсам; 0 по умолчанию, значение обязательно.
    price_ozon = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0")
    price_yandex = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0")
    price_wb = db.Column(db.Numeric(10, 2), nullable=False, default=Decimal("0"), server_default="0")
    # Категория товара в Яндекс.Маркете.
    yandex_category_id = db.Column(db.Integer, nullable=True)
    # Совместимый alias на price_ozon для нетронутого отчёта, /products, формы и сидинга.
    selling_price = db.synonym("price_ozon")
    weight = db.Column(db.Float, nullable=True)
    length = db.Column(db.Float, nullable=True)
    width = db.Column(db.Float, nullable=True)
    height = db.Column(db.Float, nullable=True)
    brand = db.Column(db.String(255), nullable=True)
    country = db.Column(db.String(255), nullable=True)
    warranty = db.Column(db.String(255), nullable=True)
    certificate = db.Column(db.String(255), nullable=True)
    video_url = db.Column(db.String(500), nullable=True)
    description = db.Column(db.Text)
    active = db.Column(db.Boolean, default=True)
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False, index=True)
    marketplace_links = db.relationship("ProductMarketplace", back_populates="product", cascade="all, delete-orphan")
    primitives = db.relationship(
        "Primitive",
        secondary=product_primitives,
        backref="products",
    )
    # UTC
    created = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))

    @property
    def cost_price(self):
        """Цена входа: сумма цен примитивов с учётом количества; аргументы нет; возвращает `float`."""
        total = 0
        for primitive in self.primitives:
            # quantity хранится в association, но relationship не даёт прямой доступ;
            # используем запрос к таблице
            assoc = db.session.execute(
                product_primitives.select().where(
                    product_primitives.c.product_id == self.id,
                    product_primitives.c.primitive_id == primitive.id,
                )
            ).first()
            qty = assoc.quantity if assoc else 1
            total += float(primitive.price) * qty
        return round(total, 2)

    def _warehouse_stock(self, attr: str) -> int:
        """Остаток склада по лимитирующему примитиву; `attr: str`; возвращает `int`."""
        if not self.primitives:
            return 0
        values = []
        for primitive in self.primitives:
            assoc = db.session.execute(
                product_primitives.select().where(
                    product_primitives.c.product_id == self.id,
                    product_primitives.c.primitive_id == primitive.id,
                )
            ).first()
            qty = assoc.quantity if assoc else 1
            prim_stock = getattr(primitive, attr, 0)
            values.append(prim_stock // qty if qty else 0)
        return min(values) if values else 0

    @property
    def stock_spb_tp(self):
        """Остаток на складе SPB TP; аргументы нет; возвращает `int`."""
        return self._warehouse_stock("stock_spb_tp")

    @property
    def stock_msk(self):
        """Остаток на складе МСК; аргументы нет; возвращает `int`."""
        return self._warehouse_stock("stock_msk")

    @property
    def stock_spb_osh(self):
        """Остаток на складе SPB OSH; аргументы нет; возвращает `int`."""
        return self._warehouse_stock("stock_spb_osh")

    @property
    def stock_spb_svh(self):
        """Остаток на складе SPB SVH; аргументы нет; возвращает `int`."""
        return self._warehouse_stock("stock_spb_svh")

    @property
    def stock_spb_bsho(self):
        """Остаток на складе SPB BSHO; аргументы нет; возвращает `int`."""
        return self._warehouse_stock("stock_spb_bsho")

    @property
    def marketplaces(self):
        """Связанные маркетплейсы; аргументы нет; возвращает `list[Marketplace]`."""
        return [link.marketplace for link in self.marketplace_links]

    def marketplace_status(self, marketplace_id):
        """Статус связи; `marketplace_id: int`; возвращает `str | None`."""
        for link in self.marketplace_links:
            if link.marketplace_id == marketplace_id:
                return link.status
        return None

    @property
    def marketplace_status_map(self):
        """Карта статусов по маркетплейсам; аргументы нет; возвращает `dict`."""
        result = {}
        for link in self.marketplace_links:
            if link.marketplace:
                result[link.marketplace.short_name or link.marketplace.name] = link.status
        return result


class ProductImage(db.Model):
    """Фото товара."""

    __tablename__ = "product_images"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False, index=True)
    filename = db.Column(db.String(255), nullable=False)
    is_main = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)

    product = db.relationship("Product", backref="images")


class Marketplace(db.Model):
    """Маркетплейсы."""

    __tablename__ = "marketplaces"
    __table_args__ = (
        db.CheckConstraint(
            MARKETPLACE_TYPE_CHECK,
            name="ck_marketplaces_marketplace_type",
        ),
    )
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    short_name = db.Column(db.String(50), nullable=True)
    marketplace_type = db.Column(db.String(50), nullable=False, default="Яндекс")
    description = db.Column(db.Text)
    # API-ключ зашифрован в БД; перед запросом к API он восстанавливается в памяти.
    api_key = db.Column(EncryptedText, nullable=True, unique=True)
    # Ozon требует два заголовка: Client-Id и Api-Key
    client_id = db.Column(db.String(255), nullable=True)
    acquiring_percent = db.Column(db.Numeric(5, 4), nullable=True)
    # Параметры подключения и тарифов Яндекс.Маркета.
    yandex_campaign_id = db.Column(db.Integer, nullable=True)
    yandex_business_id = db.Column(db.Integer, nullable=True)
    yandex_selling_program = db.Column(db.String(20), nullable=False, default="FBS", server_default="FBS")
    yandex_frequency = db.Column(db.String(20), nullable=False, default="DAILY", server_default="DAILY")
    yandex_payment_delay_weeks = db.Column(db.Integer, nullable=False, default=0, server_default="0")
    yandex_currency = db.Column(db.String(3), nullable=False, default="RUR", server_default="RUR")
    # Параметры подключения Wildberries; API-ключ хранится в общем api_key.
    wb_warehouse_id = db.Column(db.Integer, nullable=True)
    wb_selling_program = db.Column(db.String(20), nullable=False, default="FBS", server_default="FBS")
    wb_currency = db.Column(db.String(3), nullable=False, default="RUR", server_default="RUR")
    wb_locale = db.Column(db.String(5), nullable=False, default="ru", server_default="ru")
    product_links = db.relationship("ProductMarketplace", back_populates="marketplace", cascade="all, delete-orphan")


class Primitive(db.Model):
    """Примитив — составная часть товара (может импортироваться из фида)."""

    __tablename__ = "primitives"

    id = db.Column(db.Integer, primary_key=True)
    # sku = offer_id из фида, уникальный в нашей системе
    sku = db.Column(db.String(255), unique=True, nullable=False)
    # product_id из фида (site_id), не уникальный
    site_id = db.Column(db.Integer, nullable=True)
    name = db.Column(db.String(255), nullable=False)
    # Основное поле (вычисляется из фида)
    price = db.Column(db.Numeric(10, 2), nullable=False, default=0)
    # Поля из фида
    product_id = db.Column(db.Integer, nullable=True)
    url = db.Column(db.String(500), nullable=True)
    update_price_only = db.Column(db.Boolean, default=False)
    update_stock_only = db.Column(db.Boolean, default=False)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    stocks = db.relationship(
        "PrimitiveStock",
        back_populates="primitive",
        cascade="all, delete-orphan",
    )

    prices = db.relationship(
        "PrimitivePrice",
        back_populates="primitive",
        cascade="all, delete-orphan",
    )

    warehouse_prices = db.synonym("prices")

    def _price_value(self, price_type_code: str, currency: str):
        """Цена `price` по типу цены/валюте; `price_type_code`, `currency`; `None`, если нет строки."""
        for price in self.prices:
            if (
                price.price_type is not None
                and price.price_type.code == price_type_code
                and price.currency == currency
            ):
                return price.price
        return None

    @property
    def price_208_rub(self):
        return self._price_value(PRICE_TYPE_208, CURRENCY_RUB)

    @property
    def price_208_usd(self):
        return self._price_value(PRICE_TYPE_208, CURRENCY_USD)

    @property
    def price_213_rub(self):
        return self._price_value(PRICE_TYPE_213, CURRENCY_RUB)

    @property
    def price_213_usd(self):
        return self._price_value(PRICE_TYPE_213, CURRENCY_USD)

    @property
    def price_004_rub(self):
        return self._price_value(PRICE_TYPE_004, CURRENCY_RUB)

    @property
    def price_004_usd(self):
        return self._price_value(PRICE_TYPE_004, CURRENCY_USD)

    def _stock_value(self, warehouse_code: str) -> int:
        """Остаток `max(0, remainder - reserve)` по складу; `warehouse_code`; возвращает `int`; нет строки -> 0."""
        for stock in self.stocks:
            if stock.warehouse is not None and stock.warehouse.code == warehouse_code:
                return max(0, (stock.remainder or 0) - (stock.reserve or 0))
        return 0

    @property
    def stock_spb_tp(self):
        """Остаток на складе SPB TP; аргументы нет; возвращает `int`."""
        return self._stock_value(WAREHOUSE_SPB_TP)

    @property
    def stock_msk(self):
        """Остаток на складе МСК; аргументы нет; возвращает `int`."""
        return self._stock_value(WAREHOUSE_MSK)

    @property
    def stock_spb_osh(self):
        """Остаток на складе SPB OSH; аргументы нет; возвращает `int`."""
        return self._stock_value(WAREHOUSE_SPB_OSH)

    @property
    def stock_spb_svh(self):
        """Остаток на складе SPB SVH; аргументы нет; возвращает `int`."""
        return self._stock_value(WAREHOUSE_SPB_SVH)

    @property
    def stock_spb_bsho(self):
        """Остаток на складе SPB BSHO; аргументы нет; возвращает `int`."""
        return self._stock_value(WAREHOUSE_SPB_BSHO)


class Warehouse(db.Model):
    """Склад остатков."""

    __tablename__ = "warehouses"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    stocks = db.relationship("PrimitiveStock", back_populates="warehouse", cascade="all, delete-orphan")


class PriceType(db.Model):
    """Тип цены примитива: розничная / скидочная / входная."""

    __tablename__ = "price_types"

    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(50), unique=True, nullable=False)
    name = db.Column(db.String(255), nullable=False)
    active = db.Column(db.Boolean, nullable=False, default=True, server_default=db.true())

    values = db.relationship("PrimitivePrice", back_populates="price_type", cascade="all, delete-orphan")


class PrimitivePrice(db.Model):
    """Складская цена примитива; примитив × тип цены × валюта."""

    __tablename__ = "primitive_prices"

    __table_args__ = (
        db.CheckConstraint("currency IN ('RUB', 'USD')", name="ck_primitive_prices_currency"),
    )

    primitive_id = db.Column(db.Integer, db.ForeignKey("primitives.id"), primary_key=True)
    price_type_id = db.Column(db.Integer, db.ForeignKey("price_types.id"), primary_key=True)
    currency = db.Column(db.String(3), primary_key=True)
    price = db.Column(db.Numeric(10, 2), nullable=False, default=0, server_default=db.text("0"))

    primitive = db.relationship("Primitive", back_populates="prices")
    price_type = db.relationship("PriceType", back_populates="values")


class PrimitiveStock(db.Model):
    """Остаток примитива на складе; строка = примитив × склад."""

    __tablename__ = "primitive_stock"

    primitive_id = db.Column(db.Integer, db.ForeignKey("primitives.id"), primary_key=True)
    warehouse_id = db.Column(db.Integer, db.ForeignKey("warehouses.id"), primary_key=True)
    remainder = db.Column(db.Integer, nullable=False, default=0, server_default=db.text("0"))
    reserve = db.Column(db.Integer, nullable=False, default=0, server_default=db.text("0"))

    primitive = db.relationship("Primitive", back_populates="stocks")
    warehouse = db.relationship("Warehouse", back_populates="stocks")
