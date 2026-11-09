"""Письмо с кодом входа: сборка, тема, текстовая и HTML-версии, экранирование, отправители."""

import json
import re
from email import message_from_bytes, policy
from html.parser import HTMLParser

import httpx
import pytest

from app.integrations.email.letters import LOGO_URL, minutes_phrase, render_login_code
from app.integrations.email.postbox import PostboxEmailSender
from app.integrations.email.smtp import SmtpEmailSender
from app.integrations.email.unisender import UnisenderGoEmailSender

CODE = "417203"


def test_subject_has_the_code_for_phone_notifications():
    letter = render_login_code(CODE)

    assert letter.subject == "417203 — код для входа в Climb"


def test_text_version_has_code_ttl_and_ignore_note():
    letter = render_login_code(CODE)

    assert CODE in letter.text
    assert "Действует 10 минут" in letter.text
    assert "просто проигнорируйте письмо" in letter.text
    assert "<" not in letter.text and "$" not in letter.text


def test_html_has_code_preheader_texts_and_logo():
    html = render_login_code(CODE).html

    assert html.count(CODE) >= 2  # в <title> и в плашке
    assert "Код для входа" in html
    assert "Действует 10 минут" in html
    assert "Если вы не запрашивали код — просто проигнорируйте письмо" in html
    assert "Climb · makefuture.space" in html
    assert f'src="{LOGO_URL}"' in html and 'alt="Climb"' in html
    # Прехедер — самый первый текст в теле и скрыт.
    body = html.split("<body", 1)[1]
    first_div = body.split("<div", 1)[1].split("</div>", 1)[0]
    assert "display:none" in first_div and "Действует 10 минут" in first_div


def test_html_is_email_safe():
    html = render_login_code(CODE).html

    assert "<script" not in html.lower()
    assert "<link" not in html.lower() and "@import" not in html and "<style" not in html.lower()
    assert "@font-face" not in html and "fonts.googleapis" not in html
    # Единственная ссылка на внешний ресурс — логотип, никаких переходов и пикселей.
    assert re.findall(r"https?://[^\s\"'<>]+", html) == [LOGO_URL]
    assert "<a " not in html.lower()
    assert re.search(r'width="480"[^>]*max-width:480px', html)


def test_html_is_well_formed_table_layout():
    class Counter(HTMLParser):
        def __init__(self):
            super().__init__()
            self.stack: list[str] = []
            self.errors: list[str] = []

        def handle_starttag(self, tag, attrs):
            if tag not in {"meta", "img", "br", "link"}:
                self.stack.append(tag)

        def handle_endtag(self, tag):
            if not self.stack or self.stack.pop() != tag:
                self.errors.append(tag)

    parser = Counter()
    parser.feed(render_login_code(CODE).html)

    assert parser.errors == [] and parser.stack == []


def test_values_are_html_escaped():
    letter = render_login_code('<b>1&2"</b>', logo_url='https://x.test/a.png"><script>alert(1)')

    assert "<b>" not in letter.html and "<script>" not in letter.html
    assert "&lt;b&gt;1&amp;2&quot;&lt;/b&gt;" in letter.html
    assert "https://x.test/a.png&quot;&gt;&lt;script&gt;" in letter.html


@pytest.mark.parametrize(
    ("minutes", "expected"),
    [
        (1, "1 минуту"),
        (2, "2 минуты"),
        (5, "5 минут"),
        (10, "10 минут"),
        (11, "11 минут"),
        (21, "21 минуту"),
        (22, "22 минуты"),
        (12, "12 минут"),
    ],
)
def test_minutes_phrase(minutes, expected):
    assert minutes_phrase(minutes) == expected


# --- отправители передают обе версии ---


async def test_postbox_sends_text_and_html():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"MessageId": "m"})

    sender = PostboxEmailSender(
        "id",
        "secret",
        "no-reply@makefuture.space",
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    letter = render_login_code(CODE)
    await sender.send("a@example.com", letter.subject, letter.text, html=letter.html)

    body = json.loads(seen[0].content)["Content"]["Simple"]
    assert body["Subject"]["Data"] == letter.subject
    assert body["Body"]["Text"]["Data"] == letter.text
    assert body["Body"]["Html"] == {"Data": letter.html, "Charset": "UTF-8"}


async def test_unisender_sends_text_html_and_no_tracking():
    seen: list[httpx.Request] = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json={"status": "success", "job_id": "j"})

    sender = UnisenderGoEmailSender(
        "key",
        "no-reply@makefuture.space",
        client=httpx.AsyncClient(transport=httpx.MockTransport(handler)),
    )
    letter = render_login_code(CODE)
    await sender.send("a@example.com", letter.subject, letter.text, html=letter.html)

    message = json.loads(seen[0].content)["message"]
    assert message["body"] == {"plaintext": letter.text, "html": letter.html}
    assert message["track_links"] == 0 and message["track_read"] == 0


async def test_smtp_builds_multipart_alternative(monkeypatch):
    captured = []
    sender = SmtpEmailSender("smtp.test", 587, "u", "p", "no-reply@makefuture.space", "starttls")
    monkeypatch.setattr(sender, "_send_sync", captured.append)
    letter = render_login_code(CODE)

    await sender.send("a@example.com", letter.subject, letter.text, html=letter.html)

    parsed = message_from_bytes(captured[0].as_bytes(), policy=policy.default)
    assert parsed.get_content_type() == "multipart/alternative"
    types = [part.get_content_type() for part in parsed.iter_parts()]
    assert types == ["text/plain", "text/html"]
    assert CODE in parsed.get_body(("plain",)).get_content()
    assert CODE in parsed.get_body(("html",)).get_content()
