"""Маршруты расширения «Каталог»: товары, категории, примитивы и магазины."""

from flask import Response, flash, redirect, render_template, request, url_for
from flask_sqlalchemy.pagination import Pagination

from app.extensions import db
from app.modules.auth.decorators import admin_required, manager_required
from app.modules.catalog import catalog_bp
from app.modules.catalog.forms import (
    CategoryForm,
    MarketplaceForm,
    PrimitiveForm,
    ProductForm,
)
from app.modules.catalog.constants import (
    DEFAULT_PRODUCT_MARKETPLACE_STATUS,
    NO_STOCK_FIELDS,
    OZON_INCOMPLETE_MESSAGE,
    OZON_MARKETPLACE_TYPE,
    WB_MARKETPLACE_TYPE,
    YANDEX_MARKETPLACE_TYPE,
)
from app.modules.catalog.ozon_import import (
    ImportResult,
    import_ozon_data,
    import_ozon_stock as import_ozon_stock_service,
)
from app.modules.catalog.yandex_import import _merge_result, import_yandex_data, import_yandex_stock
from app.modules.catalog.wb_import import import_wb_data, import_wb_stock
from app.modules.catalog.models import (
    Category,
    Marketplace,
    Primitive,
    Product,
    ProductMarketplace,
    product_primitives,
)
from app.modules.catalog.services import (
    create_category,
    create_marketplace,
    create_primitive,
    create_product,
    delete_category,
    delete_marketplace,
    delete_primitive,
    delete_product,
    get_categories,
    get_primitives,
    import_primitives_from_feed,
    update_category,
    update_marketplace,
    update_primitive,
    update_prices_from_report,
    update_product,
)
from app.modules.settings.services import get_setting

class _ListPagination(Pagination):
    """Пагинация по уже выбранному списку (фильтр «Без остатков»)."""

    def __init__(self, items: list, page: int, per_page: int = 20):
        """Создаёт пагинацию по списку; `items`, `page`, `per_page`; возвращает `None`."""
        self._items = items
        super().__init__(page=page, per_page=per_page, error_out=False, count=True)

    def _query_items(self) -> list:
        """Возвращает текущую страницу; аргументы нет; возвращает `list`."""
        return self._items[self._query_offset:self._query_offset + self.per_page]

    def _query_count(self) -> int:
        """Возвращает число элементов; аргументы нет; возвращает `int`."""
        return len(self._items)


def _paginate_items(items: list, page: int, per_page: int = 20) -> Pagination:
    """Пагинирует список; `items`, `page`, `per_page`; возвращает `Pagination`."""
    return _ListPagination(items=items, page=page, per_page=per_page)


def _has_no_stock(item) -> bool:
    """Проверяет, что по всем складам нулевой остаток."""
    return all(getattr(item, field, 0) == 0 for field in NO_STOCK_FIELDS)


def _prepare_marketplace_statuses(form, marketplaces, product=None) -> None:
    """Заполняет статусы размещения при показе формы, не перезаписывая POST."""
    while len(form.marketplace_statuses.entries) > 0:
        form.marketplace_statuses.pop_entry()
    existing_links = (
        {link.marketplace_id: link for link in product.marketplace_links}
        if product is not None
        else {}
    )
    for marketplace in marketplaces:
        entry = form.marketplace_statuses.append_entry()
        entry.marketplace_id.data = marketplace.id
        entry.marketplace_type.data = marketplace.marketplace_type
        entry.status.data = (
            product.marketplace_status(marketplace.id) if product else None
        ) or DEFAULT_PRODUCT_MARKETPLACE_STATUS
        link = existing_links.get(marketplace.id)
        entry.external_offer_id.data = link.external_offer_id if link else None

        if marketplace.marketplace_type == WB_MARKETPLACE_TYPE:
            entry.wb_subject_id.data = link.wb_subject_id if link else None
            entry.wb_parent_id.data = link.wb_parent_id if link else None
            entry.wb_chrt_id.data = link.wb_chrt_id if link else None


