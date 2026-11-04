"""Работа с адресами электронной почты: нормализация и маска."""

import unicodedata


def normalize_email(email: str) -> str:
    """Приводит адрес к виду, в котором он хранится и сравнивается.

    Убирает пробелы по краям, нормализует Unicode (NFKC) и переводит в нижний регистр:
    «A@Gmail.com » и «a@gmail.com» — один пользователь. Алиасы вида «a+x@gmail.com»
    не склеиваются: у разных провайдеров правила разные.

    Args:
        email: Адрес как его ввёл пользователь.

    Returns:
        Нормализованный адрес.
    """
    return unicodedata.normalize("NFKC", email).strip().lower()


def mask_email(email: str) -> str:
    """Маскирует адрес для заметки в панели: «alex@gmail.com» → «a***@gmail.com».

    Args:
        email: Адрес.

    Returns:
        Первый символ имени, три звезды и домен; без «@» — просто «***».
    """
    name, sep, domain = email.partition("@")
    if not sep or not name:
        return "***"
    return f"{name[0]}***@{domain}"
