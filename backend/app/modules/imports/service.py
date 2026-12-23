import csv
import io
import uuid

from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import AppError, NotFoundError
from app.core.security import utcnow
from app.models import Event, ImportJob, ImportRow, RegistrationPackage, User
from app.modules.audit.service import write_audit
from app.modules.registrations.schemas import PersonInput, RegistrationCreate
from app.modules.registrations.service import create_registration, ensure_registration_foundation

MAPPABLE_FIELDS = [
    "full_name",
    "email",
    "phone",
    "company",
    "designation",
    "country",
    "external_attendee_id",
    "external_registration_id",
]
MAX_IMPORT_BYTES = 5 * 1024 * 1024


def serialize_job(job: ImportJob) -> dict:
    return {
        "id": job.id,
        "event_id": job.event_id,
        "file_name": job.file_name,
        "status": job.status,
        "package_id": job.package_id,
        "column_mapping": job.column_mapping,
        "headers": job.headers,
        "total_rows": job.total_rows,
        "success_count": job.success_count,
        "failure_count": job.failure_count,
        "skip_count": job.skip_count,
        "duplicate_count": job.duplicate_count,
        "created_at": job.created_at,
        "completed_at": job.completed_at,
    }


def _parse_rows(file_name: str, content: bytes) -> tuple[list[str], list[dict]]:
    if len(content) > MAX_IMPORT_BYTES:
        raise AppError("file_too_large", "Import files must be 5 MB or smaller", 400)
    lower = file_name.lower()
    if lower.endswith(".xlsx"):
        try:
            from openpyxl import load_workbook
        except ImportError as exc:
            raise AppError("excel_unavailable", "Excel support requires openpyxl", 400) from exc
        workbook = load_workbook(io.BytesIO(content), read_only=True, data_only=True)
        sheet = workbook.active
        rows = list(sheet.iter_rows(values_only=True))
        if not rows:
            raise AppError("empty_file", "The import file is empty", 400)
        headers = [str(item).strip() if item is not None else f"column_{index + 1}" for index, item in enumerate(rows[0])]
        data = []
        for raw in rows[1:]:
            data.append({headers[index]: ("" if value is None else str(value)) for index, value in enumerate(raw)})
        return headers, data
    if lower.endswith(".xls"):
        raise AppError("unsupported_file", "Use CSV or XLSX files for import", 400)
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise AppError("invalid_file", "CSV files must be UTF-8 encoded", 400) from exc
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise AppError("empty_file", "The import file is empty", 400)
    headers = [name.strip() for name in reader.fieldnames]
    data = [{key.strip(): (value or "").strip() for key, value in row.items() if key} for row in reader]
    return headers, data


def _guess_mapping(headers: list[str]) -> dict[str, str]:
    mapping = {}
    aliases = {
        "full_name": {"full_name", "name", "attendee_name", "full name"},
        "email": {"email", "email_address", "e-mail"},
        "phone": {"phone", "mobile", "phone_number", "mobile_number"},
        "company": {"company", "organization", "organisation"},
        "designation": {"designation", "title", "job_title"},
        "country": {"country"},
        "external_attendee_id": {"external_attendee_id", "attendee_id", "external_id"},
        "external_registration_id": {"external_registration_id", "registration_id"},
    }
    lowered = {header.lower(): header for header in headers}
    for field, names in aliases.items():
        for name in names:
            if name in lowered:
                mapping[field] = lowered[name]
                break
    return mapping


def create_job(
    db: Session,
    event: Event,
    actor: User,
    file_name: str,
    content: bytes,
    idempotency_key: str | None = None,
) -> dict:
    ensure_registration_foundation(db, event)
    if idempotency_key:
        existing = db.scalar(
            select(ImportJob).where(ImportJob.event_id == event.id, ImportJob.idempotency_key == idempotency_key)
        )
        if existing:
            return serialize_job(existing)
    headers, rows = _parse_rows(file_name, content)
    default_package = db.scalar(select(RegistrationPackage).where(RegistrationPackage.event_id == event.id))
    job = ImportJob(
        organization_id=event.organization_id,
        event_id=event.id,
        file_name=file_name,
        imported_by=actor.id,
        status="mapped" if _guess_mapping(headers) else "uploaded",
        package_id=default_package.id if default_package else None,
        column_mapping=_guess_mapping(headers),
        headers=headers,
        total_rows=len(rows),
        idempotency_key=idempotency_key,
    )
    db.add(job)
    db.flush()
    for index, row in enumerate(rows, start=1):
        db.add(
            ImportRow(
                organization_id=event.organization_id,
                event_id=event.id,
                import_job_id=job.id,
                row_number=index,
                raw_data=row,
                status="pending",
            )
        )
    write_audit(
        db,
        action="import.upload",
        resource_type="import_job",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(job.id),
    )
    db.flush()
    return serialize_job(job)


def get_job(db: Session, event: Event, job_id: uuid.UUID) -> ImportJob:
    job = db.get(ImportJob, job_id)
    if job is None or job.event_id != event.id:
        raise NotFoundError("Import job not found")
    return job


