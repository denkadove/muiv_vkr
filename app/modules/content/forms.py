"""Формы расширения «Контент»."""

from flask_wtf import FlaskForm
from wtforms import BooleanField, SelectField, StringField, SubmitField, TextAreaField
from wtforms.validators import DataRequired, Length, Optional


class ContentMaterialForm(FlaskForm):
    """Создание/редактирование материала."""

    title = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    slug = StringField("Slug", validators=[Optional(), Length(max=255, message="Не более 255 символов.")])
    body = TextAreaField("Текст", validators=[Optional()])
    author = StringField("Автор", validators=[Optional(), Length(max=255, message="Не более 255 символов.")])
    category_id = SelectField("Категория", coerce=int, validators=[Optional()])
    active = BooleanField("Активен", default=True)
    submit = SubmitField("Сохранить")


class ContentCategoryForm(FlaskForm):
    """Создание/редактирование категории контента."""

    name = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    # Родительская категория из существующих; 0 — «Без родителя»; choices заполняется в маршруте.
    parent_id = SelectField("Родительская категория", coerce=int, choices=[], validators=[Optional()], default=0)
    active = BooleanField("Активна", default=True)
    submit = SubmitField("Сохранить")