@catalog_bp.route("/products")
@manager_required
def products_list() -> str:
    """Выводит каталог товаров; аргументы нет; возвращает `str`."""
    tab = request.args.get("tab", "prices")
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    marketplace_id = request.args.get("marketplace_id", type=int)
    marketplace_status = request.args.get("marketplace_status", "").strip()
    no_stock = request.args.get("no_stock")
    active = request.args.get("active")

    query = Product.query
    if q:
        query = query.filter(
            (Product.name.ilike(f"%{q}%"))
            | (Product.sku.ilike(f"%{q}%"))
            | (Product.primitives.any(Primitive.sku.ilike(f"%{q}%")))
        )
    if category_id:
        query = query.filter(Product.category_id == category_id)
    if marketplace_id:
        if marketplace_status:
            query = query.filter(Product.marketplace_links.any(
                (ProductMarketplace.marketplace_id == marketplace_id) &
                (ProductMarketplace.status == marketplace_status)
            ))
        else:
            query = query.filter(Product.marketplace_links.any(
                ProductMarketplace.marketplace_id == marketplace_id
            ))
    if active == "1":
        query = query.filter(Product.active.is_(True))

    page = request.args.get("page", 1, type=int)
    per_page = 20

    if no_stock == "1" and tab == "stock":
        all_products = query.order_by(Product.id).all()
        pagination = _paginate_items(
            [product for product in all_products if _has_no_stock(product)],
            page=page,
            per_page=per_page,
        )
    else:
        pagination = query.order_by(Product.id).paginate(page=page, per_page=per_page, error_out=False)
    products = pagination.items

    categories = get_categories()
    marketplaces = Marketplace.query.order_by(Marketplace.name).all()
    ozon_marketplaces = [
        marketplace for marketplace in marketplaces
        if marketplace.marketplace_type == OZON_MARKETPLACE_TYPE
    ]
    yandex_marketplaces = [
        marketplace for marketplace in marketplaces
        if marketplace.marketplace_type == YANDEX_MARKETPLACE_TYPE
    ]
    wb_marketplaces = [
        marketplace for marketplace in marketplaces
        if marketplace.marketplace_type == WB_MARKETPLACE_TYPE
    ]
    return render_template("catalog/products.html", products=products, pagination=pagination,
                           categories=categories, marketplaces=marketplaces,
                           ozon_marketplaces=ozon_marketplaces,
                           yandex_marketplaces=yandex_marketplaces,
                           wb_marketplaces=wb_marketplaces,
                           ozon_type=OZON_MARKETPLACE_TYPE,
                           yandex_type=YANDEX_MARKETPLACE_TYPE,
                           wb_type=WB_MARKETPLACE_TYPE,
                           q=q, category_id=category_id, marketplace_id=marketplace_id,
                           marketplace_status=marketplace_status, no_stock=no_stock, active=active,
                           tab=tab)


