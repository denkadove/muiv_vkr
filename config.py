"""Конфигурация приложения."""

import os

from app.constants import APP_NAME as DEFAULT_APP_NAME


def _required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise RuntimeError(f"{name} должен быть импортирован при запуске")

    lowered = value.lower()
    if value in {"...", "secret", "password", "muiv"}:
        raise RuntimeError(f"{name} содержит значение")
    if "change_me" in lowered or "muiv:muiv" in lowered:
        raise RuntimeError(f"{name} содержит значение")
    return value


class Config:
    """Параметры приложения (подключается через from_object)."""

    # Название, отображается в шапке и заголовке страниц
    APP_NAME = DEFAULT_APP_NAME
    SQLALCHEMY_DATABASE_URI = _required_env("SQLALCHEMY_DATABASE_URI")
    SECRET_KEY = _required_env("SECRET_KEY")

    # Настройки почты (для восстановления пароля)
    MAIL_SERVER = os.environ.get("MAIL_SERVER", "localhost")
    MAIL_PORT = int(os.environ.get("MAIL_PORT", "1025"))
    MAIL_USERNAME = os.environ.get("MAIL_USERNAME")
    MAIL_PASSWORD = os.environ.get("MAIL_PASSWORD")
    MAIL_DEFAULT_SENDER = os.environ.get("MAIL_DEFAULT_SENDER", "noreply@example.com")
    MAIL_USE_TLS = os.environ.get("MAIL_USE_TLS", "false").lower() == "true"
    MAIL_USE_SSL = os.environ.get("MAIL_USE_SSL", "false").lower() == "true"

    # Константы перенесены в app/modules/settings/constants.py