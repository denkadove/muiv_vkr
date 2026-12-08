"""Маршруты основной части приложения."""

from flask import Flask, flash, redirect, render_template, request, url_for
from flask_login import current_user, login_required

from app.constants import CHANGELOG_CATEGORY, INFO_CATEGORY
from app.modules.settings.services import get_changelog_category, get_info_category
from app.extensions import db
from app.modules.auth.decorators import manager_required
from app.modules.settings.constants import ADMIN_GROUP_ID

from app.modules.catalog.models import Product



def _render_info_page(slug: str, template: str = "page.html"):
    """Рендерит инфо-страницу из контента; `slug: str`, `template: str`; возвращает `str`."""
    from app.modules.content.models import ContentCategory, ContentMaterial

    material = (
        ContentMaterial.query
        .join(ContentCategory, ContentMaterial.category_id == ContentCategory.id)
        .filter(ContentMaterial.active.is_(True))
        .filter(ContentMaterial.slug == slug)
        .filter(ContentCategory.name == get_info_category())
        .first()
    )
    return render_template(template, material=material)


def register_routes(app: Flask) -> None:
    """Регистрирует маршруты и обработчики ошибок основной части; `app: Flask`; возвращает `None`."""

    @app.errorhandler(404)
    def page_not_found(error: Exception) -> tuple[str, int]:
        """Отдаёт страницу 404; `error: Exception`; возвращает `tuple[str, int]`."""
        return render_template("404.html"), 404

    @app.errorhandler(500)
    def internal_server_error(error: Exception) -> tuple[str, int]:
        """Отдаёт страницу 500; `error: Exception`; возвращает `tuple[str, int]`."""
        db.session.rollback()
        return render_template("500.html"), 500

    @app.route("/")
    def index() -> str:
        """Отдаёт главную страницу из контента; аргументы нет; возвращает `str`."""
        return _render_info_page("index", template="index.html")

    @app.route("/privacy")
    def privacy() -> str:
        """Отдаёт «Политика конфиденциальности» из контента; аргументы нет; возвращает `str`."""
        return _render_info_page("privacy")

    @app.route("/terms")
    def terms() -> str:
        """Отдаёт «Пользовательское соглашение» из контента; аргументы нет; возвращает `str`."""
        return _render_info_page("terms")

    @app.route("/faq")
    def faq() -> str:
        """Отдаёт страницу FAQ из контента; аргументы нет; возвращает `str`."""
        return _render_info_page("faq")

    @app.route("/docs")
    def docs() -> str:
        """Отдаёт страницу «Справка» из контента; аргументы нет; возвращает `str`."""
        return _render_info_page("docs")

    @app.route("/changelog")
    def changelog() -> str:
        """Отдаёт «История изменений» из контента; аргументы нет; возвращает `str`."""
        from app.modules.content.models import ContentCategory, ContentMaterial

        materials = (
            ContentMaterial.query
            .join(ContentCategory, ContentMaterial.category_id == ContentCategory.id)
            .filter(ContentMaterial.active.is_(True))
            .filter(ContentCategory.name == get_changelog_category())
            .order_by(ContentMaterial.created_at.desc(), ContentMaterial.id.desc())
            .all()
        )
        return render_template("changelog.html", materials=materials)

    @app.route("/products")
    @manager_required
    def products_public() -> str:
        """Отдаёт публичный каталог товаров с пагинацией; аргументы нет; возвращает `str`."""
        page = request.args.get("page", 1, type=int)
        pagination = Product.query.order_by(Product.id).paginate(page=page, per_page=20, error_out=False)
        return render_template("products.html", products=pagination.items, pagination=pagination)

    @app.route("/profile")
    @login_required
    def profile() -> str:
        """Перенаправляет на профиль текущего пользователя; аргументы нет; возвращает `Response`."""
        return redirect(url_for("profile_view", user_id=current_user.id))

    @app.route("/profile/<int:user_id>")
    @login_required
    def profile_view(user_id: int) -> str:
        """Отдаёт профиль пользователя; `user_id: int`; возвращает `str | Response`."""
        from app.modules.auth.models import User

        user = db.session.get(User, user_id)
        if user is None:
            flash("Пользователь не найден.", "error")
            return redirect(url_for("index"))

        is_admin = current_user.group_id == ADMIN_GROUP_ID
        is_self = user_id == current_user.id
        if not (is_admin or is_self):
            flash("Недостаточно прав.", "error")
            return redirect(url_for("index"))

        can_edit = is_admin or is_self
        return render_template("profile_view.html", user=user, can_edit=can_edit)

    @app.route("/profile/<int:user_id>/edit", methods=["GET", "POST"])
    @login_required
    def profile_edit(user_id: int) -> str:
        """Редактирует профиль и аватар; `user_id: int`; возвращает `str | Response`."""
        from app.modules.auth.forms import ProfileForm
        from app.modules.auth.models import User
        from werkzeug.utils import secure_filename
        import os

        user = db.session.get(User, user_id)
        if user is None:
            flash("Пользователь не найден.", "error")
            return redirect(url_for("index"))

        is_admin = current_user.group_id == ADMIN_GROUP_ID
        is_self = user_id == current_user.id
        if not (is_self or is_admin):
            flash("Недостаточно прав.", "error")
            return redirect(url_for("profile_view", user_id=user_id))

        form = ProfileForm()
        if request.method == "GET":
            form.name.data = user.name
            form.phone.data = user.phone
            form.position.data = user.position
            form.department.data = user.department
            form.email.data = user.email
            form.group_id.data = user.group_id

        if form.validate_on_submit():
            user.name = form.name.data.strip() if form.name.data else None
            user.phone = form.phone.data.strip() if form.phone.data else None
            user.position = form.position.data.strip() if form.position.data else None
            user.department = form.department.data.strip() if form.department.data else None

            if is_admin:
                if form.email.data:
                    user.email = form.email.data.strip()
                if form.group_id.data:
                    user.group_id = form.group_id.data

            if form.password.data:
                from app.modules.auth.services import _hash_password
                user.password = _hash_password(form.password.data)

            avatar = request.files.get("avatar")
            if avatar and avatar.filename:
                if avatar.content_length and avatar.content_length > 1 * 1024 * 1024:
                    flash("Файл аватара слишком большой (макс. 1 МБ).", "error")
                    return render_template("profile_edit.html", form=form, user=user, is_admin=is_admin)
                ext = os.path.splitext(avatar.filename)[1].lower()
                if ext not in (".jpg", ".jpeg", ".png", ".gif", ".webp"):
                    flash("Недопустимый формат аватара.", "error")
                    return render_template("profile_edit.html", form=form, user=user, is_admin=is_admin)
                filename = secure_filename(f"avatar_{user.id}{ext}")
                upload_dir = os.path.join(
                    os.path.dirname(os.path.abspath(__file__)), "..", "..", "static", "uploads", "avatars"
                )
                os.makedirs(upload_dir, exist_ok=True)
                avatar.save(os.path.join(upload_dir, filename))
                user.avatar = filename

            db.session.commit()
            flash("Профиль обновлён.", "success")
            return redirect(url_for("profile_view", user_id=user_id))

        return render_template("profile_edit.html", form=form, user=user, is_admin=is_admin)