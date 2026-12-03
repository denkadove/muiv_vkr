"""Модели каталога: категории, товары, маркетплейсы, примитивы."""

from datetime import datetime, timezone
from decimal import Decimal

from app.extensions import db
from app.modules.catalog.commission import calculate_fbs_commissions
from app.modules.catalog.integrations import OZON_MARKETPLACE_TYPE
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

    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), primary_key=True)
    marketplace_id = db.Column(db.Integer, db.ForeignKey("marketplaces.id"), primary_key=True)
    status = db.Column(db.String(10), nullable=False, default="x")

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

    product = db.relationship("Product", back_populates="marketplace_links")
    marketplace = db.relationship("Marketplace", back_populates="product_links")

    def price_for_marketplace(self) -> Decimal | None:
        """Цена продажи товара в USD для магазина связи.

        Особенности: тип «Озон» — `price_ozon`, «Яндекс» — `price_yandex`,
        «ВБ»/«WB» — `price_wb`; без товара, магазина или известного типа — None.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: цена в USD или None.

        Исключения:
            нет.
        """
        if self.product is None or self.marketplace is None:
            return None
        marketplace_type = self.marketplace.marketplace_type
        if marketplace_type == OZON_MARKETPLACE_TYPE:
            return as_decimal(self.product.price_ozon)
        if marketplace_type == "Яндекс":
            return as_decimal(self.product.price_yandex)
        if marketplace_type in ("ВБ", "WB"):
            return as_decimal(self.product.price_wb)
        return None

    def _fbs_commission(self, index: int) -> Decimal | None:
        """Итоговая комиссия FBS в рублях; цена товара переводится из USD.

        Особенности: считается только для магазинов типа «Озон»; цена — своя
        для магазина; без магазина или данных комиссии возвращается None;
        `index=0` — минимум, `index=1` — максимум.

        Аргументы:
            index: int — 0 минимум, 1 максимум.

        Возвращает:
            Decimal | None: комиссия FBS в рублях или None.

        Исключения:
            нет.
        """
        if self.marketplace is None or self.marketplace.marketplace_type != OZON_MARKETPLACE_TYPE:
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
        """Минимальная итоговая комиссия FBS, ₽; None, если не посчитать.

        Особенности: только для магазинов типа «Озон»; `_fbs_commission(0)`.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: минимальная комиссия FBS в рублях или None.

        Исключения:
            нет.
        """
        return self._fbs_commission(0)

    @property
    def fbs_commission_max(self) -> Decimal | None:
        """Максимальная итоговая комиссия FBS, ₽; None, если не посчитать.

        Особенности: только для магазинов типа «Озон»; `_fbs_commission(1)`.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: максимальная комиссия FBS в рублях или None.

        Исключения:
            нет.
        """
        return self._fbs_commission(1)

    @property
    def markup_min_usd(self) -> Decimal | None:
        """Минимальная наценка в $ (при максимальной комиссии).

        Особенности: цена продажи — своя для магазина; комиссия в $ через
        `rub_to_usd`; `None -> None`, округление 0.01.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: минимальная наценка в USD или None.

        Исключения:
            нет.
        """
        rate = get_exchange_rate()
        selling = self.price_for_marketplace()
        cost = as_decimal(self.product.cost_price) if self.product else None
        commission_max = rub_to_usd(self.fbs_commission_max, rate)
        if selling is None or cost is None or commission_max is None:
            return None
        return (selling - cost - commission_max).quantize(Decimal("0.01"))

    @property
    def markup_max_usd(self) -> Decimal | None:
        """Максимальная наценка в $ (при минимальной комиссии).

        Особенности: цена продажи — своя для магазина; комиссия в $ через
        `rub_to_usd`; `None -> None`, округление 0.01.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: максимальная наценка в USD или None.

        Исключения:
            нет.
        """
        rate = get_exchange_rate()
        selling = self.price_for_marketplace()
        cost = as_decimal(self.product.cost_price) if self.product else None
        commission_min = rub_to_usd(self.fbs_commission_min, rate)
        if selling is None or cost is None or commission_min is None:
            return None
        return (selling - cost - commission_min).quantize(Decimal("0.01"))

    @property
    def markup_min_percent(self) -> Decimal | None:
        """Минимальная наценка в % от цены входа.

        Особенности: `value/cost*100`; `None -> None`, `cost==0 -> None`,
        округление 0.01.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: минимальная наценка в процентах или None.

        Исключения:
            нет.
        """
        cost = as_decimal(self.product.cost_price) if self.product else None
        value = self.markup_min_usd
        if cost is None or cost == 0 or value is None:
            return None
        return (value / cost * 100).quantize(Decimal("0.01"))

    @property
    def markup_max_percent(self) -> Decimal | None:
        """Максимальная наценка в % от цены входа.

        Особенности: `value/cost*100`; `None -> None`, `cost==0 -> None`,
        округление 0.01.

        Аргументы:
            нет.

        Возвращает:
            Decimal | None: максимальная наценка в процентах или None.

        Исключения:
            нет.
        """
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
    category_id = db.Column(db.Integer, db.ForeignKey("categories.id"), nullable=False)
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
        """Цена входа: сумма цен примитивов с учётом количества."""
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
        return self._warehouse_stock("stock_spb_tp")

    @property
    def stock_msk(self):
        return self._warehouse_stock("stock_msk")

    @property
    def stock_spb_osh(self):
        return self._warehouse_stock("stock_spb_osh")

    @property
    def stock_spb_svh(self):
        return self._warehouse_stock("stock_spb_svh")

    @property
    def stock_spb_bsho(self):
        return self._warehouse_stock("stock_spb_bsho")

    @property
    def marketplaces(self):
        return [link.marketplace for link in self.marketplace_links]

    def marketplace_status(self, marketplace_id):
        for link in self.marketplace_links:
            if link.marketplace_id == marketplace_id:
                return link.status
        return None

    @property
    def marketplace_status_map(self):
        result = {}
        for link in self.marketplace_links:
            if link.marketplace:
                result[link.marketplace.short_name or link.marketplace.name] = link.status
        return result


