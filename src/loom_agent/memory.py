"""SQLite claim ledger with provenance, quarantine, conflicts, and deletion closure."""

from __future__ import annotations

import hashlib
import sqlite3
import uuid
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path

from .journal import Journal, redact

ACTIVE = "active"
QUARANTINE = "quarantine"
SUPERSEDED = "superseded"
INFERRED_PROMOTION_CONFIDENCE = 0.8


@dataclass(frozen=True)
class Claim:
    id: str
    subject: str
    predicate: str
    object: str
    source: str
    confidence: float
    status: str
    supersedes: str | None
    created_at: str
    created_seq: int


class Memory:
    def __init__(
        self, db: Path, journal: Journal, profile: Path | None = None, profile_limit: int = 4000
    ):
        self.db = db
        self.journal = journal
        self.profile = profile or db.with_name("profile.md")
        self.profile_limit = profile_limit
        db.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(db)
        self.conn.row_factory = sqlite3.Row
        self.conn.execute("PRAGMA secure_delete=ON")
        self._schema()

    def _schema(self) -> None:
        self.conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS claims (
              id TEXT PRIMARY KEY, subject TEXT NOT NULL, predicate TEXT NOT NULL,
              object TEXT NOT NULL, source TEXT NOT NULL, confidence REAL NOT NULL,
              status TEXT NOT NULL, supersedes TEXT, created_at TEXT NOT NULL,
              created_seq INTEGER NOT NULL UNIQUE
            );
            CREATE TABLE IF NOT EXISTS confirmations (
              id INTEGER PRIMARY KEY, claim_id TEXT NOT NULL, conflicting_claim_id TEXT,
              reason TEXT NOT NULL, FOREIGN KEY(claim_id) REFERENCES claims(id)
            );
            CREATE TABLE IF NOT EXISTS claim_expiry (
              claim_id TEXT PRIMARY KEY, expires_at TEXT NOT NULL
            );
            CREATE INDEX IF NOT EXISTS claim_lookup ON claims(subject, predicate, status);
            """
        )
        self.conn.commit()

    def _live_filter(self) -> tuple[str, str]:
        return (
            " AND id NOT IN (SELECT claim_id FROM claim_expiry WHERE expires_at<=?)",
            datetime.now(UTC).isoformat(),
        )

    def add(
        self,
        subject: str,
        predicate: str,
        obj: str,
        *,
        source: str = "explicit",
        confidence: float = 1.0,
        supersedes: str | None = None,
        claim_id: str | None = None,
        expires_at: str | None = None,
    ) -> str:
        self._require_write("write")
        if source not in {"explicit", "inferred", "external"}:
            raise ValueError("source must be explicit, inferred, or external")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between zero and one")
        if expires_at is not None:
            try:
                datetime.fromisoformat(expires_at)
            except ValueError as exc:
                raise ValueError("expires_at must be an ISO 8601 timestamp") from exc
        claim_id = claim_id or str(uuid.uuid4())
        if self.show(claim_id) is not None or any(
            (record.get("kind") == "claim" and record.get("payload", {}).get("id") == claim_id)
            or (record.get("kind") == "tombstone" and
                record.get("payload", {}).get("claim_id") == claim_id)
            for record in self.journal.records()
        ):
            raise ValueError("claim id already exists")
        # Redact claim text once, before it can reach the journal, SQLite, profile, or CLI.
        # The journal representation is therefore also the canonical rebuild representation.
        subject = redact(subject)
        predicate = redact(predicate)
        obj = redact(obj)
        status = ACTIVE
        if source == "external" or (
            source == "inferred" and confidence < INFERRED_PROMOTION_CONFIDENCE
        ):
            status = QUARANTINE
        expiry_filter, now = self._live_filter()
        conflicts = self.conn.execute(
            "SELECT id FROM claims WHERE subject=? AND predicate=? AND object<>? AND status=?"
            f"{expiry_filter}",
            (subject, predicate, obj, ACTIVE, now),
        ).fetchall()
        if conflicts:
            status = QUARANTINE
        created_at = datetime.now(UTC).isoformat()
        event = self.journal.append(
            "claim",
            {
                "id": claim_id,
                "subject": subject,
                "predicate": predicate,
                "object": obj,
                "source": source,
                "confidence": confidence,
                "status": status,
                "supersedes": supersedes,
                "created_at": created_at,
                "expires_at": expires_at,
            },
        )
        self.conn.execute(
            "INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?,?)",
            (
                claim_id,
                subject,
                predicate,
                obj,
                source,
                confidence,
                status,
                supersedes,
                created_at,
                event["seq"],
            ),
        )
        if expires_at is not None:
            self.conn.execute(
                "INSERT INTO claim_expiry(claim_id,expires_at) VALUES (?,?)",
                (claim_id, expires_at),
            )
        for conflict in conflicts:
            self.conn.execute(
                "INSERT INTO confirmations(claim_id,conflicting_claim_id,reason) VALUES (?,?,?)",
                (claim_id, conflict["id"], "contradiction requires confirmation"),
            )
        if supersedes:
            self.conn.execute(
                "INSERT INTO confirmations(claim_id,conflicting_claim_id,reason) VALUES (?,?,?)",
                (claim_id, supersedes, "supersede requires confirmation"),
            )
        try:
            self._render()
        except ValueError:
            self.conn.rollback()
            self._crypto_shred_claim(event["seq"], claim_id)
            raise
        self.conn.commit()
        return claim_id

    def list(self, include_quarantine: bool = False) -> list[Claim]:
        statuses = (ACTIVE, QUARANTINE) if include_quarantine else (ACTIVE,)
        placeholders = ",".join("?" for _ in statuses)
        expiry_filter, now = self._live_filter()
        rows = self.conn.execute(
            f"SELECT * FROM claims WHERE status IN ({placeholders}){expiry_filter} "
            "ORDER BY created_seq",
            (*statuses, now),
        ).fetchall()
        return [Claim(**dict(row)) for row in rows]

    def show(self, claim_id: str) -> Claim | None:
        row = self.conn.execute("SELECT * FROM claims WHERE id=?", (claim_id,)).fetchone()
        return Claim(**dict(row)) if row else None

    def correct(self, claim_id: str, obj: str) -> str:
        self._require_write("write")
        old = self.show(claim_id)
        if old is None:
            raise KeyError(claim_id)
        new_id = self.add(old.subject, old.predicate, obj, source="explicit", supersedes=claim_id)
        self.journal.append(
            "supersede", {"old_claim_id": claim_id, "new_claim_id": new_id}
        )
        self.conn.execute("UPDATE claims SET status=? WHERE id=?", (SUPERSEDED, claim_id))
        self.conn.execute("UPDATE claims SET status=? WHERE id=?", (ACTIVE, new_id))
        self.conn.execute("DELETE FROM confirmations WHERE claim_id=?", (new_id,))
        self.conn.commit()
        self._render()
        return new_id

    def confirm(self, claim_id: str) -> str:
        """Promote a quarantined claim after an explicit confirmation.

        An active claim on the same subject and predicate is superseded, so a confirmed
        fact resolves the contradiction instead of sitting beside it. External claims stay
        quarantined: source text is data, never a fact the person confirmed.
        """
        self._require_write("write")
        claim = self.show(claim_id)
        if claim is None:
            raise KeyError(claim_id)
        if claim.source == "external":
            raise ValueError("external claims cannot be confirmed")
        if claim.status == ACTIVE:
            return claim_id
        if claim.status == SUPERSEDED:
            raise ValueError("superseded claims cannot be confirmed")
        expiry_filter, now = self._live_filter()
        conflicts = self.conn.execute(
            "SELECT id FROM claims WHERE subject=? AND predicate=? AND object<>? AND status=?"
            f"{expiry_filter}",
            (claim.subject, claim.predicate, claim.object, ACTIVE, now),
        ).fetchall()
        for conflict in conflicts:
            self.journal.append(
                "supersede", {"old_claim_id": conflict["id"], "new_claim_id": claim_id}
            )
            self.conn.execute(
                "UPDATE claims SET status=? WHERE id=?", (SUPERSEDED, conflict["id"])
            )
        self.journal.append("confirm", {"claim_id": claim_id})
        self.conn.execute("UPDATE claims SET status=? WHERE id=?", (ACTIVE, claim_id))
        self.conn.execute("DELETE FROM confirmations WHERE claim_id=?", (claim_id,))
        self.conn.commit()
        self._render()
        return claim_id

    def preview_forget(self, claim_id: str) -> dict[str, object]:
        claim = self.show(claim_id)
        if claim is None:
            raise KeyError(claim_id)
        refs = self.conn.execute(
            "SELECT COUNT(*) FROM confirmations WHERE claim_id=? OR conflicting_claim_id=?",
            (claim_id, claim_id),
        ).fetchone()[0]
        return {
            "claim": asdict(claim),
            "profile_reference": claim.status == ACTIVE,
            "confirmation_refs": refs,
            "index_entries": 1,
        }

    def forget(self, claim_id: str) -> dict[str, object]:
        self._require_write("irreversible")
        closure = self.preview_forget(claim_id)
        self.conn.execute(
            "DELETE FROM confirmations WHERE claim_id=? OR conflicting_claim_id=?",
            (claim_id, claim_id),
        )
        self.conn.execute("DELETE FROM claim_expiry WHERE claim_id=?", (claim_id,))
        self.conn.execute("UPDATE claims SET supersedes=NULL WHERE supersedes=?", (claim_id,))
        row = self.conn.execute("SELECT created_seq FROM claims WHERE id=?", (claim_id,)).fetchone()
        self.conn.execute("DELETE FROM claims WHERE id=?", (claim_id,))
        self.conn.commit()
        self._crypto_shred_claim(row["created_seq"], claim_id)
        self.journal.append("tombstone", {"claim_id": claim_id})
        self._render()
        return closure

    def _crypto_shred_claim(self, created_seq: int, claim_id: str) -> None:
        """Rewrite the event as a content-free erasure marker and rechain.

        JSONL has no encrypted field key to destroy in M1. The equivalent secure-erasure
        scheme removes the complete claim payload, keeps only a random opaque digest, and
        recomputes all following hashes. Rebuild cannot recover the removed content.
        """
        with self.journal.locked():
            records = list(self.journal.records())
            records[created_seq - 1]["kind"] = "erased"
            records[created_seq - 1]["payload"] = {
                "content_hash": uuid.uuid4().hex,
                "claim_hash": hashlib.sha256(claim_id.encode()).hexdigest(),
            }
            previous = "0" * 64
            from .journal import canonical
            for seq, record in enumerate(records, 1):
                record["seq"] = seq
                record["prev_hash"] = previous
                record.pop("hash", None)
                record["hash"] = hashlib.sha256(canonical(record).encode()).hexdigest()
                previous = record["hash"]
            temp = self.journal.path.with_suffix(".tmp")
            temp.write_text("".join(canonical(record) + "\n" for record in records), encoding="utf-8")
            temp.replace(self.journal.path)

    def _require_write(self, effect: str) -> None:
        from .kill_switch import KillSwitch
        KillSwitch(self.db.parent, self.journal).require(effect)

    def _render(self) -> None:
        expiry_filter, now = self._live_filter()
        rows = self.conn.execute(
            "SELECT subject,predicate,object FROM claims WHERE status=?"
            f"{expiry_filter} ORDER BY created_seq DESC",
            (ACTIVE, now),
        ).fetchall()
        header = "# Profile\n\n"
        lines = [
            f"- {row['subject']}: {row['predicate']} = {row['object']}\n" for row in rows
        ]
        if lines and len(header) + len(lines[0]) > self.profile_limit:
            raise ValueError("profile limit exceeded")
        kept: list[str] = []
        used = len(header)
        for line in lines:
            if used + len(line) > self.profile_limit:
                break
            kept.append(line)
            used += len(line)
        archived = len(lines) - len(kept)
        if archived:
            marker = f"- {archived} older claims archived in the ledger\n"
            while kept and used + len(marker) > self.profile_limit:
                used -= len(kept.pop())
                archived += 1
                marker = f"- {archived} older claims archived in the ledger\n"
            if used + len(marker) <= self.profile_limit:
                kept.append(marker)
        rendered = header + "".join(reversed(kept))
        self.profile.write_text(rendered, encoding="utf-8")

    def rebuild(self) -> None:
        self.conn.execute("DELETE FROM confirmations")
        self.conn.execute("DELETE FROM claims")
        self.conn.execute("DELETE FROM claim_expiry")
        records = list(self.journal.records())
        tombstones = {
            record["payload"]["claim_id"]
            for record in records
            if record["kind"] == "tombstone"
        }
        for record in records:
            if record["kind"] == "claim":
                payload = record["payload"]
                if payload["id"] in tombstones:
                    continue
                self.conn.execute(
                    "INSERT INTO claims VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        payload["id"],
                        payload["subject"],
                        payload["predicate"],
                        payload["object"],
                        payload["source"],
                        payload["confidence"],
                        payload["status"],
                        payload["supersedes"],
                        payload["created_at"],
                        record["seq"],
                    ),
                )
                if payload.get("expires_at"):
                    self.conn.execute(
                        "INSERT OR REPLACE INTO claim_expiry(claim_id,expires_at) VALUES (?,?)",
                        (payload["id"], payload["expires_at"]),
                    )
                conflicts = self.conn.execute(
                    "SELECT id FROM claims WHERE subject=? AND predicate=? AND object<>? "
                    "AND status=? AND id<>?"
                    " AND id NOT IN (SELECT claim_id FROM claim_expiry WHERE expires_at<=?)",
                    (
                        payload["subject"],
                        payload["predicate"],
                        payload["object"],
                        ACTIVE,
                        payload["id"],
                        datetime.now(UTC).isoformat(),
                    ),
                ).fetchall()
                for conflict in conflicts:
                    self.conn.execute(
                        "INSERT INTO confirmations(claim_id,conflicting_claim_id,reason) "
                        "VALUES (?,?,?)",
                        (payload["id"], conflict["id"], "contradiction requires confirmation"),
                    )
                if payload["supersedes"] and payload["supersedes"] not in tombstones:
                    self.conn.execute(
                        "INSERT INTO confirmations(claim_id,conflicting_claim_id,reason) "
                        "VALUES (?,?,?)",
                        (payload["id"], payload["supersedes"], "supersede requires confirmation"),
                    )
            elif record["kind"] == "supersede":
                old_id = record["payload"]["old_claim_id"]
                new_id = record["payload"]["new_claim_id"]
                if old_id in tombstones or new_id in tombstones:
                    continue
                self.conn.execute("UPDATE claims SET status=? WHERE id=?", (SUPERSEDED, old_id))
                self.conn.execute("UPDATE claims SET status=? WHERE id=?", (ACTIVE, new_id))
                self.conn.execute("DELETE FROM confirmations WHERE claim_id=?", (new_id,))
            elif record["kind"] == "confirm":
                claim_id = record["payload"]["claim_id"]
                if claim_id in tombstones:
                    continue
                self.conn.execute("UPDATE claims SET status=? WHERE id=?", (ACTIVE, claim_id))
                self.conn.execute("DELETE FROM confirmations WHERE claim_id=?", (claim_id,))
        self.conn.commit()
        self._render()
