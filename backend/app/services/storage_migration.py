import argparse
from dataclasses import asdict, dataclass, field
import hashlib
import json
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import SessionLocal
from app.models.academic import QuestionPaper, SyllabusVersion
from app.services.storage import LocalDiskStorage, StorageBackend, StorageError, SupabaseStorage


@dataclass
class MigratedObjectRecord:
    storage_key: str
    entity_type: str
    entity_ids: list[str]
    status: str  # succeeded | skipped_existing_verified | duplicate_key_reference | missing_local | corrupt_or_mismatch | failed | planned
    original_size_bytes: int | None = None
    verified_size_bytes: int | None = None
    original_sha256: str | None = None
    verified_sha256: str | None = None
    error: str | None = None


@dataclass
class StorageMigrationReport:
    dry_run: bool
    total_db_references: int = 0
    unique_storage_keys: int = 0
    succeeded_count: int = 0
    skipped_count: int = 0
    duplicate_reference_count: int = 0
    failed_count: int = 0
    total_original_bytes: int = 0
    total_verified_bytes: int = 0
    records: list[MigratedObjectRecord] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "dry_run": self.dry_run,
            "total_db_references": self.total_db_references,
            "unique_storage_keys": self.unique_storage_keys,
            "succeeded_count": self.succeeded_count,
            "skipped_count": self.skipped_count,
            "duplicate_reference_count": self.duplicate_reference_count,
            "failed_count": self.failed_count,
            "total_original_bytes": self.total_original_bytes,
            "total_verified_bytes": self.total_verified_bytes,
            "records": [asdict(r) for r in self.records],
        }


