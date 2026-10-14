"""Письма по SMTP (app/core/email.py): заголовки, без которых mail.ru прячет письма в спам."""
from app.core import email as email_module
from app.core.config import settings


class FakeSMTP:
    sent = []

    def __init__(self, host, port, timeout):
        self.host = host

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        FakeSMTP.sent.append(msg)


async def test_smtp_message_has_date_message_id_and_sender(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "smtp.example.ru")
    monkeypatch.setattr(settings, "mail_from", "axiom-mvp@mail.ru")
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent.clear()

    assert await email_module.send_email("pupil@school.ru", "Тема", "Текст") is True
    msg = FakeSMTP.sent[0]
    assert msg["From"] == "axiom-mvp@mail.ru" and msg["To"] == "pupil@school.ru"
    assert msg["Date"] and msg["Message-ID"].endswith("@mail.ru>")


async def test_without_smtp_host_nothing_is_sent(monkeypatch):
    monkeypatch.setattr(settings, "smtp_host", "")
    monkeypatch.setattr(email_module.smtplib, "SMTP", FakeSMTP)
    FakeSMTP.sent.clear()
    assert await email_module.send_email("pupil@school.ru", "Тема", "Текст") is False
    assert FakeSMTP.sent == []
