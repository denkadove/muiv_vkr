"""Расширение «Контент»: управление материалами и категориями контента (только админ)."""

from flask import Blueprint

content_bp = Blueprint(
    "content", __name__, template_folder="templates", url_prefix="/admin/content"
)

from app.modules.content import routes  # noqa: E402, F401
