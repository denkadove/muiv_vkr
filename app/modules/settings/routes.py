"""Маршруты настроек приложения (только для администратора)."""

from flask import flash, redirect, render_template, url_for

from app.constants import (
    SETTING_CHANGELOG_CATEGORY,
    SETTING_DOLLAR_EXCHANGE_RATE,
    SETTING_DEFAULT_CATEGORY_NAME,
    SETTING_FEED_URL,
    SETTING_INFO_CATEGORY,
)
from app.modules.auth.decorators import admin_required, manager_required
from app.modules.settings.constants import ADMIN_GROUP_ID
from app.modules.settings import settings_bp
from app.modules.settings.forms import SettingsForm
from app.modules.settings.services import (
    get_float_setting,
    get_setting,
    set_setting,
)


@settings_bp.route("/", methods=["GET", "POST"])
@manager_required
def settings_edit():
    """Редактирует настройки; аргументы нет; возвращает `Response | str`."""
    form = SettingsForm()
    if form.validate_on_submit():
        from flask_login import current_user

        if current_user.group_id == ADMIN_GROUP_ID:
            set_setting(SETTING_FEED_URL, form.feed_url.data)
        set_setting(SETTING_DOLLAR_EXCHANGE_RATE, form.dollar_exchange_rate.data)
        set_setting(SETTING_INFO_CATEGORY, form.info_category.data)
        set_setting(SETTING_CHANGELOG_CATEGORY, form.changelog_category.data)
        set_setting(SETTING_DEFAULT_CATEGORY_NAME, form.default_category_name.data)
        flash("Настройки сохранены.", "success")
        return redirect(url_for("settings.settings_edit"))
    form.feed_url.data = get_setting(SETTING_FEED_URL)
    form.dollar_exchange_rate.data = get_float_setting(SETTING_DOLLAR_EXCHANGE_RATE)
    form.info_category.data = get_setting(SETTING_INFO_CATEGORY)
    form.changelog_category.data = get_setting(SETTING_CHANGELOG_CATEGORY)
    form.default_category_name.data = get_setting(SETTING_DEFAULT_CATEGORY_NAME)
    return render_template("settings_form.html", form=form)



