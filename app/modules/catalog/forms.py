"""Формы каталога."""

from flask_wtf import FlaskForm

from app.extensions import db
from wtforms import BooleanField, DecimalField, FloatField, HiddenField, IntegerField, StringField, SubmitField, TextAreaField, SelectField, FieldList, FormField
from wtforms.validators import DataRequired, Length, NumberRange, Optional, URL, ValidationError
from flask_wtf.file import FileField, MultipleFileField


class MarketplaceStatusForm(FlaskForm):
    """Строка статуса размещения на маркетплейсе."""

    marketplace_id = HiddenField()
    external_offer_id = StringField("Offer ID", validators=[Length(max=255, message="Не более 255 символов.")])
    wb_chrt_id = IntegerField("chrtId WB", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    status = SelectField("Статус", choices=[
        ("v", "Размещён"),
        ("o", "На модерации"),
        ("x", "Не размещён"),
        ("N", "Снят"),
        ("p", "В плане"),  # только отображение и фильтрация, на расчёты не влияет
    ], default="x")


class PrimitiveLineForm(FlaskForm):
    """Строка состава товара: примитив + количество."""

    primitive_id = StringField("Примитив", validators=[DataRequired(message="Поле обязательно для заполнения.")])
    quantity = IntegerField("Кол-во", validators=[DataRequired(message="Поле обязательно для заполнения."), NumberRange(min=1, message="Значение должно быть не меньше 1.")], default=1)

    def validate_primitive_id(self, field):
        """Проверяет и нормализует примитив; `field`; возвращает `None`; ошибка -> `ValidationError`."""
        value = (field.data or "").strip()
        if not value:
            raise ValidationError("Выберите примитив из списка.")
        from app.modules.catalog.models import Primitive
        # Поддержка формата "sku — name" или просто sku/name/id
        pid = None
        if value.isdigit():
            pid = int(value)
            prim = db.session.get(Primitive, pid)
        else:
            sku_part = value.split("—")[0].strip() if "—" in value else value
            prim = Primitive.query.filter(
                (Primitive.sku == sku_part) | (Primitive.name == value)
            ).first()
            if prim is None:
                # поиск по частичному совпадению названия
                prim = Primitive.query.filter(Primitive.name.ilike(f"%{value}%")).first()
        if prim is None:
            raise ValidationError("Примитив не найден.")
        # Сохраняем id в data для сервиса
        field.data = str(prim.id)


class ProductForm(FlaskForm):
    """Создание и редактирование товара."""

    name = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    sku = StringField("Артикул (SKU)", validators=[Length(max=255, message="Не более 255 символов.")])
    barcode = StringField("Штрихкод", validators=[Length(max=32, message="Не более 32 символов.")])
    # Цены продажи по маркетплейсам; пустое значение допускается, сервис превращает в 0.
    price_ozon = DecimalField("Цена на Озон, $", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2, default=0)
    price_yandex = DecimalField("Цена на Яндекс, $", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2, default=0)
    price_wb = DecimalField("Цена на ВБ, $", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2, default=0)
    # Категория Яндекс Маркета; пустое значение допускается.
    yandex_category_id = IntegerField("ID категории Яндекс Маркета", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    # Категория Wildberries для комиссии kgvpMarketplace.
    wb_subject_id = IntegerField("ID подкатегории WB (subjectID)", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    wb_parent_id = IntegerField("ID родительской категории WB (parentID)", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    weight = FloatField("Вес, кг", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")])
    length = FloatField("Длина, см", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")])
    width = FloatField("Ширина, см", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")])
    height = FloatField("Высота, см", validators=[Optional(), NumberRange(min=0, message="Значение не может быть отрицательным.")])
    brand = StringField("Бренд", validators=[Length(max=255, message="Не более 255 символов.")])
    country = StringField("Страна", validators=[Length(max=255, message="Не более 255 символов.")])
    warranty = StringField("Гарантия", validators=[Length(max=255, message="Не более 255 символов.")])
    video_url = StringField("Ссылка на видео", validators=[Optional(), URL(message="Введите корректный URL."), Length(max=500, message="Не более 500 символов.")])
    certificate = FileField("Сертификат соответствия")
    images = MultipleFileField("Фото товара")
    active = BooleanField("Товар активен", default=True)
    category_id = SelectField("Категория", coerce=int)
    marketplace_statuses = FieldList(FormField(MarketplaceStatusForm))
    description = TextAreaField("Описание")
    composition = FieldList(FormField(PrimitiveLineForm), min_entries=1)
    submit = SubmitField("Сохранить")


class CategoryForm(FlaskForm):
    """Создание и редактирование категории."""

    name = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    active = BooleanField("Категория активна", default=True)
    sort_order = IntegerField("Порядок сортировки", default=0)
    processing_cost = DecimalField("Стоимость обработки, руб", validators=[NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2, default=0)
    coinvest_factor = DecimalField("Коэф. соинвеста", validators=[NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2, default=0.5)
    submit = SubmitField("Сохранить")


class PrimitiveForm(FlaskForm):
    """Создание и редактирование примитива."""

    sku = StringField("Артикул (SKU)", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    name = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    price = DecimalField("Цена, $", validators=[DataRequired(message="Поле обязательно для заполнения."), NumberRange(min=0, message="Значение не может быть отрицательным.")], places=2)
    submit = SubmitField("Сохранить")


class MarketplaceForm(FlaskForm):
    """Создание и редактирование маркетплейса."""

    name = StringField("Название", validators=[DataRequired(message="Поле обязательно для заполнения."), Length(max=255, message="Не более 255 символов.")])
    marketplace_type = SelectField("Тип магазина", choices=[
        ("Яндекс", "Яндекс"),
        ("Озон", "Озон"),
        ("WB", "WB"),
        ("ВБ", "ВБ"),
    ], validators=[DataRequired(message="Поле обязательно для заполнения.")])
    # Api-ключ необязателен для всех типов магазинов; пустая строка сохраняется как NULL.
    api_key = StringField("Api-ключ", validators=[Optional()])
    client_id = StringField("Client-Id (Ozon)", validators=[Optional(), Length(max=255, message="Не более 255 символов.")])
    # Параметры Яндекс Маркета; пустые необязательные поля остаются пустыми, обязательные поля БД заполняются дефолтами.
    yandex_campaign_id = IntegerField("ID кампании Яндекс Маркета", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    yandex_business_id = IntegerField("ID бизнеса Яндекс Маркета", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    yandex_selling_program = SelectField("Модель работы Яндекс Маркета", choices=[
        ("FBS", "FBS"),
        ("FBY", "FBY"),
        ("DBS", "DBS"),
        ("EXPRESS", "EXPRESS"),
        ("LAAS", "LAAS"),
    ], default="FBS")
    yandex_frequency = SelectField("Частота расчёта Яндекс Маркета", choices=[
        ("DAILY", "DAILY"),
        ("WEEKLY", "WEEKLY"),
        ("BIWEEKLY", "BIWEEKLY"),
        ("MONTHLY", "MONTHLY"),
    ], default="DAILY")
    yandex_payment_delay_weeks = IntegerField("Отсрочка платежа, недели", default=0, validators=[Optional(), NumberRange(min=0, max=4, message="Значение должно быть от 0 до 4.")])
    yandex_currency = StringField("Валюта Яндекс Маркета", default="RUR", validators=[Optional(), Length(max=3, message="Не более 3 символов.")])
    # Параметры Wildberries; API-ключ WB хранится в api_key.
    wb_warehouse_id = IntegerField("ID склада WB", validators=[Optional(), NumberRange(min=1, message="Значение должно быть не меньше 1.")])
    wb_selling_program = SelectField("Модель работы WB", choices=[("FBS", "FBS"), ("FBW", "FBW")], default="FBS")
    wb_currency = StringField("Валюта WB", default="RUR", validators=[Optional(), Length(max=3, message="Не более 3 символов.")])
    wb_locale = StringField("Язык WB", default="ru", validators=[Optional(), Length(max=5, message="Не более 5 символов.")])
    description = TextAreaField("Описание")
    submit = SubmitField("Сохранить")