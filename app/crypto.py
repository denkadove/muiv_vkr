
from __future__ import annotations

import os

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy.engine import Dialect
from sqlalchemy.types import Text, TypeDecorator


def _fernet() -> Fernet:
    key = os.environ.get("MARKETPLACE_FERNET_KEY")
    if not key:
        raise RuntimeError("MARKETPLACE_FERNET_KEY обязателен")

    try:
        return Fernet(key.strip().encode("ascii"))
    except (ValueError, UnicodeEncodeError) as error:
        raise RuntimeError("MARKETPLACE_FERNET_KEY неверный формат") from error


class EncryptedText(TypeDecorator):

    impl = Text
    cache_ok = True

    def process_bind_param(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None or value == "":
            return value
        return _fernet().encrypt(value.encode("utf-8")).decode("ascii")

    def process_result_value(self, value: str | None, dialect: Dialect) -> str | None:
        if value is None or value == "":
            return value

        try:
            return _fernet().decrypt(value.encode("ascii")).decode("utf-8")
        except (InvalidToken, UnicodeEncodeError, UnicodeDecodeError) as error:
            raise RuntimeError(
                "Невозможно расшифровать сохраненный ключ API; проверьте MARKETPLACE_FERNET_KEY и запустите миграцию."
            ) from error
