"""Маршруты расширения «Контент» (администратор/редактор): материалы и категории контента."""

import re

from flask import flash, redirect, render_template, request, url_for

from app.extensions import db
from app.constants import ADMIN_GROUP_ID, DEFAULT_CATEGORY_NAME, EDITOR_GROUP_ID
from app.modules.auth.decorators import role_required
from app.modules.content import content_bp
from app.modules.content.forms import ContentCategoryForm, ContentMaterialForm
from app.modules.content.models import ContentCategory, ContentMaterial


def _slugify(value: str) -> str:
    """Делает простой slug из строки; `value: str`; возвращает `str`."""
    slug = re.sub(r"[^a-zA-Z0-9а-яА-ЯёЁ]+", "-", value.strip().lower()).strip("-")
    return slug


def _category_choices(exclude_id: int | None = None, empty_label: str = DEFAULT_CATEGORY_NAME) -> list[tuple[int, str]]:
    """Список категорий контента + пустой вариант; `exclude_id`, `empty_label`; возвращает `list[tuple[int, str]]`."""
    query = ContentCategory.query.order_by(ContentCategory.name)
    if exclude_id is not None:
        query = query.filter(ContentCategory.id != exclude_id)
    categories = query.all()
    return [(0, empty_label)] + [(category.id, category.name) for category in categories]


def _would_create_cycle(category_id: int, parent_id: int | None) -> bool:
    """Проверяет, создаст ли выбор родителя цикл или самоссылку; `category_id: int`, `parent_id: int | None`; возвращает `bool`."""
    if parent_id is None:
        return False
    if parent_id == category_id:
        return True
    seen: set[int] = set()
    current_id = parent_id
    while current_id is not None and current_id not in seen:
        if current_id == category_id:
            return True
        seen.add(current_id)
        current = db.session.get(ContentCategory, current_id)
        current_id = current.parent_id if current is not None else None
    return False


def _apply_unique_slug(material: ContentMaterial, raw_slug: str) -> None:
    """Задаёт уникальный slug материала; `material`, `raw_slug`; возвращает `None`."""
    base = _slugify(raw_slug) or _slugify(material.title) or f"material-{material.id or ''}".strip("-")
    base = base or "material"
    slug = base
    counter = 2
    while True:
        existing = ContentMaterial.query.filter(ContentMaterial.slug == slug, ContentMaterial.id != material.id).first()
        if existing is None:
            break
        slug = f"{base}-{counter}"
        counter += 1
    material.slug = slug


# --- Материалы ---

@content_bp.route("/materials")
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def materials_list():
    """Список материалов; пагинация; администратор/редактор."""
    page = request.args.get("page", 1, type=int)
    per_page = 20
    q = request.args.get("q", "").strip()
    category_id = request.args.get("category_id", type=int)
    status = request.args.get("status", "active").strip()

    query = ContentMaterial.query
    if q:
        query = query.filter(ContentMaterial.title.ilike(f"%{q}%"))
    if category_id:
        query = query.filter(ContentMaterial.category_id == category_id)
    if status == "active":
        query = query.filter(ContentMaterial.active.is_(True))
    elif status == "inactive":
        query = query.filter(ContentMaterial.active.is_(False))

    pagination = query.order_by(ContentMaterial.id.desc()).paginate(page=page, per_page=per_page, error_out=False)
    return render_template(
        "content/materials_list.html",
        materials=pagination.items,
        pagination=pagination,
        categories=ContentCategory.query.order_by(ContentCategory.name).all(),
        q=q,
        category_id=category_id,
        status=status,
    )