def list_jobs(db: Session, event: Event) -> list[dict]:
    rows = list(
        db.scalars(select(ImportJob).where(ImportJob.event_id == event.id).order_by(ImportJob.created_at.desc()))
    )
    return [serialize_job(job) for job in rows]


def preview_job(db: Session, event: Event, job_id: uuid.UUID) -> dict:
    job = get_job(db, event, job_id)
    rows = list(
        db.scalars(select(ImportRow).where(ImportRow.import_job_id == job.id).order_by(ImportRow.row_number).limit(20))
    )
    return {
        "job": serialize_job(job),
        "fields": MAPPABLE_FIELDS,
        "rows": [
            {
                "id": row.id,
                "row_number": row.row_number,
                "raw_data": row.raw_data,
                "status": row.status,
                "error_messages": row.error_messages,
            }
            for row in rows
        ],
    }


def update_mapping(db: Session, event: Event, job_id: uuid.UUID, mapping: dict, package_id: uuid.UUID | None) -> dict:
    job = get_job(db, event, job_id)
    job.column_mapping = mapping
    if package_id:
        package = db.get(RegistrationPackage, package_id)
        if package is None or package.event_id != event.id:
            raise NotFoundError("Package not found")
        job.package_id = package.id
    job.status = "mapped"
    db.flush()
    return serialize_job(job)


def _mapped_value(row: dict, mapping: dict, field: str) -> str | None:
    header = mapping.get(field)
    if not header:
        return None
    value = row.get(header)
    return str(value).strip() if value not in {None, ""} else None


def _error_message(exc: Exception) -> str:
    if isinstance(exc, AppError):
        return exc.message
    if isinstance(exc, ValidationError):
        return "; ".join(error["msg"] for error in exc.errors())
    return str(exc)


def run_import(db: Session, event: Event, job_id: uuid.UUID, actor: User) -> dict:
    job = get_job(db, event, job_id)
    if job.status == "completed" and job.failure_count == 0:
        return serialize_job(job)
    if not job.package_id:
        raise AppError("package_required", "Select a package before importing", 400)
    if "full_name" not in job.column_mapping:
        raise AppError("mapping_required", "Map a full name column before importing", 400)
    job.status = "processing"
    db.flush()
    rows = list(db.scalars(select(ImportRow).where(ImportRow.import_job_id == job.id).order_by(ImportRow.row_number)))
    success = failure = skip = duplicate = 0
    for row in rows:
        if row.status == "imported":
            skip += 1
            success += 1
            continue
        full_name = _mapped_value(row.raw_data, job.column_mapping, "full_name")
        if not full_name:
            row.status = "failed"
            row.error_messages = ["Full name is required"]
            failure += 1
            continue
        try:
            payload = RegistrationCreate(
                package_id=job.package_id,
                primary=PersonInput(
                    full_name=full_name,
                    email=_mapped_value(row.raw_data, job.column_mapping, "email"),
                    phone=_mapped_value(row.raw_data, job.column_mapping, "phone"),
                    company=_mapped_value(row.raw_data, job.column_mapping, "company"),
                    designation=_mapped_value(row.raw_data, job.column_mapping, "designation"),
                    country=_mapped_value(row.raw_data, job.column_mapping, "country"),
                    external_attendee_id=_mapped_value(row.raw_data, job.column_mapping, "external_attendee_id"),
                ),
                registration_type="admin",
                complimentary=True,
                source="import",
                external_registration_id=_mapped_value(row.raw_data, job.column_mapping, "external_registration_id"),
            )
            with db.begin_nested():
                result = create_registration(
                    db,
                    event,
                    payload,
                    actor=actor,
                    public=False,
                    idempotency_key=f"import:{job.id}:{row.row_number}",
                    notify=False,
                )
            row.registration_id = result["id"]
            row.attendee_id = result["primary_attendee_id"]
            row.status = "imported"
            row.error_messages = []
            success += 1
            if result.get("reused_attendees"):
                duplicate += 1
        except Exception as exc:  # noqa: BLE001
            row.status = "failed"
            row.error_messages = [_error_message(exc)]
            failure += 1
    job.success_count = success
    job.failure_count = failure
    job.skip_count = skip
    job.duplicate_count = duplicate
    job.status = "completed"
    job.completed_at = utcnow()
    write_audit(
        db,
        action="import.run",
        resource_type="import_job",
        actor_user_id=actor.id,
        organization_id=event.organization_id,
        event_id=event.id,
        resource_id=str(job.id),
    )
    db.flush()
    return serialize_job(job)


def invalid_rows_csv(db: Session, event: Event, job_id: uuid.UUID) -> str:
    job = get_job(db, event, job_id)
    rows = list(
        db.scalars(
            select(ImportRow)
            .where(ImportRow.import_job_id == job.id, ImportRow.status == "failed")
            .order_by(ImportRow.row_number)
        )
    )
    output = io.StringIO()
    headers = list(job.headers) + ["error_messages"]
    writer = csv.DictWriter(output, fieldnames=headers, extrasaction="ignore")
    writer.writeheader()
    for row in rows:
        payload = dict(row.raw_data)
        payload["error_messages"] = "; ".join(row.error_messages)
        writer.writerow(payload)
    return output.getvalue()
