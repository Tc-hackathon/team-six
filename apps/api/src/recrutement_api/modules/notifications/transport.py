"""Transport SMTP / Mailpit découplé via Protocol (mockable en CI, réel en local/prod)."""

import asyncio
import smtplib
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from typing import Protocol

from recrutement_api.core.config import Settings, get_settings
from recrutement_api.modules.notifications.templates import sanitize_header


class EmailTransport(Protocol):
    """Contrat d'envoi SMTP (implémenté par `SmtpEmailTransport` et mocké dans `pytest`)."""

    def send_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> None: ...


class SmtpEmailTransport:
    """Client SMTP standard (stdlib `smtplib`) compatible Mailpit local et SMTP TLS/SSL prod."""

    def __init__(self, settings: Settings | None = None) -> None:
        self._settings = settings

    def _resolve_settings(self) -> Settings:
        return self._settings or get_settings()

    def build_message(
        self,
        *,
        recipient_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> EmailMessage:
        cfg = self._resolve_settings()
        safe_recipient = sanitize_header(recipient_email, max_length=320)
        safe_subject = sanitize_header(subject, max_length=255)
        safe_from_email = sanitize_header(cfg.smtp_from_email, max_length=320)
        safe_from_name = sanitize_header(cfg.smtp_from_name, max_length=120)

        msg = EmailMessage()
        msg["From"] = formataddr((safe_from_name, safe_from_email))
        msg["To"] = safe_recipient
        msg["Subject"] = safe_subject
        msg["Date"] = formatdate(localtime=False)
        msg["Message-ID"] = make_msgid(domain="doxa.local")
        msg.set_content(body_text, subtype="plain", charset="utf-8")
        msg.add_alternative(body_html, subtype="html", charset="utf-8")
        return msg

    def send_email(
        self,
        *,
        recipient_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> None:
        cfg = self._resolve_settings()
        message = self.build_message(
            recipient_email=recipient_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
        )

        if cfg.smtp_use_ssl:
            with smtplib.SMTP_SSL(
                host=cfg.smtp_host,
                port=cfg.smtp_port,
                timeout=cfg.smtp_timeout_seconds,
            ) as client:
                if cfg.smtp_user:
                    client.login(cfg.smtp_user, cfg.smtp_password)
                client.send_message(message)
            return

        with smtplib.SMTP(
            host=cfg.smtp_host,
            port=cfg.smtp_port,
            timeout=cfg.smtp_timeout_seconds,
        ) as client:
            if cfg.smtp_use_tls:
                client.ehlo()
                client.starttls()
                client.ehlo()
            if cfg.smtp_user:
                client.login(cfg.smtp_user, cfg.smtp_password)
            client.send_message(message)

    async def send_email_async(
        self,
        *,
        recipient_email: str,
        subject: str,
        body_text: str,
        body_html: str,
    ) -> None:
        """Exécute l'envoi SMTP dans un thread dédié sans bloquer la boucle asyncio."""
        await asyncio.to_thread(
            self.send_email,
            recipient_email=recipient_email,
            subject=subject,
            body_text=body_text,
            body_html=body_html,
        )


_DEFAULT_EMAIL_TRANSPORT = SmtpEmailTransport()


def get_email_transport() -> EmailTransport:
    """Retourne le transport SMTP par défaut (surchargeable en test)."""
    return _DEFAULT_EMAIL_TRANSPORT