@content_bp.route("/materials/create", methods=["GET", "POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def material_create():
    """Создание материала; администратор/редактор."""
    form = ContentMaterialForm()
    form.category_id.choices = _category_choices()
    if form.validate_on_submit():
        material = ContentMaterial(
            title=form.title.data.strip(),
            body=form.body.data or "",
            author=(form.author.data or "").strip() or None,
            category_id=form.category_id.data or None,
            active=form.active.data,
        )
        db.session.add(material)
        db.session.flush()
        _apply_unique_slug(material, (form.slug.data or "").strip())
        db.session.commit()
        flash("Материал создан.", "success")
        return redirect(url_for("content.materials_list"))
    return render_template("content/material_form.html", form=form, material=None)


@content_bp.route("/materials/<int:material_id>/edit", methods=["GET", "POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def material_edit(material_id: int):
    """Редактирование материала; `material_id: int`; администратор/редактор."""
    material = db.session.get(ContentMaterial, material_id)
    if material is None:
        flash("Материал не найден.", "error")
        return redirect(url_for("content.materials_list"))
    form = ContentMaterialForm(obj=material)
    form.category_id.choices = _category_choices()
    if request.method == "GET":
        form.category_id.data = material.category_id or 0
        form.slug.data = material.slug or ""
    if form.validate_on_submit():
        material.title = form.title.data.strip()
        material.body = form.body.data or ""
        material.author = (form.author.data or "").strip() or None
        material.category_id = form.category_id.data or None
        material.active = form.active.data
        _apply_unique_slug(material, (form.slug.data or "").strip())
        db.session.commit()
        flash("Материал обновлён.", "success")
        return redirect(url_for("content.materials_list"))
    return render_template("content/material_form.html", form=form, material=material)


@content_bp.route("/materials/<int:material_id>/delete", methods=["POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def material_delete(material_id: int):
    """Мягкое удаление материала (active=False); `material_id: int`; администратор/редактор."""
    material = db.session.get(ContentMaterial, material_id)
    if material is None:
        flash("Материал не найден.", "error")
        return redirect(url_for("content.materials_list"))
    material.active = False
    db.session.commit()
    flash("Материал удалён.", "success")
    return redirect(url_for("content.materials_list"))


# --- Категории контента ---

@content_bp.route("/categories")
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def categories_list():
    """Список категорий контента; пагинация + поиск + статус; администратор/редактор."""
    page = request.args.get("page", 1, type=int)
    per_page = 20
    q = request.args.get("q", "").strip()
    status = request.args.get("status", "active").strip()

    query = ContentCategory.query
    if q:
        query = query.filter(ContentCategory.name.ilike(f"%{q}%"))
    if status == "active":
        query = query.filter(ContentCategory.active.is_(True))
    elif status == "inactive":
        query = query.filter(ContentCategory.active.is_(False))

    pagination = query.order_by(ContentCategory.name).paginate(page=page, per_page=per_page, error_out=False)
    return render_template("content/categories_list.html", categories=pagination.items, pagination=pagination, q=q, status=status)


@content_bp.route("/categories/create", methods=["GET", "POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def category_create():
    """Создание категории контента; администратор/редактор."""
    form = ContentCategoryForm()
    form.parent_id.choices = _category_choices(empty_label="Без родителя")
    if form.validate_on_submit():
        name = form.name.data.strip()
        if ContentCategory.query.filter_by(name=name).first() is not None:
            flash("Категория с таким названием уже существует.", "error")
            return render_template("content/category_form.html", form=form, category=None)
        parent_id = form.parent_id.data or None
        category = ContentCategory(name=name, active=form.active.data, parent_id=parent_id)
        db.session.add(category)
        db.session.commit()
        flash("Категория создана.", "success")
        return redirect(url_for("content.categories_list"))
    return render_template("content/category_form.html", form=form, category=None)


@content_bp.route("/categories/<int:category_id>/edit", methods=["GET", "POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def category_edit(category_id: int):
    """Редактирование категории контента; `category_id: int`; администратор/редактор."""
    category = db.session.get(ContentCategory, category_id)
    if category is None:
        flash("Категория не найдена.", "error")
        return redirect(url_for("content.categories_list"))
    form = ContentCategoryForm(obj=category)
    form.parent_id.choices = _category_choices(exclude_id=category.id, empty_label="Без родителя")
    if request.method == "GET":
        form.parent_id.data = category.parent_id or 0
    if form.validate_on_submit():
        name = form.name.data.strip()
        existing = ContentCategory.query.filter(ContentCategory.name == name, ContentCategory.id != category.id).first()
        if existing is not None:
            flash("Категория с таким названием уже существует.", "error")
            return render_template("content/category_form.html", form=form, category=category)
        parent_id = form.parent_id.data or None
        if parent_id == category.id or _would_create_cycle(category.id, parent_id):
            flash("Недопустимая родительская категория: самоссылка или цикл.", "error")
            return render_template("content/category_form.html", form=form, category=category)
        category.name = name
        category.active = form.active.data
        category.parent_id = parent_id
        db.session.commit()
        flash("Категория обновлена.", "success")
        return redirect(url_for("content.categories_list"))
    return render_template("content/category_form.html", form=form, category=category)


@content_bp.route("/categories/<int:category_id>/delete", methods=["POST"])
@role_required(ADMIN_GROUP_ID, EDITOR_GROUP_ID)
def category_delete(category_id: int):
    """Удаляет категорию контента; дети и материалы остаются без категории/родителя (SET NULL); `category_id: int`; администратор/редактор."""
    category = db.session.get(ContentCategory, category_id)
    if category is None:
        flash("Категория не найдена.", "error")
        return redirect(url_for("content.categories_list"))
    # дочерние категории остаются без родителя (SET NULL)
    ContentCategory.query.filter_by(parent_id=category.id).update({"parent_id": None})
    # материалы остаются без категории
    ContentMaterial.query.filter_by(category_id=category.id).update({"category_id": None})
    db.session.delete(category)
    db.session.commit()
    flash("Категория удалена.", "success")
    return redirect(url_for("content.categories_list"))
