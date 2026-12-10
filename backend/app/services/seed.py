import argparse
import os

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.core.security import hash_password
from app.models.academic import AdminUser, Branch, Semester

MAKAUT_BRANCHES: list[tuple[str, str]] = [
    ("CSE", "Computer Science & Engineering"),
    ("AIML", "Computer Science & Engineering (AI & ML)"),
    ("IT", "Information Technology"),
    ("ECE", "Electronics & Communication Engineering"),
    ("IOT", "Computer Science & Engineering (IoT)"),
    ("CS", "Computer Science & Engineering (Cyber Security)"),
    ("CSBS", "Computer Science & Business Systems"),
    ("DS", "Computer Science & Engineering (Data Science)"),
    ("EE", "Electrical Engineering"),
    ("ME", "Mechanical Engineering"),
    ("CE", "Civil Engineering"),
]


def ordinal_semester(n: int) -> str:
    if n == 1:
        return "1st Sem"
    if n == 2:
        return "2nd Sem"
    if n == 3:
        return "3rd Sem"
    return f"{n}th Sem"


def seed_academic_reference_data(db: Session) -> None:
    """Idempotently insert MAKAUT B.Tech branches and semesters 1-8."""
    existing_branches = {
        code: True for code in db.scalars(select(Branch.code)).all()
    }
    for code, name in MAKAUT_BRANCHES:
        if code not in existing_branches:
            db.add(Branch(code=code, name=name))

    existing_semesters = {
        num: True for num in db.scalars(select(Semester.number)).all()
    }
    for num in range(1, 9):
        if num not in existing_semesters:
            db.add(Semester(number=num, label=ordinal_semester(num)))

    db.commit()


def create_admin_user(
    db: Session, email: str, full_name: str, plain_password: str
) -> AdminUser:
    """Create an admin account if the email does not already exist."""
    normalized_email = email.strip().lower()
    existing = db.scalar(
        select(AdminUser).where(AdminUser.email == normalized_email)
    )
    if existing:
        return existing

    admin = AdminUser(
        email=normalized_email,
        full_name=full_name.strip(),
        password_hash=hash_password(plain_password),
        is_active=True,
    )
    db.add(admin)
    db.commit()
    db.refresh(admin)
    return admin


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Seed MAKAUT B.Tech reference data and optionally create an admin user."
    )
    parser.add_argument("--admin-email", default=os.getenv("SEED_ADMIN_EMAIL"))
    parser.add_argument("--admin-name", default=os.getenv("SEED_ADMIN_NAME", "Vidyapeethh Admin"))
    parser.add_argument("--admin-password", default=os.getenv("SEED_ADMIN_PASSWORD"))
    args = parser.parse_args()

    with SessionLocal() as db:
        seed_academic_reference_data(db)
        print("Seeded MAKAUT B.Tech branches and semesters 1-8.")
        if args.admin_email and args.admin_password:
            admin = create_admin_user(
                db, args.admin_email, args.admin_name, args.admin_password
            )
            print(f"Admin ready: {admin.email}")


if __name__ == "__main__":
    main()
