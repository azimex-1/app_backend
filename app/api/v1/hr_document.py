import uuid
from datetime import date, datetime, timezone
from typing import Annotated

from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    UploadFile,
    status,
)
from fastapi.responses import FileResponse
from sqlalchemy import func, select

from app.api.deps import DbSession, require_permission
from app.core.config import settings
from app.core import storage
from app.models.employee import Employee
from app.models.hr_document import DocumentAcknowledgement, HrDocument
from app.models.user import User
from app.schemas.hr_document import DocumentAckRead, HrDocumentRead

router = APIRouter()


async def _read(db: DbSession, doc: HrDocument, employee_name: str | None, ack_count: int) -> HrDocumentRead:
    data = HrDocumentRead.model_validate(doc)
    data.employee_name = employee_name
    data.ack_count = ack_count
    return data


@router.get("", response_model=list[HrDocumentRead])
async def list_documents(
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
    scope: str | None = None,
    employee_id: uuid.UUID | None = None,
    expiring_within_days: int | None = None,
) -> list[HrDocumentRead]:
    ack_sub = (
        select(
            DocumentAcknowledgement.document_id,
            func.count().label("ack_count"),
        )
        .group_by(DocumentAcknowledgement.document_id)
        .subquery()
    )
    stmt = (
        select(HrDocument, Employee.name, func.coalesce(ack_sub.c.ack_count, 0))
        .outerjoin(Employee, Employee.id == HrDocument.employee_id)
        .outerjoin(ack_sub, ack_sub.c.document_id == HrDocument.id)
        .order_by(HrDocument.created_at.desc())
    )
    if scope:
        stmt = stmt.where(HrDocument.scope == scope)
    if employee_id is not None:
        stmt = stmt.where(HrDocument.employee_id == employee_id)
    if expiring_within_days is not None:
        from datetime import timedelta

        cutoff = date.today() + timedelta(days=expiring_within_days)
        stmt = stmt.where(
            HrDocument.expiry_date.is_not(None), HrDocument.expiry_date <= cutoff
        )
    rows = (await db.execute(stmt)).all()
    out: list[HrDocumentRead] = []
    for doc, emp_name, ack_count in rows:
        out.append(await _read(db, doc, emp_name, ack_count))
    return out


@router.post("", response_model=HrDocumentRead, status_code=status.HTTP_201_CREATED)
async def upload_document(
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
    file: UploadFile = File(...),
    scope: str = Form("employee"),
    title: str = Form(...),
    doc_type: str = Form("Other"),
    employee_id: uuid.UUID | None = Form(None),
    issue_date: date | None = Form(None),
    expiry_date: date | None = Form(None),
    requires_acknowledgement: bool = Form(False),
    note: str | None = Form(None),
) -> HrDocumentRead:
    if scope == "employee" and employee_id is None:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "employee_id required for an employee document")

    data = await file.read()
    if len(data) > settings.MAX_UPLOAD_BYTES:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            f"File exceeds {settings.MAX_UPLOAD_BYTES // (1024 * 1024)} MB",
        )

    subdir = f"hr/{'employees/' + str(employee_id) if scope == 'employee' else 'company'}"
    key = storage.save_bytes(data, subdir=subdir, original_name=file.filename or "file")

    doc = HrDocument(
        scope=scope,
        employee_id=employee_id if scope == "employee" else None,
        title=title,
        doc_type=doc_type,
        file_name=file.filename or "file",
        storage_key=key,
        content_type=file.content_type,
        size_bytes=len(data),
        issue_date=issue_date,
        expiry_date=expiry_date,
        requires_acknowledgement=requires_acknowledgement,
        note=note,
        uploaded_by=current.id,
    )
    db.add(doc)
    await db.commit()
    await db.refresh(doc)

    emp_name = None
    if doc.employee_id:
        emp_name = await db.scalar(select(Employee.name).where(Employee.id == doc.employee_id))
    return await _read(db, doc, emp_name, 0)


@router.get("/{document_id}/download")
async def download_document(
    document_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> FileResponse:
    doc = await db.get(HrDocument, document_id)
    if doc is None or not storage.exists(doc.storage_key):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "File not found")
    return FileResponse(
        storage.abs_path(doc.storage_key),
        media_type=doc.content_type or "application/octet-stream",
        filename=doc.file_name,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.manage"))],
) -> None:
    doc = await db.get(HrDocument, document_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    storage.delete(doc.storage_key)
    await db.delete(doc)
    await db.commit()


@router.get("/{document_id}/acknowledgements", response_model=list[DocumentAckRead])
async def list_acknowledgements(
    document_id: uuid.UUID,
    db: DbSession,
    _: Annotated[User, Depends(require_permission("hr.view"))],
) -> list[DocumentAckRead]:
    rows = (
        await db.execute(
            select(DocumentAcknowledgement, Employee.name)
            .join(Employee, Employee.id == DocumentAcknowledgement.employee_id)
            .where(DocumentAcknowledgement.document_id == document_id)
            .order_by(DocumentAcknowledgement.acknowledged_at.desc())
        )
    ).all()
    out: list[DocumentAckRead] = []
    for ack, name in rows:
        data = DocumentAckRead.model_validate(ack)
        data.employee_name = name
        out.append(data)
    return out


@router.post("/{document_id}/acknowledge", response_model=DocumentAckRead, status_code=status.HTTP_201_CREATED)
async def acknowledge_document(
    document_id: uuid.UUID,
    db: DbSession,
    current: Annotated[User, Depends(require_permission("hr.manage"))],
    employee_id: uuid.UUID = Form(...),
) -> DocumentAckRead:
    """Record that an employee acknowledged a document. (Self-service employees
    will hit this for themselves once the portal exists; for now a manager
    records it on their behalf.)"""
    doc = await db.get(HrDocument, document_id)
    if doc is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Document not found")
    existing = await db.scalar(
        select(DocumentAcknowledgement).where(
            DocumentAcknowledgement.document_id == document_id,
            DocumentAcknowledgement.employee_id == employee_id,
        )
    )
    if existing is None:
        existing = DocumentAcknowledgement(
            document_id=document_id,
            employee_id=employee_id,
            acknowledged_at=datetime.now(timezone.utc),
            acknowledged_by=current.id,
        )
        db.add(existing)
        await db.commit()
        await db.refresh(existing)
    name = await db.scalar(select(Employee.name).where(Employee.id == employee_id))
    data = DocumentAckRead.model_validate(existing)
    data.employee_name = name
    return data