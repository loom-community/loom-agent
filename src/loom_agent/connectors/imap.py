"""IMAP read-only connector with environment-referenced credentials."""
from __future__ import annotations

import hashlib
import imaplib
import os
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..journal import Journal


@dataclass(frozen=True)
class ImapManifest:
    name: str = "imap"
    effect: str = "read"
    enabled: bool = False
    allowed_commands: tuple[str, ...] = ("mail.search",)


@dataclass(frozen=True)
class MailMaterial:
    source: str
    locator: str
    summary: str
    timestamp: str
    citation: str
    external: bool = True


@dataclass(frozen=True)
class MailDraft:
    effect: str
    approval_required: bool
    plan_hash: str
    draft_id: str


class ImapConnector:
    def __init__(self, journal_path: Path, *, client_factory: Callable[..., Any] | None = None):
        self.journal = Journal(journal_path)
        self.client_factory = client_factory or imaplib.IMAP4_SSL

    def manifest(self) -> ImapManifest:
        return ImapManifest()

    def _credentials(self) -> tuple[str, str, str]:
        host, user, password_ref = (os.environ.get(key, "") for key in
                                     ("LOOM_IMAP_HOST", "LOOM_IMAP_USER", "LOOM_IMAP_PASSWORD_REF"))
        if not host or not user or not password_ref or not os.environ.get(password_ref):
            raise RuntimeError("IMAP credentials must be environment references")
        return host, user, password_ref

    def search(self, query: str, *, mailbox: str = "INBOX", timeout: float = 10.0) -> list[MailMaterial]:
        if not query.strip():
            return []
        host, user, password_ref = self._credentials()
        client = None
        try:
            try:
                client = self.client_factory(host, timeout=timeout)
            except TypeError:
                client = self.client_factory(host)
            login_result = client.login(user, os.environ.get(password_ref, ""))
            status = login_result[0] if isinstance(login_result, tuple) else "OK"
            if status != "OK":
                raise RuntimeError("IMAP login failed")
            status, _ = client.select(mailbox, readonly=True)
            if status != "OK":
                raise RuntimeError("IMAP mailbox select failed")
            status, rows = client.search(None, query)
            if status != "OK":
                raise RuntimeError("IMAP search failed")
            ids = rows[0].split() if rows else []
            materials = [MailMaterial("imap", f"{mailbox}:{mid.decode() if isinstance(mid, bytes) else mid}",
                                      f"message id only: {mid.decode() if isinstance(mid, bytes) else mid}", "", f"imap:{mailbox}:{mid.decode() if isinstance(mid, bytes) else mid}")
                         for mid in ids]
            self.journal.append("connector_read", {"connector": "imap", "mailbox_sha256": hashlib.sha256(mailbox.encode()).hexdigest(),
                                                    "query_sha256": hashlib.sha256(query.encode()).hexdigest(), "count": len(materials)})
            return materials
        finally:
            if client is not None:
                try:
                    client.logout()
                except (OSError, imaplib.IMAP4.error):
                    pass

    def draft_message(self, recipient: str, subject: str, body: str) -> MailDraft:
        digest = hashlib.sha256(f"{recipient}\0{subject}\0{body}".encode()).hexdigest()
        self.journal.append("imap_message_draft", {"recipient_sha256": hashlib.sha256(recipient.encode()).hexdigest(),
                                                    "parameters_hash": digest})
        return MailDraft("propose", True, digest, f"draft:{digest[:12]}")