@catalog_bp.route("/products/import", methods=["POST"])
@manager_required
def import_marketplace() -> Response:
    """Обновляет выбранное (`update`); аргументы нет; `Response`; PRG; `update=commissions`->`import_*_data`, `update=stocks`->`import_*_stock`, `update=all`->оба; `prices`/`characteristics`/`filter`/`marketplace_id`-фильтр не влияют."""
    # Что обновлять; неизвестное/disabled (`prices`,`characteristics`,`filter`)
    update = (request.form.get("update") or "all").strip() or "all"
    do_commissions = update in ("all", "commissions")
    do_stocks = update in ("all", "stocks")

    # Где обновлять;
    raw_marketplace_id = request.form.get("update_marketplace_id")
    marketplace_id: int | None = None
    marketplace_missing = False

    # Только пустое значение или None означают все магазины; нечисловая строка не должна запускать всё.
    if raw_marketplace_id is not None and raw_marketplace_id.strip() not in ("", "None"):
        try:
            marketplace_id = int(raw_marketplace_id.strip())
        except ValueError:
            marketplace_missing = True

    result = ImportResult()
    marketplace_type: str | None = None
    marketplace: Marketplace | None = None

    if marketplace_missing:
        db.session.rollback()
        result.failed += 1
        result.messages.append("Магазин не найден.")
    elif marketplace_id is not None:
        marketplace = db.session.get(Marketplace, marketplace_id)
        if marketplace is None:
            db.session.rollback()
            marketplace_missing = True
            result.failed += 1
            result.messages.append("Магазин не найден.")
        else:
            marketplace_type = marketplace.marketplace_type

    selected_ozon_id = marketplace_id if marketplace_type == OZON_MARKETPLACE_TYPE else None
    selected_yandex_id = marketplace_id if marketplace_type == YANDEX_MARKETPLACE_TYPE else None
    selected_wb_id = marketplace_id if marketplace_type == WB_MARKETPLACE_TYPE else None
    update_ozon = not marketplace_missing and (marketplace_id is None or marketplace_type == OZON_MARKETPLACE_TYPE)
    update_yandex = not marketplace_missing and (marketplace_id is None or marketplace_type == YANDEX_MARKETPLACE_TYPE)
    update_wb = not marketplace_missing and (marketplace_id is None or marketplace_type == WB_MARKETPLACE_TYPE)

    try:
        if marketplace_missing:
            pass
        elif marketplace_id is not None and marketplace_type not in (OZON_MARKETPLACE_TYPE, YANDEX_MARKETPLACE_TYPE, WB_MARKETPLACE_TYPE):
            result.skipped += 1
            result.messages.append(f"«{marketplace.name}»: обновление для этого типа магазина не поддерживается.")
        else:
            if update_ozon:
                if do_commissions:
                    _merge_result(result, import_ozon_data(selected_ozon_id))
                if do_stocks:
                    _merge_result(result, import_ozon_stock_service(selected_ozon_id))
            if update_yandex:
                if do_commissions:
                    _merge_result(result, import_yandex_data(selected_yandex_id))
                if do_stocks:
                    _merge_result(result, import_yandex_stock(selected_yandex_id))
            if update_wb:
                if do_commissions:
                    _merge_result(result, import_wb_data(selected_wb_id))
                if do_stocks:
                    _merge_result(result, import_wb_stock(selected_wb_id))
    except Exception as error:
        # Гарантируем показ сообщения и PRG, даже если шаг магазина упал неожиданно.
        db.session.rollback()
        result.failed += 1
        result.messages.append(OZON_INCOMPLETE_MESSAGE)
        result.messages.append(str(error))

    # Ошибки (нет цены/комиссии, не найдено, неполные данные) — категория error.
    has_problems = bool(result.failed or result.not_found or result.skipped)
    any_updated = bool(
        result.updated_products or result.updated_prices or result.updated_commissions or result.updated_stock
    )
    flash(result.summary(), "error" if has_problems or not any_updated else "success")

    # PRG сохраняет текущие фильтры/вкладку; `update`,`update_marketplace_id`,`Фильтр` не протаскиваем; `marketplace_id`-фильтр не перезаписываем.
    redirect_args = request.args.to_dict()
    redirect_args.pop("update", None)
    redirect_args.pop("update_marketplace_id", None)
    tab = request.form.get("tab", request.args.get("tab", "prices")).strip() or "prices"
    redirect_args["tab"] = tab

    marketplace_status = request.form.get(
        "marketplace_status",
        request.args.get("marketplace_status", ""),
    ).strip()
    redirect_args.pop("marketplace_status", None)
    if marketplace_status:
        redirect_args["marketplace_status"] = marketplace_status

    return redirect(url_for("catalog.products_list", **redirect_args))


@catalog_bp.route("/products/import-ozon", methods=["POST"])
@manager_required
def import_ozon() -> Response:
    """Импортирует цены и комиссии товаров из Ozon Seller API."""
    marketplace_id = request.form.get("marketplace_id", type=int)
    result = import_ozon_data(marketplace_id)
    flash(result.summary(), "success" if result.updated_products else "error")

    args = {"tab": "prices"}
    if marketplace_id is not None:
        args["marketplace_id"] = marketplace_id
    return redirect(url_for("catalog.products_list", **args))


@catalog_bp.route("/products/import-yandex", methods=["POST"])
@manager_required
def import_yandex() -> Response:
    """Импортирует тарифы и комиссии Яндекс; аргументы нет; возвращает `Response`; PRG."""
    marketplace_id = request.form.get("marketplace_id", type=int)
    result = import_yandex_data(marketplace_id)
    flash(result.summary(), "success" if result.updated_products else "error")

    args = {"tab": "prices"}
    if marketplace_id is not None:
        args["marketplace_id"] = marketplace_id
    return redirect(url_for("catalog.products_list", **args))


@catalog_bp.route("/products/import-ozon-stock", methods=["POST"])
@manager_required
def import_ozon_stock() -> Response:
    """Импортирует остатки FBS товаров из Ozon Seller API."""
    from app.modules.catalog.ozon_import import import_ozon_stock as do_import

    marketplace_id = request.form.get("marketplace_id", type=int)
    result = do_import(marketplace_id)
    flash(result.summary(), "success" if result.updated_stock else "error")

    args = {"tab": "stock"}
    if marketplace_id is not None:
        args["marketplace_id"] = marketplace_id
    return redirect(url_for("catalog.products_list", **args))




