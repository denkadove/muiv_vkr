"""Формы настроек приложения."""

from flask_wtf import FlaskForm
from wtforms import StringField, SubmitField, FloatField
from wtforms.validators import URL, Optional, NumberRange, DataRequired


class SettingsForm(FlaskForm):
    """Настройки приложения."""

    feed_url = StringField("URL фида примитивов", validators=[Optional(), URL(message="Введите корректный URL.")])
    dollar_exchange_rate = FloatField("Курс доллара", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")])
    info_category = StringField("Категория информационных страниц", validators=[Optional()])
    changelog_category = StringField("Категория истории изменений", validators=[Optional()])
    default_category_name = StringField("Категория товара по умолчанию", validators=[Optional()])
    submit = SubmitField("Сохранить")


class ExchangeRateForm(FlaskForm):
    """Форма изменения курса доллара (доступна менеджерам)."""

    dollar_exchange_rate = FloatField(
        "Курс доллара",
        validators=[DataRequired(message="Поле обязательно для заполнения."), NumberRange(min=0, message="Значение не может быть отрицательным.")],
    )
    submit = SubmitField("Сохранить")
