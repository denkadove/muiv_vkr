"""Маршруты отчётов."""

import os

from flask import (
    flash,
    redirect,
    render_template,
    request,
    send_file,
    url_for,
)
from flask_login import current_user

from app.extensions import db
from app.modules.auth.decorators import manager_required
from app.modules.catalog.models import Category
from app.modules.reports import reports_bp
from app.modules.reports.forms import ReportForm
from app.modules.reports.models import Report
from app.modules.reports.registry import REPORTS
from app.modules.reports.services import REPORTS_DIR, generate_catalog_report


def _has_file(report) -> bool:
    """Проверяет наличие файла отчёта на диске; `report: Report`; возвращает `bool`."""
    return bool(report.file_path) and os.path.exists(report.file_path)


@reports_bp.route("")
@manager_required
def reports_list():
    """Список сгенерированных отчётов; отчёты без файла помечаются как удалённые."""
    page = request.args.get("page", 1, type=int)
    per_page = 20
    pagination = (
        Report.query.filter_by(active=True)
        .order_by(Report.created_at.desc())
        .paginate(page=page, per_page=per_page, error_out=False)
    )
    reports = pagination.items
    # id отчётов, у которых нет файла на диске
    missing_ids = {report.id for report in reports if not _has_file(report)}
    return render_template(
        "reports/list.html",
        reports=reports,
        pagination=pagination,
        missing_ids=missing_ids,
    )


@reports_bp.route("/create", methods=["GET", "POST"])
@manager_required
def report_create():
    """Создание отчёта."""
    form = ReportForm()
    form.report_key.choices = [(r.key, r.title) for r in REPORTS]
    form.category_id.choices = [(0, "Все категории")] + [
        (c.id, c.name) for c in Category.query.order_by(Category.name).all()
    ]
    if form.validate_on_submit():
        report_key = form.report_key.data
        category_id = form.category_id.data or None
        if category_id == 0:
            category_id = None

        report_def = next((r for r in REPORTS if r.key == report_key), None)
        if report_def is None:
            flash("Отчёт не найден.", "error")
            return redirect(url_for("reports.report_create"))

        filters = {"category_id": category_id}
        try:
            file_path = report_def.generator(filters)
        except Exception as error:
            flash(f"Ошибка генерации: {error}", "error")
            return redirect(url_for("reports.report_create"))

        # Проверяем, что отчёт не пустой; считаем строки по всем листам
        from openpyxl import load_workbook

        wb = load_workbook(file_path)
        total_rows = sum(max(ws.max_row - 1, 0) for ws in wb.worksheets)
        if total_rows <= 0:
            flash("Отчёт сгенерирован, но по выбранным фильтрам товары не найдены.", "warning")
        else:
            flash(f"Отчёт сгенерирован ({total_rows} товаров).", "success")

        report = Report(
            name=report_def.title,
            report_key=report_key,
            file_path=file_path,
            status="ready",
            filters=filters,
            user_id=current_user.id,
        )
        db.session.add(report)
        db.session.commit()

        return redirect(url_for("reports.reports_list"))

    return render_template("reports/create.html", form=form, reports=REPORTS)


@reports_bp.route("/<int:report_id>/download")
@manager_required
def report_download(report_id):
    """Скачивание файла отчёта."""
    report = db.session.get(Report, report_id)
    if report is None or not report.active or not report.file_path:
        flash("Отчёт не найден.", "error")
        return redirect(url_for("reports.reports_list"))
    if not os.path.exists(report.file_path):
        flash("Файл отчёта не найден.", "error")
        return redirect(url_for("reports.reports_list"))
    return send_file(report.file_path, as_attachment=True)


def _is_inside_reports_dir(path: str) -> bool:
    """Проверяет, что путь внутри каталога отчётов; `path: str`; возвращает `bool`."""
    reports_root = os.path.abspath(REPORTS_DIR)
    target = os.path.abspath(path)
    try:
        return os.path.commonpath([reports_root, target]) == reports_root
    except ValueError:
        return False


@reports_bp.route("/<int:report_id>/delete", methods=["POST"])
@manager_required
def report_delete(report_id):
    """Полностью удаляет отчёт и его файл с диска; `report_id: int`; возвращает `Response`; commit-first + best-effort."""
    report = db.session.get(Report, report_id)
    if report is None:
        flash("Отчёт не найден.", "error")
        return redirect(url_for("reports.reports_list"))

    file_path = report.file_path
    db.session.delete(report)
    db.session.commit()

    # Удаляем файл только после успешного commit; внутри instance/reports; ошибки не откатывают БД.
    if file_path and _is_inside_reports_dir(file_path) and os.path.exists(file_path):
        try:
            os.remove(file_path)
        except OSError:
            flash("Отчёт удалён, но файл не удалён с диска.", "warning")

    flash("Отчёт удалён.", "success")
    return redirect(url_for("reports.reports_list"))