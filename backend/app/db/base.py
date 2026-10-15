"""Декларативная база SQLAlchemy."""

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    """Общий базовый класс всех ORM-моделей; его metadata использует Alembic."""