class ProductImage(db.Model):
    """Фото товара."""

    __tablename__ = "product_images"

    id = db.Column(db.Integer, primary_key=True)
    product_id = db.Column(db.Integer, db.ForeignKey("products.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    is_main = db.Column(db.Boolean, default=False)
    sort_order = db.Column(db.Integer, default=0)

    product = db.relationship("Product", backref="images")


class Marketplace(db.Model):
    """Маркетплейсы."""

    __tablename__ = "marketplaces"
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    short_name = db.Column(db.String(50), nullable=True)
    marketplace_type = db.Column(db.String(50), nullable=False, default="Яндекс")
    description = db.Column(db.Text)
    api_key = db.Column(db.String(255), nullable=True, unique=True)
    # Ozon требует два заголовка: Client-Id и Api-Key
    client_id = db.Column(db.String(255), nullable=True)
    acquiring_percent = db.Column(db.Numeric(5, 4), nullable=True)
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
    price_208_rub = db.Column(db.Numeric(10, 2), nullable=True)
    price_208_usd = db.Column(db.Numeric(10, 2), nullable=True)
    price_213_rub = db.Column(db.Numeric(10, 2), nullable=True)
    price_213_usd = db.Column(db.Numeric(10, 2), nullable=True)
    price_004_rub = db.Column(db.Numeric(10, 2), nullable=True)
    price_004_usd = db.Column(db.Numeric(10, 2), nullable=True)
    update_price_only = db.Column(db.Boolean, default=False)
    update_stock_only = db.Column(db.Boolean, default=False)
    # Остатки по складам
    remainder_ism_spb_tp_73 = db.Column(db.Integer, default=0)
    remainder_ism_spb_tp_reserve_73 = db.Column(db.Integer, default=0)
    remainder_msk_salarevo_278 = db.Column(db.Integer, default=0)
    remainder_msk_salarevo_reserve_278 = db.Column(db.Integer, default=0)
    remainder_osha_spb_tp_305 = db.Column(db.Integer, default=0)
    remainder_osha_spb_tp_reserve_305 = db.Column(db.Integer, default=0)
    remainder_svh_179 = db.Column(db.Integer, default=0)
    remainder_svh_reserve_179 = db.Column(db.Integer, default=0)
    remainder_bsho_spb_tp_2 = db.Column(db.Integer, default=0)
    remainder_bsho_spb_tp_reserve_2 = db.Column(db.Integer, default=0)
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc), onupdate=lambda: datetime.now(timezone.utc))

    @property
    def stock_spb_tp(self):
        return max(0, self.remainder_ism_spb_tp_73 - self.remainder_ism_spb_tp_reserve_73)

    @property
    def stock_msk(self):
        return max(0, self.remainder_msk_salarevo_278 - self.remainder_msk_salarevo_reserve_278)

    @property
    def stock_spb_osh(self):
        return max(0, self.remainder_osha_spb_tp_305 - self.remainder_osha_spb_tp_reserve_305)

    @property
    def stock_spb_svh(self):
        return max(0, self.remainder_svh_179 - self.remainder_svh_reserve_179)

    @property
    def stock_spb_bsho(self):
        return max(0, self.remainder_bsho_spb_tp_2 - self.remainder_bsho_spb_tp_reserve_2)