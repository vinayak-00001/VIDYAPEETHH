from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_admin
from app.core.database import get_db
from app.models.academic import (
    AdminUser,
    Branch,
    Semester,
    Subject,
    SubjectOffering,
    SyllabusTopic,
    SyllabusVersion,
)
from app.schemas.academic import (
    BranchCreate,
    BranchOut,
    SemesterOut,
    SubjectCreate,
    SubjectOfferingOut,
    SubjectOut,
    SyllabusVersionCreate,
    SyllabusVersionOut,
)

router = APIRouter(tags=["academic"])


def _serialize_subject(subject: Subject) -> SubjectOut:
    return SubjectOut(
        id=subject.id,
        official_code=subject.official_code,
        official_name=subject.official_name,
        needs_review=subject.needs_review,
        offerings=[
            SubjectOfferingOut(
                id=o.id,
                branch_code=o.branch.code,
                semester_number=o.semester.number,
                offering_code=o.offering_code,
            )
            for o in subject.offerings
        ],
    )


@router.get("/api/branches", response_model=list[BranchOut])
def list_branches(db: Session = Depends(get_db)) -> list[Branch]:
    return list(db.scalars(select(Branch).order_by(Branch.code)).all())


@router.post("/api/admin/branches", response_model=BranchOut, status_code=status.HTTP_201_CREATED)
def create_branch(
    payload: BranchCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> Branch:
    code = payload.code.strip().upper()
    existing = db.scalar(select(Branch).where(Branch.code == code))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Branch '{code}' already exists.",
        )
    branch = Branch(code=code, name=payload.name.strip())
    db.add(branch)
    db.commit()
    db.refresh(branch)
    return branch


@router.get("/api/semesters", response_model=list[SemesterOut])
def list_semesters(db: Session = Depends(get_db)) -> list[Semester]:
    return list(db.scalars(select(Semester).order_by(Semester.number)).all())


@router.get("/api/subjects", response_model=list[SubjectOut])
def list_subjects(
    branch: str | None = Query(default=None),
    semester: int | None = Query(default=None, ge=1, le=8),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
) -> list[SubjectOut]:
    stmt = (
        select(Subject)
        .options(
            selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
            selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
        )
        .order_by(Subject.official_code)
    )

    if q:
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Subject.official_code.ilike(pattern),
                Subject.official_name.ilike(pattern),
            )
        )

    subjects = list(db.scalars(stmt).all())

    if branch or semester is not None:
        branch_upper = branch.strip().upper() if branch else None
        filtered: list[Subject] = []
        for subject in subjects:
            has_match = any(
                (not branch_upper or o.branch.code.upper() == branch_upper)
                and (semester is None or o.semester.number == semester)
                for o in subject.offerings
            )
            if has_match:
                filtered.append(subject)
        subjects = filtered

    return [_serialize_subject(s) for s in subjects]


@router.get("/api/subjects/{code}", response_model=SubjectOut)
def get_subject(code: str, db: Session = Depends(get_db)) -> SubjectOut:
    normalized = code.strip().upper()
    stmt = (
        select(Subject)
        .options(
            selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
            selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
        )
        .where(Subject.official_code == normalized)
    )
    subject = db.scalar(stmt)
    if not subject:
        offering = db.scalar(
            select(SubjectOffering).where(SubjectOffering.offering_code == normalized)
        )
        if offering:
            subject = db.scalar(
                select(Subject)
                .options(
                    selectinload(Subject.offerings).selectinload(SubjectOffering.branch),
                    selectinload(Subject.offerings).selectinload(SubjectOffering.semester),
                )
                .where(Subject.id == offering.subject_id)
            )
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")
    return _serialize_subject(subject)


@router.post("/api/admin/subjects", response_model=SubjectOut, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SubjectOut:
    code = payload.official_code.strip().upper()
    existing = db.scalar(select(Subject).where(Subject.official_code == code))
    if existing:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Subject '{code}' already exists.",
        )

    subject = Subject(
        official_code=code,
        official_name=payload.official_name.strip(),
        needs_review=payload.needs_review,
    )
    db.add(subject)
    db.flush()

    for offering_in in payload.offerings:
        branch_code = offering_in.branch_code.strip().upper()
        branch = db.scalar(select(Branch).where(Branch.code == branch_code))
        if not branch:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown branch '{branch_code}'.",
            )
        semester = db.scalar(
            select(Semester).where(Semester.number == offering_in.semester_number)
        )
        if not semester:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unknown semester '{offering_in.semester_number}'.",
            )
        db.add(
            SubjectOffering(
                subject_id=subject.id,
                branch_id=branch.id,
                semester_id=semester.id,
                offering_code=(
                    offering_in.offering_code.strip().upper()
                    if offering_in.offering_code
                    else None
                ),
            )
        )

    db.commit()
    return get_subject(code, db)


@router.post(
    "/api/admin/subjects/{code}/syllabi",
    response_model=SyllabusVersionOut,
    status_code=status.HTTP_201_CREATED,
)
def create_syllabus_version(
    code: str,
    payload: SyllabusVersionCreate,
    db: Session = Depends(get_db),
    _: AdminUser = Depends(get_current_admin),
) -> SyllabusVersion:
    subject = db.scalar(select(Subject).where(Subject.official_code == code.strip().upper()))
    if not subject:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Subject not found.")

    version = SyllabusVersion(
        subject_id=subject.id,
        version_label=payload.version_label.strip(),
        effective_year=payload.effective_year,
        is_active=payload.is_active,
    )
    db.add(version)
    db.flush()

    for topic_in in payload.topics:
        db.add(
            SyllabusTopic(
                syllabus_version_id=version.id,
                module_number=topic_in.module_number,
                title=topic_in.title.strip(),
                description=topic_in.description.strip() if topic_in.description else None,
            )
        )

    db.commit()
    return db.scalar(
        select(SyllabusVersion)
        .options(selectinload(SyllabusVersion.topics))
        .where(SyllabusVersion.id == version.id)
    )
