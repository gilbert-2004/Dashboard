from __future__ import annotations

from datetime import date, datetime
from io import BytesIO
from typing import Any

import pandas as pd
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session as OrmSession

from models import Attendance, Course, Grade, Session, Student


class ServiceError(Exception):
    pass


def parse_date(raw_value: str | None) -> date | None:
    if not raw_value:
        return None
    try:
        return datetime.strptime(raw_value, "%Y-%m-%d").date()
    except ValueError as exc:
        raise ServiceError("Format de date invalide (YYYY-MM-DD attendu).") from exc


def list_students(db: OrmSession) -> list[Student]:
    return db.query(Student).order_by(Student.last_name.asc(), Student.first_name.asc()).all()


def list_courses(db: OrmSession) -> list[Course]:
    return db.query(Course).order_by(Course.code.asc()).all()


def list_sessions(db: OrmSession, course_code: str | None = None, sort_by: str = "date") -> list[Session]:
    query = db.query(Session)
    if course_code:
        query = query.filter(Session.course_code == course_code)

    if sort_by == "course":
        query = query.join(Course).order_by(Course.code.asc(), Session.date.desc())
    else:
        query = query.order_by(Session.date.desc())
    return query.all()


def add_or_update_student(
    db: OrmSession,
    student_id: int | None,
    last_name: str,
    first_name: str,
    email: str,
    birth_date: str | None,
) -> Student:
    if not (last_name and first_name and email):
        raise ServiceError("Nom, prenom et email sont obligatoires.")

    parsed_birth_date = parse_date(birth_date)

    if student_id:
        student = db.get(Student, student_id)
        if not student:
            raise ServiceError("Etudiant introuvable.")
    else:
        student = Student()
        db.add(student)

    student.last_name = last_name.strip()
    student.first_name = first_name.strip()
    student.email = email.strip().lower()
    student.birth_date = parsed_birth_date

    try:
        db.flush()
    except IntegrityError as exc:
        raise ServiceError("Email deja utilise par un autre etudiant.") from exc
    return student


def delete_student(db: OrmSession, student_id: int):
    student = db.get(Student, student_id)
    if not student:
        raise ServiceError("Etudiant introuvable.")
    db.delete(student)


def add_or_update_course(
    db: OrmSession,
    code: str,
    label: str,
    total_hours: float,
    teacher: str,
    update_mode: bool = False,
) -> Course:
    if not (code and label and teacher):
        raise ServiceError("Code, libelle et enseignant sont obligatoires.")

    code = code.strip().upper()
    course = db.get(Course, code)

    if update_mode and not course:
        raise ServiceError("Cours introuvable.")
    if not update_mode and course:
        raise ServiceError("Un cours avec ce code existe deja.")

    if not course:
        course = Course(code=code)
        db.add(course)

    course.label = label.strip()
    course.total_hours = float(total_hours or 0)
    course.teacher = teacher.strip()
    db.flush()
    return course


def delete_course(db: OrmSession, code: str):
    course = db.get(Course, code.strip().upper())
    if not course:
        raise ServiceError("Cours introuvable.")
    db.delete(course)


def get_course_progress_rows(db: OrmSession) -> list[dict[str, Any]]:
    rows = []
    courses = list_courses(db)
    for course in courses:
        done_hours = sum(item.duration_hours for item in course.sessions)
        total = course.total_hours or 0
        ratio = min((done_hours / total) * 100, 100) if total > 0 else 0
        rows.append(
            {
                "code": course.code,
                "label": course.label,
                "teacher": course.teacher,
                "total_hours": total,
                "done_hours": round(done_hours, 2),
                "progress": round(ratio, 1),
            }
        )
    return rows


def create_session_with_attendance(
    db: OrmSession,
    course_code: str,
    date_str: str,
    duration_hours: float,
    topic: str,
    absent_ids: list[int],
) -> Session:
    if not (course_code and date_str and topic):
        raise ServiceError("Cours, date et theme sont obligatoires.")

    if not db.get(Course, course_code):
        raise ServiceError("Le cours selectionne n'existe pas.")

    session_obj = Session(
        course_code=course_code,
        date=parse_date(date_str),
        duration_hours=float(duration_hours or 0),
        topic=topic.strip(),
    )
    db.add(session_obj)
    db.flush()

    for student_id in absent_ids:
        db.add(Attendance(session_id=session_obj.id, student_id=int(student_id)))

    db.flush()
    return session_obj


