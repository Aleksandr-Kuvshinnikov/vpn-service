"""Письма сервиса: шаблоны лежат в `templates/`, подстановка через `string.Template`.

HTML-версия верстается таблицами с inline-стилями (так её читают Gmail, Яндекс, Mail.ru и телефоны),
без внешних стилей, шрифтов, скриптов и без отслеживания. Текстовая версия обязательна: она нужна
простым клиентам и спам-фильтрам. Все подставляемые значения экранируются для HTML.
"""

from dataclasses import dataclass
from html import escape
from pathlib import Path
from string import Template

TEMPLATES_DIR = Path(__file__).parent / "templates"

# Логотип берётся с сайта: белый знак на прозрачном фоне, 2x от размера в письме (56x50).
LOGO_URL = "https://makefuture.space/email-logo.png"


@dataclass(frozen=True)
class Letter:
    """Готовое письмо: тема, текстовая и HTML-версии."""

    subject: str
    text: str
    html: str


def _template(name: str) -> Template:
    return Template((TEMPLATES_DIR / name).read_text(encoding="utf-8"))


def minutes_phrase(minutes: int) -> str:
    """Срок действия словами: «10 минут», «1 минуту», «2 минуты»."""
    last, last2 = minutes % 10, minutes % 100
    if last == 1 and last2 != 11:
        word = "минуту"
    elif 2 <= last <= 4 and not 12 <= last2 <= 14:
        word = "минуты"
    else:
        word = "минут"
    return f"{minutes} {word}"


def render_login_code(code: str, ttl_minutes: int = 10, logo_url: str = LOGO_URL) -> Letter:
    """Собирает письмо с кодом входа.

    Код стоит в теме: так он виден прямо в уведомлении на телефоне. Прехедер (скрытая первая
    строка, которую почта показывает в списке писем) — срок действия.

    Args:
        code: Одноразовый код.
        ttl_minutes: Срок действия кода в минутах.
        logo_url: Адрес картинки логотипа (в тестах и превью подменяется).

    Returns:
        Письмо с темой и двумя версиями тела.
    """
    subject = f"{code} — код для входа в Climb"
    phrase = minutes_phrase(ttl_minutes)
    preheader = f"Действует {phrase}"
    text = _template("login_code.txt").substitute(code=code, minutes=phrase)
    html = _template("login_code.html").substitute(
        subject=escape(subject),
        preheader=escape(preheader),
        logo_url=escape(logo_url, quote=True),
        code=escape(code),
        minutes=escape(phrase),
    )
    return Letter(subject=subject, text=text, html=html)
