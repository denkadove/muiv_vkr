"""Фабрика приложения: инициализация расширений и блюпринтов."""

import importlib

from flask import Flask, g, session
from flask_login import current_user
from sqlalchemy import text

from app.constants import ADMIN_GROUP_ID, APP_NAME
from app.database_access import db_role_for_group, external_schema_for_group
from app.extensions import bcrypt, csrf, db, login_manager, mail, migrate
from app.modules.content.seeds import seed_initial_content
from app.registry import ADMIN_EXTENSIONS, get_admin_menu

# Общие экземпляры расширений, привязываются к приложению в create_app


def _seed_content_if_ready(app: Flask) -> None:
    """Добавляет начальный контент при готовой schema; app; None; пропускает неподготовленную БД."""
    role_name = db_role_for_group(ADMIN_GROUP_ID)
    schema_name = external_schema_for_group(ADMIN_GROUP_ID)

    with app.app_context():
        session = db.session()
        session.rollback()

        tables_ready = bool(
            session.execute(
                text(
                    "SELECT "
                    "to_regclass('public.content_categories') IS NOT NULL "
                    "AND to_regclass('public.content_materials') IS NOT NULL "
                    "AND to_regclass('public.user_groups') IS NOT NULL"
                )
            ).scalar_one()
        )
        if not tables_ready:
            session.rollback()
            return

        role_ready = bool(
            session.execute(
                text(
                    "SELECT CASE "
                    "WHEN EXISTS (SELECT 1 FROM pg_roles WHERE rolname = :role_name) "
                    "THEN pg_has_role(current_user, :role_name, 'MEMBER') "
                    "ELSE false END"
                ),
                {"role_name": role_name},
            ).scalar_one()
        )
        if not role_ready:
            session.rollback()
            return

        session.rollback()
        session.execute(text(f'SET SESSION ROLE "{role_name}"'))
        session.execute(
            text("SELECT set_config('search_path', :value, false)"),
            {"value": schema_name + ",pg_catalog"},
        )
        seed_initial_content(session)
        session.commit()
        g.db_access_configured = True


def create_app() -> Flask:
    """Создаёт и настраивает Flask-приложение; аргументы нет; возвращает `Flask`."""
    app = Flask(__name__)
    app.config.from_object("config.Config")
    app.config["APP_NAME"] = app.config.get("APP_NAME", APP_NAME)

    bcrypt.init_app(app)
    db.init_app(app)
    csrf.init_app(app)
    login_manager.init_app(app)
    mail.init_app(app)
    migrate.init_app(app, db)

    app.before_request(login_manager._load_user)

    @app.before_request
    def set_db_access() -> None:
        """Настраивает PostgreSQL role и external schema текущей группы."""
        g.db_access_configured = True
        group_id: int | None = None
        if current_user.is_authenticated:
            group_id = current_user.group_id

        role_name = db_role_for_group(group_id)
        schema_name = external_schema_for_group(group_id)

        db.session.execute(text(f'SET SESSION ROLE "{role_name}"'))
        db.session.execute(
            text("SELECT set_config('search_path', :value, false)"),
            {"value": schema_name + ",pg_catalog"},
        )

    @app.teardown_appcontext
    def reset_db_access(error: BaseException | None) -> None:
        """Сбрасывает DB role и search_path перед возвратом connection в pool."""
        if not (getattr(g, "db_access_configured", False) or db.session().in_transaction()):
            db.session.remove()
            return

        try:
            db.session.rollback()
            db.session.execute(text("RESET ROLE"))
            db.session.execute(text("RESET search_path"))
        except Exception:
            db.session().invalidate()
            raise
        finally:
            db.session.remove()

    from app.modules.auth import auth_bp
    from app.modules.feedback import feedback_bp
    from app.modules.main import main_bp

    login_manager.login_view = "auth.login"
    login_manager.login_message = "Войдите, чтобы получить доступ к этой странице."
    login_manager.login_message_category = "error"

    from app.modules.settings.constants import (
        ADMIN_GROUP_ID,
        EDITOR_GROUP_ID,
        MANAGER_GROUP_ID,
    )
    from app.modules.auth.models import User

    app.register_blueprint(auth_bp)
    app.register_blueprint(feedback_bp)
    app.register_blueprint(main_bp)

    # Админка — хост: подключает расширения и их модели по реестру.
    for extension in ADMIN_EXTENSIONS:
        for model_module in extension.models:
            importlib.import_module(model_module)
        app.register_blueprint(extension.blueprint)

    @login_manager.user_loader
    def load_user(user_id: str) -> User | None:
        """Загружает пользователя для Flask-Login; `user_id: str`; возвращает `User | None`."""
        return db.session.get(User, int(user_id))

    @app.context_processor
    def inject_admin_group_id() -> dict[str, int]:
        """Передаёт ID админской, менеджерской и редакторской групп; аргументы нет; возвращает `dict[str, int]`."""
        return {
            "ADMIN_GROUP_ID": ADMIN_GROUP_ID,
            "EDITOR_GROUP_ID": EDITOR_GROUP_ID,
            "MANAGER_GROUP_ID": MANAGER_GROUP_ID,
        }

    @app.context_processor
    def inject_user_role() -> dict:
        """Передаёт флаги `is_admin`/`is_manager`/`is_editor`; аргументы нет; возвращает `dict`."""
        from flask_login import current_user

        is_admin = False
        is_editor = False
        is_manager = False
        if current_user.is_authenticated:
            is_admin = current_user.group_id == ADMIN_GROUP_ID
            is_editor = current_user.group_id == EDITOR_GROUP_ID
            is_manager = current_user.group_id == MANAGER_GROUP_ID
        return {
            "is_admin": is_admin,
            "is_editor": is_editor,
            "is_manager": is_manager,
        }

    @app.context_processor
    def inject_admin_menu() -> dict:
        """Передаёт админ-меню в шаблоны; аргументы нет; возвращает `dict`."""
        return {"admin_menu": get_admin_menu()}

    @app.context_processor
    def inject_impersonator() -> dict[str, User | None]:
        """Передаёт администратора impersonation; аргументы нет; возвращает `dict[str, User | None]`."""
        impersonator_id: int | None = session.get("impersonator_id")
        if impersonator_id is None:
            return {"impersonator": None}
        return {"impersonator": db.session.get(User, int(impersonator_id))}

    from app.modules.main.routes import register_routes

    register_routes(app)

    from app.modules.breadcrumbs.utils import build_breadcrumbs
    from app.modules.catalog.pricing import get_exchange_rate, rub_to_usd, usd_to_rub
    from app.modules.settings.services import get_setting

    @app.context_processor
    def inject_breadcrumbs() -> dict:
        """Передаёт хлебные крошки в шаблоны; аргументы нет; возвращает `dict`."""
        return {"breadcrumbs": build_breadcrumbs()}

    @app.context_processor
    def inject_exchange_rate() -> dict:
        """Передаёт курс доллара и конвертеры USD/RUB; аргументы нет; возвращает `dict`."""
        return {
            "exchange_rate": get_exchange_rate(),
            "usd_to_rub": usd_to_rub,
            "rub_to_usd": rub_to_usd,
        }

    _seed_content_if_ready(app)

    return app
