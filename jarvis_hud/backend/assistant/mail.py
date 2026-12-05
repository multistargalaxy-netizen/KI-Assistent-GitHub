import imaplib
import smtplib
import ssl
from contextlib import contextmanager, suppress
from email import policy
from email.headerregistry import Address
from email.message import EmailMessage
from email.parser import BytesParser
from email.utils import formatdate, make_msgid


def address(value):
    if not value or any(char.isspace() for char in value):
        raise ValueError("Gültige E-Mail-Adresse erforderlich.")
    parsed = Address(addr_spec=value)
    if not parsed.username or not parsed.domain:
        raise ValueError("Gültige E-Mail-Adresse erforderlich.")
    return parsed.addr_spec


class MailClient:
    def __init__(self, config):
        self.config = config

    def identity(self):
        return address(self.config.get("JARVIS_MAIL_FROM") or self.config.get("JARVIS_MAIL_USER", ""))

    def credentials(self, protocol):
        user = self.config.get(f"JARVIS_{protocol}_USER") or self.config.get("JARVIS_MAIL_USER")
        secret = self.config.get(f"JARVIS_{protocol}_PASSWORD") or self.config.get("JARVIS_MAIL_PASSWORD")
        host = self.config.get(f"JARVIS_{protocol}_HOST")
        if not host or not user or not secret:
            raise ValueError(f"{protocol} ist nicht vollständig in der JARVIS-.env konfiguriert.")
        return host, user, secret

    @contextmanager
    def mailbox(self):
        host, user, secret = self.credentials("IMAP")
        port = int(self.config.get("JARVIS_IMAP_PORT", "993"))
        client = imaplib.IMAP4_SSL(host, port, ssl_context=ssl.create_default_context(), timeout=12)
        try:
            client.login(user, secret)
            result, _ = client.select("INBOX", readonly=True)
            if result != "OK":
                raise RuntimeError("IMAP-Posteingang nicht verfügbar.")
            yield client
        finally:
            with suppress(imaplib.IMAP4.error, OSError):
                client.logout()

    def fetch(self, client, uid, section):
        result, parts = client.uid("FETCH", uid, section)
        if result == "OK":
            for part in parts:
                if isinstance(part, tuple):
                    return BytesParser(policy=policy.default).parsebytes(part[1])
        raise ValueError("Die Nachricht konnte nicht gelesen werden.")

    def summary(self, message):
        return {"absender": str(message.get("From", ""))[:350], "betreff": str(message.get("Subject", ""))[:350],
                "datum": str(message.get("Date", ""))[:100]}

    def inbox(self):
        with self.mailbox() as client:
            result, parts = client.uid("SEARCH", None, "ALL")
            if result != "OK":
                raise RuntimeError("IMAP-Suche fehlgeschlagen.")
            uids = (parts[0] or b"").split()[-8:]
            return [{"uid": uid.decode("ascii"), **self.summary(self.fetch(client, uid.decode("ascii"),
                     "(BODY.PEEK[HEADER.FIELDS (FROM SUBJECT DATE)])"))} for uid in reversed(uids)]

    def read(self, uid):
        with self.mailbox() as client:
            message = self.fetch(client, uid, "(BODY.PEEK[]<0.65536>)")
        part = message.get_body(preferencelist=("plain", "html"))
        content = str(part.get_content()) if part else ""
        if part and part.get_content_type() == "text/html":
            from bs4 import BeautifulSoup
            doc = BeautifulSoup(content, "html.parser")
            for node in doc.find_all(["script", "style", "noscript"]):
                node.decompose()
            content = doc.get_text(" ", strip=True)
        return {"uid": uid, **self.summary(message), "text": content.strip()[:5000]}

    def send(self, draft):
        host, user, secret = self.credentials("SMTP")
        sender = self.identity()
        tls = self.config.get("JARVIS_SMTP_TLS", "ssl").lower()
        ctx = ssl.create_default_context()
        if tls == "ssl":
            client = smtplib.SMTP_SSL(host, int(self.config.get("JARVIS_SMTP_PORT", "465")),
                                     timeout=12, context=ctx)
        elif tls == "starttls":
            client = smtplib.SMTP(host, int(self.config.get("JARVIS_SMTP_PORT", "587")), timeout=12)
        else:
            raise ValueError("JARVIS_SMTP_TLS muss ssl oder starttls sein.")
        try:
            if tls == "starttls":
                client.starttls(context=ctx)
            client.login(user, secret)
            message = EmailMessage()
            message["From"] = sender
            message["To"] = ", ".join(draft["recipients"])
            message["Subject"] = draft["subject"]
            message["Date"] = formatdate(localtime=True)
            message["Message-ID"] = make_msgid(domain=sender.split("@", 1)[1])
            message.set_content(draft["body"])
            rejected = client.send_message(message)
            return sorted(rejected)
        finally:
            with suppress(smtplib.SMTPException, OSError):
                client.quit()
            client.close()