def compute_student_dashboard(db: OrmSession, student_id: int) -> dict[str, Any]:
    student = db.get(Student, student_id)
    if not student:
        raise ServiceError("Etudiant introuvable.")

    total_sessions = db.query(func.count(Session.id)).scalar() or 0
    absences = db.query(func.count(Attendance.id)).filter(Attendance.student_id == student_id).scalar() or 0
    absence_rate = (absences / total_sessions * 100) if total_sessions else 0

    weighted_sum = 0.0
    coeff_sum = 0.0
    for grade in student.grades:
        weighted_sum += grade.grade * grade.coefficient
        coeff_sum += grade.coefficient
    average = weighted_sum / coeff_sum if coeff_sum else 0

    return {
        "student": student,
        "absence_rate": round(absence_rate, 2),
        "average": round(average, 2),
        "absences": absences,
        "total_sessions": total_sessions,
    }


def generate_grade_template(db: OrmSession, course_code: str) -> bytes:
    if not db.get(Course, course_code):
        raise ServiceError("Cours invalide pour le template.")

    students = list_students(db)
    df = pd.DataFrame(
        [
            {
                "ID": s.id,
                "Nom": s.last_name,
                "Prenom": s.first_name,
                "Note": "",
                "Coefficient": 1,
            }
            for s in students
        ]
    )

    stream = BytesIO()
    with pd.ExcelWriter(stream, engine="openpyxl") as writer:
        df.to_excel(writer, index=False, sheet_name="notes")
    stream.seek(0)
    return stream.read()


def import_grades_from_dataframe(db: OrmSession, course_code: str, dataframe: pd.DataFrame) -> int:
    expected_columns = {"ID", "Note", "Coefficient"}
    if not expected_columns.issubset(set(dataframe.columns)):
        raise ServiceError("Colonnes requises manquantes: ID, Note, Coefficient.")

    if not db.get(Course, course_code):
        raise ServiceError("Cours introuvable pour l'import de notes.")

    imported = 0
    for _, row in dataframe.iterrows():
        student_id = row.get("ID")
        note = row.get("Note")
        coeff = row.get("Coefficient", 1)

        if pd.isna(student_id) or pd.isna(note):
            continue

        student = db.get(Student, int(student_id))
        if not student:
            continue

        existing = (
            db.query(Grade)
            .filter(Grade.student_id == int(student_id), Grade.course_code == course_code)
            .one_or_none()
        )

        if existing:
            existing.grade = float(note)
            existing.coefficient = float(coeff or 1)
        else:
            db.add(
                Grade(
                    student_id=int(student_id),
                    course_code=course_code,
                    grade=float(note),
                    coefficient=float(coeff or 1),
                )
            )
        imported += 1

    db.flush()
    return imported


def list_grades(db: OrmSession) -> list[dict[str, Any]]:
    grades = db.query(Grade).join(Student).join(Course).order_by(Course.code.asc()).all()
    rows = []
    for item in grades:
        rows.append(
            {
                "student_id": item.student_id,
                "student": f"{item.student.last_name} {item.student.first_name}",
                "course": item.course_code,
                "grade": item.grade,
                "coefficient": item.coefficient,
            }
        )
    return rows


def analytics_payload(db: OrmSession) -> dict[str, list[dict[str, Any]]]:
    grades = db.query(Grade).all()
    grade_rows = [{"course": g.course_code, "grade": g.grade} for g in grades]

    per_course = (
        db.query(Grade.course_code, func.avg(Grade.grade).label("avg_grade"))
        .group_by(Grade.course_code)
        .order_by(Grade.course_code.asc())
        .all()
    )
    avg_rows = [{"course": item.course_code, "avg_grade": float(item.avg_grade)} for item in per_course]
    return {"grades": grade_rows, "avg_course": avg_rows}