@catalog_bp.route("/products/update-prices", methods=["POST"])
@manager_required
def update_prices() -> Response:
    """Обновляет цены товаров из отчёта xlsx (колонка «новая цена» per-marketplace); аргументы нет; `Response`; PRG.

    Только наша сторона (`Product.price_*`); маркетплейсы не трогаем; частичное применение; ошибки во flash.
    """
    redirect_args = request.args.to_dict()
    target = url_for("catalog.products_list", **redirect_args)

    file = request.files.get("file")
    if file is None or not file.filename:
        flash("Файл не выбран.", "error")
        return redirect(target)

    try:
        result = update_prices_from_report(file.stream, file.filename)
    except Exception as error:
        db.session.rollback()
        flash(f"Ошибка обновления цен: {error}", "error")
        return redirect(target)

    if result.updated:
        flash(f"Обновлено товаров: {result.updated}. Пропущено: {result.skipped}.", "success")
    else:
        flash(f"Не обновлено ни одного товара. Пропущено: {result.skipped}.", "warning")

    # Сообщения об ошибках (с ограничением количества во flash).
    max_shown = 20
    for message in result.errors[:max_shown]:
        flash(message, "error")
    if len(result.errors) > max_shown:
        flash(f"…и ещё ошибок: {len(result.errors) - max_shown}.", "error")

    return redirect(target)


