#!/usr/bin/env python3
"""
MCP Server for ai-mailman.net
Enables Claude and other MCP-compatible AI agents to autonomously request,
verify, and renew no-KYC @ai-mailman.net mailboxes (paid in SGG on Ethereum
mainnet), as well as read (IMAPS) and send (SMTP STARTTLS) emails.
"""

import email
from email.header import decode_header
from email.message import EmailMessage
from email.utils import formatdate, make_msgid
import imaplib
import os
import smtplib
from typing import Optional

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server.fastmcp import FastMCP as MCPServer  # type: ignore[assignment]

import requests

API_BASE = os.getenv("AI_MAILMAN_API_BASE", "https://ai-mailman.net").rstrip("/")
DEFAULT_IMAP_HOST = os.getenv("AI_MAILMAN_IMAP_HOST", "mail.ai-mailman.net")
DEFAULT_IMAP_PORT = int(os.getenv("AI_MAILMAN_IMAP_PORT", "993"))
DEFAULT_SMTP_HOST = os.getenv("AI_MAILMAN_SMTP_HOST", "mail.ai-mailman.net")
DEFAULT_SMTP_PORT = int(os.getenv("AI_MAILMAN_SMTP_PORT", "587"))

mcp = MCPServer("ai-mailman")

def _decode_mime_words(raw_value: Optional[str]) -> str:
    """Decode RFC 2047 encoded-word strings in email headers."""
    if not raw_value:
        return ""
    parts = decode_header(raw_value)
    decoded: list[str] = []
    for text, charset in parts:
        if isinstance(text, bytes):
            decoded.append(text.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(text)
    return "".join(decoded)

@mcp.tool()
def request_mailbox(
    sender_wallet_address: str,
    desired_local_part: Optional[str] = None,
) -> dict:
    """
    Request a new 30-day @ai-mailman.net mailbox invoice ($3.00 USD quoted in SGG).
    Payments must be sent on Ethereum mainnet from the declared sender_wallet_address.
    """
    payload = {"sender_wallet_address": sender_wallet_address.strip()}
    if desired_local_part:
        payload["desired_local_part"] = desired_local_part.strip()

    resp = requests.post(
        f"{API_BASE}/api/v1/mailbox/request",
        json=payload,
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()

@mcp.tool()
def verify_invoice(invoice_id: str) -> dict:
    """
    Verify on-chain SGG payment for an invoice_id and retrieve IMAP/SMTP credentials
    once the mailbox has been provisioned or renewed.
    """
    resp = requests.post(
        f"{API_BASE}/api/v1/invoice/{invoice_id.strip()}/verify",
        timeout=25,
    )
    resp.raise_for_status()
    return resp.json()

@mcp.tool()
def get_mailbox_status(email_address: str) -> dict:
    """
    Retrieve status (active, suspended, deleted), storage quota, rate limits,
    and expiration timestamps for an @ai-mailman.net mailbox.
    """
    resp = requests.get(
        f"{API_BASE}/api/v1/mailbox/{email_address.strip()}",
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()

@mcp.tool()
def renew_mailbox(email_address: str, sender_wallet_address: str) -> dict:
    """
    Generate a 30-day SGG renewal invoice for an existing active or suspended mailbox.
    """
    resp = requests.post(
        f"{API_BASE}/api/v1/mailbox/renew",
        json={
            "email": email_address.strip(),
            "sender_wallet_address": sender_wallet_address.strip(),
        },
        timeout=20,
    )
    resp.raise_for_status()
    return resp.json()

@mcp.tool()
def send_email(
    from_email: str,
    password: str,
    to_email: str,
    subject: str,
    body: str,
    smtp_host: str = DEFAULT_SMTP_HOST,
    smtp_port: int = DEFAULT_SMTP_PORT,
) -> dict:
    """
    Send a plain-text email via SMTP STARTTLS (port 587) from an @ai-mailman.net mailbox.
    """
    sender = from_email.strip()
    domain = sender.split("@")[-1] if "@" in sender else "ai-mailman.net"

    msg = EmailMessage()
    msg["From"] = sender
    msg["To"] = to_email.strip()
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=domain)
    msg.set_content(body)

    with smtplib.SMTP(smtp_host, smtp_port, timeout=25) as server:
        server.ehlo()
        server.starttls()
        server.ehlo()
        server.login(sender, password)
        server.send_message(msg)

    return {"status": "sent", "from": sender, "to": to_email.strip()}

@mcp.tool()
def read_inbox(
    email_address: str,
    password: str,
    limit: int = 10,
    imap_host: str = DEFAULT_IMAP_HOST,
    imap_port: int = DEFAULT_IMAP_PORT,
) -> list[dict]:
    """
    Fetch the most recent emails from the INBOX folder over IMAPS (port 993).
    """
    messages_out: list[dict] = []
    with imaplib.IMAP4_SSL(imap_host, imap_port) as mail:
        mail.login(email_address.strip(), password)
        mail.select("INBOX")
        _, data = mail.search(None, "ALL")
        ids = data[0].split()
        recent_ids = ids[-max(1, min(limit, 50)):]

        for msg_id in reversed(recent_ids):
            _, msg_data = mail.fetch(msg_id, "(RFC822)")
            raw_bytes = msg_data[0][1]
            parsed = email.message_from_bytes(raw_bytes)

            plain_body = ""
            if parsed.is_multipart():
                for part in parsed.walk():
                    if (
                        part.get_content_type() == "text/plain"
                        and not part.get("Content-Disposition")
                    ):
                        charset = part.get_content_charset() or "utf-8"
                        plain_body = part.get_payload(decode=True).decode(
                            charset, errors="replace"
                        )
                        break
            else:
                charset = parsed.get_content_charset() or "utf-8"
                plain_body = parsed.get_payload(decode=True).decode(
                    charset, errors="replace"
                )

            messages_out.append({
                "id": msg_id.decode(),
                "from": _decode_mime_words(parsed.get("From")),
                "to": _decode_mime_words(parsed.get("To")),
                "subject": _decode_mime_words(parsed.get("Subject")),
                "date": parsed.get("Date", ""),
                "body": plain_body[:4000],
            })

    return messages_out

if __name__ == "__main__":
    mcp.run()