def migrate_local_pdfs_to_storage(
    db: Session,
    local_storage: LocalDiskStorage,
    target_storage: StorageBackend,
    *,
    dry_run: bool = True,
) -> StorageMigrationReport:
    """Copy DB-referenced local PDFs into target storage and independently verify uploaded bytes.

    Never deletes or modifies local original files.
    """
    papers = list(db.scalars(select(QuestionPaper)).all())
    syllabi = list(
        db.scalars(
            select(SyllabusVersion).where(SyllabusVersion.source_pdf_storage_key.is_not(None))
        ).all()
    )

    refs_by_key: dict[str, list[tuple[str, str, str | None, int | None]]] = {}
    total_refs = 0

    for paper in papers:
        if not paper.storage_key:
            continue
        total_refs += 1
        refs_by_key.setdefault(paper.storage_key, []).append(
            ("question_paper", str(paper.id), paper.sha256_checksum, paper.file_size_bytes)
        )

    for sv in syllabi:
        if not sv.source_pdf_storage_key:
            continue
        total_refs += 1
        refs_by_key.setdefault(sv.source_pdf_storage_key, []).append(
            ("syllabus_version", str(sv.id), None, None)
        )

    report = StorageMigrationReport(
        dry_run=dry_run,
        total_db_references=total_refs,
        unique_storage_keys=len(refs_by_key),
    )

    for storage_key in sorted(refs_by_key.keys()):
        entries = refs_by_key[storage_key]
        entity_type = "+".join(sorted({e[0] for e in entries}))
        entity_ids = [e[1] for e in entries]
        if len(entries) > 1:
            report.duplicate_reference_count += len(entries) - 1

        try:
            local_bytes = local_storage.read_bytes(storage_key)
        except (FileNotFoundError, ValueError) as exc:
            report.failed_count += 1
            report.records.append(
                MigratedObjectRecord(
                    storage_key=storage_key,
                    entity_type=entity_type,
                    entity_ids=entity_ids,
                    status="missing_local",
                    error=str(exc),
                )
            )
            continue

        orig_size = len(local_bytes)
        orig_sha256 = hashlib.sha256(local_bytes).hexdigest()
        report.total_original_bytes += orig_size

        # Verify against DB-recorded checksum/size when available (e.g., QuestionPaper)
        db_mismatch_msg = None
        for _, _, expected_sha, expected_size in entries:
            if expected_sha and expected_sha != orig_sha256:
                db_mismatch_msg = "Local file SHA-256 differs from database sha256_checksum."
                break
            if expected_size is not None and expected_size != orig_size:
                db_mismatch_msg = "Local file size differs from database file_size_bytes."
                break

        if db_mismatch_msg:
            report.failed_count += 1
            report.records.append(
                MigratedObjectRecord(
                    storage_key=storage_key,
                    entity_type=entity_type,
                    entity_ids=entity_ids,
                    status="corrupt_or_mismatch",
                    original_size_bytes=orig_size,
                    original_sha256=orig_sha256,
                    error=db_mismatch_msg,
                )
            )
            continue

        if dry_run:
            exists_remotely = False
            try:
                exists_remotely = target_storage.exists(storage_key)
            except Exception:
                exists_remotely = False
            report.skipped_count += 1
            report.records.append(
                MigratedObjectRecord(
                    storage_key=storage_key,
                    entity_type=entity_type,
                    entity_ids=entity_ids,
                    status="planned_skip_existing" if exists_remotely else "planned",
                    original_size_bytes=orig_size,
                    original_sha256=orig_sha256,
                )
            )
            continue

        try:
            if target_storage.exists(storage_key):
                remote_bytes = target_storage.read_bytes(storage_key)
                ver_sha = hashlib.sha256(remote_bytes).hexdigest()
                ver_size = len(remote_bytes)
                if ver_sha == orig_sha256 and ver_size == orig_size:
                    report.skipped_count += 1
                    report.total_verified_bytes += ver_size
                    report.records.append(
                        MigratedObjectRecord(
                            storage_key=storage_key,
                            entity_type=entity_type,
                            entity_ids=entity_ids,
                            status="skipped_existing_verified",
                            original_size_bytes=orig_size,
                            verified_size_bytes=ver_size,
                            original_sha256=orig_sha256,
                            verified_sha256=ver_sha,
                        )
                    )
                else:
                    report.failed_count += 1
                    report.records.append(
                        MigratedObjectRecord(
                            storage_key=storage_key,
                            entity_type=entity_type,
                            entity_ids=entity_ids,
                            status="corrupt_or_mismatch",
                            original_size_bytes=orig_size,
                            verified_size_bytes=ver_size,
                            original_sha256=orig_sha256,
                            verified_sha256=ver_sha,
                            error="Existing remote object checksum/size does not match local source.",
                        )
                    )
                continue

            prefix = storage_key.split("/", 1)[0]
            target_storage.save_pdf(local_bytes, prefix=prefix, object_key=storage_key)
            remote_bytes = target_storage.read_bytes(storage_key)
            ver_sha = hashlib.sha256(remote_bytes).hexdigest()
            ver_size = len(remote_bytes)

            if ver_sha != orig_sha256 or ver_size != orig_size:
                report.failed_count += 1
                report.records.append(
                    MigratedObjectRecord(
                        storage_key=storage_key,
                        entity_type=entity_type,
                        entity_ids=entity_ids,
                        status="corrupt_or_mismatch",
                        original_size_bytes=orig_size,
                        verified_size_bytes=ver_size,
                        original_sha256=orig_sha256,
                        verified_sha256=ver_sha,
                        error="Uploaded remote object failed independent SHA-256/byte-size verification.",
                    )
                )
                continue

            report.succeeded_count += 1
            report.total_verified_bytes += ver_size
            report.records.append(
                MigratedObjectRecord(
                    storage_key=storage_key,
                    entity_type=entity_type,
                    entity_ids=entity_ids,
                    status="succeeded",
                    original_size_bytes=orig_size,
                    verified_size_bytes=ver_size,
                    original_sha256=orig_sha256,
                    verified_sha256=ver_sha,
                )
            )
        except (StorageError, OSError, ValueError, FileNotFoundError) as exc:
            report.failed_count += 1
            report.records.append(
                MigratedObjectRecord(
                    storage_key=storage_key,
                    entity_type=entity_type,
                    entity_ids=entity_ids,
                    status="failed",
                    original_size_bytes=orig_size,
                    original_sha256=orig_sha256,
                    error=type(exc).__name__,
                )
            )

    return report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Migrate local uploaded PDFs to private Supabase Storage buckets with SHA-256 verification (never deletes local originals)."
    )
    parser.add_argument(
        "--execute",
        action="store_true",
        help="Perform uploads to Supabase Storage. Without --execute, runs in read-only --dry-run mode.",
    )
    parser.add_argument(
        "--report-json",
        default="",
        help="Optional path to write the migration JSON report.",
    )
    args = parser.parse_args()

    settings = get_settings()
    local_storage = LocalDiskStorage(settings.storage_path)

    if not args.execute:
        class _DryTarget:
            def exists(self, storage_key: str) -> bool:
                return False

        target: StorageBackend = (
            SupabaseStorage(
                supabase_url=settings.supabase_url,
                service_role_key=settings.supabase_service_role_key,
                papers_bucket=settings.supabase_papers_bucket,
                syllabi_bucket=settings.supabase_syllabi_bucket,
            )
            if settings.supabase_url and settings.supabase_service_role_key
            else _DryTarget()  # type: ignore[assignment]
        )
    else:
        target = SupabaseStorage(
            supabase_url=settings.supabase_url,
            service_role_key=settings.supabase_service_role_key,
            papers_bucket=settings.supabase_papers_bucket,
            syllabi_bucket=settings.supabase_syllabi_bucket,
        )

    with SessionLocal() as db:
        report = migrate_local_pdfs_to_storage(
            db, local_storage, target, dry_run=(not args.execute)
        )

    payload = json.dumps(report.to_dict(), indent=2)
    if args.report_json:
        Path(args.report_json).write_text(payload, encoding="utf-8")
    print(payload)


if __name__ == "__main__":
    main()
