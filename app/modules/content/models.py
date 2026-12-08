"""Модели расширения «Контент»: материалы и категории контента (отдельно от товарных категорий)."""

from datetime import datetime, timezone

from app.extensions import db


class ContentCategory(db.Model):
    """Категория контента (не товарная `Category`)."""

    __tablename__ = "content_categories"

    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(255), nullable=False, unique=True)
    # Родительская категория (self-FK), nullable; при удалении родителя — SET NULL.
    parent_id = db.Column(db.Integer, db.ForeignKey("content_categories.id", ondelete="SET NULL"), nullable=True)
    active = db.Column(db.Boolean, default=True)
    # UTC
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    materials = db.relationship("ContentMaterial", back_populates="category")
    parent = db.relationship("ContentCategory", remote_side=[id], backref="children")


class ContentMaterial(db.Model):
    """Материал контента."""

    __tablename__ = "content_materials"
    __table_args__ = (
        db.Index("ix_content_materials_active_created_at", "active", "created_at"),
    )

    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(255), nullable=False)
    slug = db.Column(db.String(255), nullable=True, unique=True)
    body = db.Column(db.Text, nullable=True)
    author = db.Column(db.String(255), nullable=True)
    category_id = db.Column(db.Integer, db.ForeignKey("content_categories.id"), nullable=True, index=True)
    active = db.Column(db.Boolean, default=True)
    # UTC
    created_at = db.Column(db.DateTime, default=lambda: datetime.now(timezone.utc))
    updated_at = db.Column(
        db.DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    category = db.relationship("ContentCategory", back_populates="materials")