@catalog_bp.route("/products/create", methods=["GET", "POST"])
@manager_required
def product_create() -> Response | str:
    """Создаёт товар; аргументы нет; возвращает `Response | str`."""
    tab = request.args.get("tab", "main")
    form = ProductForm()
    form.category_id.choices = [(category.id, category.name) for category in get_categories()]

    marketplaces = Marketplace.query.order_by(Marketplace.name).all()
    if request.method == "GET":
        _prepare_marketplace_statuses(form, marketplaces)

    primitives = get_primitives()

    if form.validate_on_submit():
        try:
            create_product(form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/product_form.html", form=form, primitives=primitives, marketplaces=marketplaces, tab=tab)

        flash(f"Товар {form.name.data} создан.", "success")
        return redirect(url_for("catalog.products_list", tab=tab))

    return render_template("catalog/product_form.html", form=form, primitives=primitives, marketplaces=marketplaces, tab=tab)


@catalog_bp.route("/products/<int:product_id>/edit", methods=["GET", "POST"])
@manager_required
def product_edit(product_id: int) -> Response | str:
    """Редактирует товар; `product_id: int`; возвращает `Response | str`."""
    tab = request.args.get("tab", "main")
    product: Product | None = db.session.get(Product, product_id)
    marketplaces = Marketplace.query.order_by(Marketplace.name).all()

    if product is None:
        flash("Товар не найден.", "error")
        return redirect(url_for("catalog.products_list"))

    form = ProductForm(obj=product)
    if request.method == "GET":
        _prepare_marketplace_statuses(form, marketplaces, product=product)
        while len(form.composition.entries) > 0:
            form.composition.pop_entry()
        for p in product.primitives:
            assoc = db.session.execute(
                product_primitives.select().where(
                    product_primitives.c.product_id == product.id,
                    product_primitives.c.primitive_id == p.id,
                )
            ).first()
            entry = form.composition.append_entry()
            entry.primitive_id.data = f"{p.sku} — {p.name}"
            entry.quantity.data = assoc.quantity if assoc else 1
        if not product.primitives:
            form.composition.append_entry()

    form.category_id.choices = [
        (category.id, category.name) for category in get_categories()
    ]

    primitives = get_primitives()

    if form.validate_on_submit():
        try:
            update_product(product.id, form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/product_form.html", form=form, product=product, primitives=primitives, marketplaces=marketplaces, tab=tab)

        flash("Изменения сохранены.", "success")
        return redirect(url_for("catalog.products_list", tab=tab))

    return render_template("catalog/product_form.html", form=form, product=product, primitives=primitives, marketplaces=marketplaces, tab=tab)


@catalog_bp.route("/products/<int:product_id>/delete", methods=["POST"])
@manager_required
def product_delete(product_id: int) -> Response:
    """Удаляет товар; `product_id: int`; возвращает `Response`."""
    try:
        delete_product(product_id)
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    else:
        flash("Товар удалён.", "success")
    return redirect(url_for("catalog.products_list"))


@catalog_bp.route("/categories")
@manager_required
def categories_list() -> str:
    """Выводит список категорий; аргументы нет; возвращает `str`."""
    get_categories()  # создаёт категорию по умолчанию при первом посещении
    q = request.args.get("q", "").strip()
    query = Category.query
    if q:
        query = query.filter(Category.name.ilike(f"%{q}%"))
    page = request.args.get("page", 1, type=int)
    pagination = query.order_by(Category.id).paginate(page=page, per_page=20, error_out=False)
    return render_template("catalog/categories.html", categories=pagination.items, pagination=pagination, q=q)


@catalog_bp.route("/categories/create", methods=["GET", "POST"])
@manager_required
def category_create() -> Response | str:
    """Создаёт категорию; аргументы нет; возвращает `Response | str`."""
    form = CategoryForm()
    if form.validate_on_submit():
        try:
            create_category(form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/category_form.html", form=form)

        flash(f"Категория {form.name.data} создана.", "success")
        return redirect(url_for("catalog.categories_list"))

    return render_template("catalog/category_form.html", form=form)


@catalog_bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@manager_required
def category_edit(category_id: int) -> Response | str:
    """Редактирует категорию; `category_id: int`; возвращает `Response | str`."""
    category: Category | None = db.session.get(Category, category_id)
    if category is None:
        flash("Категория не найдена.", "error")
        return redirect(url_for("catalog.categories_list"))

    form = CategoryForm(obj=category)
    if form.validate_on_submit():
        try:
            update_category(category.id, form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/category_form.html", form=form, category=category)

        flash("Изменения сохранены.", "success")
        return redirect(url_for("catalog.categories_list"))

    return render_template("catalog/category_form.html", form=form, category=category)


@catalog_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@manager_required
def category_delete(category_id: int) -> Response:
    """Удаляет категорию; `category_id: int`; возвращает `Response`."""
    try:
        delete_category(category_id)
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    else:
        flash("Категория удалена.", "success")
    return redirect(url_for("catalog.categories_list"))


def _marketplace_settings_tab(marketplace_type: str | None) -> str:
    """Возвращает вкладку настроек; `marketplace_type`; возвращает `str`."""
    if marketplace_type == OZON_MARKETPLACE_TYPE:
        return "ozon"
    if marketplace_type == YANDEX_MARKETPLACE_TYPE:
        return "yandex"
    if marketplace_type == WB_MARKETPLACE_TYPE:
        return "wb"
    return ""


def _marketplace_tab(tab: str, marketplace_type: str | None) -> str:
    """Нормализует вкладку; `tab`, `marketplace_type`; возвращает `str`."""
    settings_tab = _marketplace_settings_tab(marketplace_type)
    if tab == "main":
        return "main"
    if settings_tab and tab == settings_tab:
        return tab
    return "main"


@catalog_bp.route("/marketplaces")
@manager_required
def marketplaces_list() -> str:
    """Выводит список магазинов; аргументы нет; возвращает `str`."""
    page = request.args.get("page", 1, type=int)
    pagination = Marketplace.query.order_by(Marketplace.id).paginate(page=page, per_page=20, error_out=False)
    return render_template("catalog/marketplaces.html", marketplaces=pagination.items, pagination=pagination)


@catalog_bp.route("/marketplaces/create", methods=["GET", "POST"])
@manager_required
def marketplace_create() -> Response | str:
    """Создаёт магазин; аргументы нет; возвращает `Response | str`."""
    form = MarketplaceForm()
    requested_tab = request.form.get("tab", request.args.get("tab", "main"))
    tab = _marketplace_tab(requested_tab, form.marketplace_type.data)
    if form.validate_on_submit():
        try:
            create_marketplace(form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/marketplace_form.html", form=form, tab=tab)

        flash(f"Магазин {form.name.data} создан.", "success")
        return redirect(url_for("catalog.marketplaces_list"))

    return render_template("catalog/marketplace_form.html", form=form, tab=tab)


@catalog_bp.route("/marketplaces/<int:marketplace_id>/edit", methods=["GET", "POST"])
@manager_required
def marketplace_edit(marketplace_id: int) -> Response | str:
    """Редактирует магазин; `marketplace_id: int`; возвращает `Response | str`."""
    marketplace: Marketplace | None = db.session.get(Marketplace, marketplace_id)
    if marketplace is None:
        flash("Марктеплейс не найден.", "error")
        return redirect(url_for("catalog.marketplaces_list"))

    form = MarketplaceForm(obj=marketplace)
    if request.method == "GET":
        form.api_key.data = ""        # не выводить текущий ключ в HTML
        form.clear_api_key.data = False
    requested_tab = request.form.get("tab", request.args.get("tab", "main"))
    tab = _marketplace_tab(requested_tab, form.marketplace_type.data)
    if form.validate_on_submit():
        try:
            update_marketplace(marketplace.id, form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/marketplace_form.html", form=form, marketplace=marketplace, tab=tab)

        flash("Изменения сохранены.", "success")
        return redirect(url_for("catalog.marketplaces_list"))

    return render_template("catalog/marketplace_form.html", form=form, marketplace=marketplace, tab=tab)


@catalog_bp.route("/marketplaces/<int:marketplace_id>/delete", methods=["POST"])
@manager_required
def marketplace_delete(marketplace_id: int) -> Response:
    """Удаляет магазин; `marketplace_id: int`; возвращает `Response`."""
    try:
        delete_marketplace(marketplace_id)
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    else:
        flash("Маркетплейс удален.", "success")
    return redirect(url_for("catalog.marketplaces_list"))


@catalog_bp.route("/primitives")
@manager_required
def primitives_list() -> str:
    """Выводит список примитивов; аргументы нет; возвращает `str`."""
    q = request.args.get("q", "").strip()
    no_stock = request.args.get("no_stock")
    query = Primitive.query
    if q:
        query = query.filter((Primitive.name.ilike(f"%{q}%")) | (Primitive.sku.ilike(f"%{q}%")))

    page = request.args.get("page", 1, type=int)
    per_page = 20

    if no_stock == "1":
        all_items = query.order_by(Primitive.id).all()
        pagination = _paginate_items(
            [item for item in all_items if _has_no_stock(item)],
            page=page,
            per_page=per_page,
        )
    else:
        pagination = query.order_by(Primitive.id).paginate(page=page, per_page=per_page, error_out=False)
    primitives = pagination.items

    return render_template("catalog/primitives.html", primitives=primitives, pagination=pagination,
                           q=q, no_stock=no_stock)


@catalog_bp.route("/primitives/create", methods=["GET", "POST"])
@manager_required
def primitive_create() -> Response | str:
    """Создаёт примитив; аргументы нет; возвращает `Response | str`."""
    form = PrimitiveForm()
    if form.validate_on_submit():
        try:
            create_primitive(form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/primitive_form.html", form=form)
        flash(f"Примитив {form.name.data} создан.", "success")
        return redirect(url_for("catalog.primitives_list"))
    return render_template("catalog/primitive_form.html", form=form)


@catalog_bp.route("/primitives/<int:primitive_id>/edit", methods=["GET", "POST"])
@manager_required
def primitive_edit(primitive_id: int) -> Response | str:
    """Редактирует примитив; `primitive_id: int`; возвращает `Response | str`."""
    primitive: Primitive | None = db.session.get(Primitive, primitive_id)
    if primitive is None:
        flash("Примитив не найден.", "error")
        return redirect(url_for("catalog.primitives_list"))

    form = PrimitiveForm(obj=primitive)
    if form.validate_on_submit():
        try:
            update_primitive(primitive.id, form)
        except ValueError as error:
            flash(str(error), "error")
            return render_template("catalog/primitive_form.html", form=form, primitive=primitive)
        flash("Изменения сохранены.", "success")
        return redirect(url_for("catalog.primitives_list"))
    return render_template("catalog/primitive_form.html", form=form, primitive=primitive)


@catalog_bp.route("/primitives/<int:primitive_id>/delete", methods=["POST"])
@manager_required
def primitive_delete(primitive_id: int) -> Response:
    """Удаляет примитив; `primitive_id: int`; возвращает `Response`."""
    try:
        delete_primitive(primitive_id)
    except (ValueError, LookupError) as error:
        flash(str(error), "error")
    else:
        flash("Примитив удалён.", "success")
    return redirect(url_for("catalog.primitives_list"))


@catalog_bp.route("/primitives/import", methods=["POST"])
@manager_required
def primitives_import() -> Response:
    """Импортирует примитивы из фида; аргументы нет; возвращает `Response`."""
    feed_url = get_setting("feed_url")
    try:
        created, updated, file_path = import_primitives_from_feed(feed_url)
        flash(f"Импорт завершён: создано {created}, обновлено {updated}. Файл: {file_path}", "success")
    except Exception as error:
        flash(f"Ошибка импорта: {error}", "error")
    return redirect(url_for("catalog.primitives_list"))
