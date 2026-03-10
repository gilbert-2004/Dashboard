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

    total_hours = db.query(func.coalesce(func.sum(Session.duration_hours), 0.0)).scalar() or 0.0
    absence_hours = (
        db.query(func.coalesce(func.sum(Session.duration_hours), 0.0))
        .join(Attendance, Attendance.session_id == Session.id)
        .filter(Attendance.student_id == student_id)
        .scalar()
        or 0.0
    )
    presence_hours = max(float(total_hours) - float(absence_hours), 0.0)

    weighted_sum = 0.0
    coeff_sum = 0.0
    module_rows = []
    for grade in student.grades:
        weighted_sum += grade.grade * grade.coefficient
        coeff_sum += grade.coefficient
        module_rows.append(
            {
                "course_code": grade.course_code,
                "course_label": grade.course.label if grade.course else grade.course_code,
                "grade": round(float(grade.grade), 2),
                "coefficient": round(float(grade.coefficient), 2),
                "progress_pct": round(min(max((float(grade.grade) / 20.0) * 100.0, 0.0), 100.0), 1),
            }
        )
    average = weighted_sum / coeff_sum if coeff_sum else 0

    return {
        "student": student,
        "absence_rate": round(absence_rate, 2),
        "average": round(average, 2),
        "absences": absences,
        "total_sessions": total_sessions,
        "absence_hours": round(float(absence_hours), 2),
        "presence_hours": round(float(presence_hours), 2),
        "total_hours": round(float(total_hours), 2),
        "module_rows": module_rows,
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


def import_historical_workbook(db: OrmSession, workbook_sheets: dict[str, pd.DataFrame]) -> dict[str, Any]:
    if not workbook_sheets:
        raise ServiceError("Le classeur Excel est vide.")

    sheet_aliases = {
        "students": ["students", "etudiants"],
        "courses": ["courses", "cours"],
        "sessions": ["sessions", "seances"],
        "attendance": ["attendance", "presences", "absences"],
        "grades": ["grades", "notes"],
    }
    canonical_names = {
        "students": "Students",
        "courses": "Courses",
        "sessions": "Sessions",
        "attendance": "Attendance",
        "grades": "Grades",
    }

    normalized = {str(name).strip().lower(): df for name, df in workbook_sheets.items()}

    resolved_sheets: dict[str, pd.DataFrame] = {}
    missing_sheets: list[str] = []
    for key, aliases in sheet_aliases.items():
        found = None
        for alias in aliases:
            if alias in normalized:
                found = normalized[alias]
                break
        if found is None:
            missing_sheets.append(canonical_names[key])
            found = pd.DataFrame()
        resolved_sheets[key] = found

    stats: dict[str, dict[str, int]] = {
        key: {"inserted": 0, "updated": 0, "skipped": 0, "errors": 0} for key in sheet_aliases
    }
    error_samples: list[str] = []

    def push_error(sheet_key: str, row_idx: int, message: str):
        stats[sheet_key]["errors"] += 1
        if len(error_samples) < 12:
            error_samples.append(f"{canonical_names[sheet_key]} (ligne {row_idx}): {message}")

    def parse_excel_date(value: Any) -> date | None:
        if pd.isna(value):
            return None
        if isinstance(value, datetime):
            return value.date()
        if isinstance(value, date):
            return value
        return parse_date(str(value)[:10])

    students_df = resolved_sheets["students"]
    for idx, row in students_df.iterrows():
        row_num = int(idx) + 2
        raw_id = row.get("ID")
        if pd.isna(raw_id):
            stats["students"]["skipped"] += 1
            continue

        try:
            student_id = int(raw_id)
            last_name = str(row.get("Nom", "")).strip()
            first_name = str(row.get("Prenom", "")).strip()
            email_raw = row.get("Email")
            email = str(email_raw).strip().lower() if pd.notna(email_raw) else f"student{student_id}@sga.local"
            birth_date = parse_excel_date(row.get("Date de naissance"))

            if not last_name or not first_name:
                stats["students"]["skipped"] += 1
                continue

            duplicate_email = (
                db.query(Student)
                .filter(Student.email == email, Student.id != student_id)
                .one_or_none()
            )
            if duplicate_email:
                push_error("students", row_num, f"email deja utilise ({email})")
                continue

            student = db.get(Student, student_id)
            if student:
                stats["students"]["updated"] += 1
            else:
                student = Student(id=student_id)
                stats["students"]["inserted"] += 1

            student.last_name = last_name
            student.first_name = first_name
            student.email = email
            student.birth_date = birth_date
            db.add(student)
        except ServiceError as exc:
            push_error("students", row_num, str(exc))
        except Exception as exc:
            push_error("students", row_num, f"ligne invalide ({exc})")

    courses_df = resolved_sheets["courses"]
    for idx, row in courses_df.iterrows():
        row_num = int(idx) + 2
        code = str(row.get("Code", "")).strip().upper()
        if not code:
            stats["courses"]["skipped"] += 1
            continue

        try:
            label = str(row.get("Libelle", "")).strip()
            teacher = str(row.get("Enseignant", "")).strip()
            total_hours = float(row.get("Volume horaire total", 0) or 0)

            if not label or not teacher:
                stats["courses"]["skipped"] += 1
                continue

            course = db.get(Course, code)
            if course:
                stats["courses"]["updated"] += 1
            else:
                course = Course(code=code)
                stats["courses"]["inserted"] += 1

            course.label = label
            course.total_hours = total_hours
            course.teacher = teacher
            db.add(course)
        except Exception as exc:
            push_error("courses", row_num, f"ligne invalide ({exc})")

    sessions_df = resolved_sheets["sessions"]
    for idx, row in sessions_df.iterrows():
        row_num = int(idx) + 2
        raw_id = row.get("ID")
        if pd.isna(raw_id):
            stats["sessions"]["skipped"] += 1
            continue

        try:
            session_id = int(raw_id)
            course_code = str(row.get("ID_Course", "")).strip().upper()
            date_value = parse_excel_date(row.get("Date"))
            duration_hours = float(row.get("Duree (h)", 0) or 0)
            topic = str(row.get("Theme aborde", "")).strip()

            if not course_code or not date_value or not topic:
                stats["sessions"]["skipped"] += 1
                continue
            if not db.get(Course, course_code):
                push_error("sessions", row_num, f"cours inexistant ({course_code})")
                continue

            session_obj = db.get(Session, session_id)
            if session_obj:
                stats["sessions"]["updated"] += 1
            else:
                session_obj = Session(id=session_id)
                stats["sessions"]["inserted"] += 1

            session_obj.course_code = course_code
            session_obj.date = date_value
            session_obj.duration_hours = duration_hours
            session_obj.topic = topic
            db.add(session_obj)
        except ServiceError as exc:
            push_error("sessions", row_num, str(exc))
        except Exception as exc:
            push_error("sessions", row_num, f"ligne invalide ({exc})")

    attendance_df = resolved_sheets["attendance"]
    for idx, row in attendance_df.iterrows():
        row_num = int(idx) + 2
        raw_session_id = row.get("ID_Session")
        raw_student_id = row.get("ID_Student")
        if pd.isna(raw_session_id) or pd.isna(raw_student_id):
            stats["attendance"]["skipped"] += 1
            continue

        try:
            session_id = int(raw_session_id)
            student_id = int(raw_student_id)

            if not db.get(Session, session_id) or not db.get(Student, student_id):
                push_error("attendance", row_num, "session ou etudiant introuvable")
                continue

            existing = (
                db.query(Attendance)
                .filter(Attendance.session_id == session_id, Attendance.student_id == student_id)
                .one_or_none()
            )
            if existing:
                stats["attendance"]["updated"] += 1
                continue

            db.add(Attendance(session_id=session_id, student_id=student_id))
            stats["attendance"]["inserted"] += 1
        except Exception as exc:
            push_error("attendance", row_num, f"ligne invalide ({exc})")

    grades_df = resolved_sheets["grades"]
    for idx, row in grades_df.iterrows():
        row_num = int(idx) + 2
        raw_student_id = row.get("ID_Student")
        course_code = str(row.get("ID_Course", "")).strip().upper()
        raw_note = row.get("Note")
        if pd.isna(raw_student_id) or not course_code or pd.isna(raw_note):
            stats["grades"]["skipped"] += 1
            continue

        try:
            student_id = int(raw_student_id)
            note = float(raw_note)
            coeff = float(row.get("Coefficient", 1) or 1)

            if not db.get(Student, student_id) or not db.get(Course, course_code):
                push_error("grades", row_num, "cours ou etudiant introuvable")
                continue

            existing = (
                db.query(Grade)
                .filter(Grade.student_id == student_id, Grade.course_code == course_code)
                .one_or_none()
            )

            if existing:
                existing.grade = note
                existing.coefficient = coeff
                stats["grades"]["updated"] += 1
            else:
                db.add(Grade(student_id=student_id, course_code=course_code, grade=note, coefficient=coeff))
                stats["grades"]["inserted"] += 1
        except Exception as exc:
            push_error("grades", row_num, f"ligne invalide ({exc})")

    db.flush()

    summary_rows = []
    totals = {"processed": 0, "inserted": 0, "updated": 0, "skipped": 0, "errors": 0}
    for key in ["students", "courses", "sessions", "attendance", "grades"]:
        sheet_stats = stats[key]
        processed = sheet_stats["inserted"] + sheet_stats["updated"] + sheet_stats["skipped"] + sheet_stats["errors"]
        summary_rows.append(
            {
                "sheet": canonical_names[key],
                "inserted": sheet_stats["inserted"],
                "updated": sheet_stats["updated"],
                "skipped": sheet_stats["skipped"],
                "errors": sheet_stats["errors"],
                "processed": processed,
            }
        )
        totals["processed"] += processed
        totals["inserted"] += sheet_stats["inserted"]
        totals["updated"] += sheet_stats["updated"]
        totals["skipped"] += sheet_stats["skipped"]
        totals["errors"] += sheet_stats["errors"]

    return {
        "summary_rows": summary_rows,
        "totals": totals,
        "missing_sheets": missing_sheets,
        "error_samples": error_samples,
    }


def generate_historical_template_workbook() -> bytes:
    students_df = pd.DataFrame(
        [
            {
                "ID": 1001,
                "Nom": "Diallo",
                "Prenom": "Aminata",
                "Email": "aminata.diallo@sga.local",
                "Date de naissance": "2004-02-15",
            },
            {
                "ID": 1002,
                "Nom": "Kone",
                "Prenom": "Moussa",
                "Email": "moussa.kone@sga.local",
                "Date de naissance": "2003-11-30",
            },
            {
                "ID": 1003,
                "Nom": "Traore",
                "Prenom": "Fatou",
                "Email": "fatou.traore@sga.local",
                "Date de naissance": "2004-07-09",
            },
        ]
    )

    courses_df = pd.DataFrame(
        [
            {
                "Code": "MATH101",
                "Libelle": "Analyse mathematique",
                "Volume horaire total": 42,
                "Enseignant": "Dr Coulibaly",
            },
            {
                "Code": "INFO201",
                "Libelle": "Programmation Python",
                "Volume horaire total": 36,
                "Enseignant": "Mme Keita",
            },
        ]
    )

    sessions_df = pd.DataFrame(
        [
            {
                "ID": 501,
                "ID_Course": "MATH101",
                "Date": "2026-01-12",
                "Duree (h)": 2,
                "Theme aborde": "Derivees et applications",
            },
            {
                "ID": 502,
                "ID_Course": "INFO201",
                "Date": "2026-01-14",
                "Duree (h)": 3,
                "Theme aborde": "Structures de donnees en Python",
            },
        ]
    )

    attendance_df = pd.DataFrame(
        [
            {"ID_Session": 501, "ID_Student": 1002},
            {"ID_Session": 502, "ID_Student": 1003},
        ]
    )

    grades_df = pd.DataFrame(
        [
            {"ID_Student": 1001, "ID_Course": "MATH101", "Note": 15.5, "Coefficient": 2},
            {"ID_Student": 1002, "ID_Course": "MATH101", "Note": 12.0, "Coefficient": 2},
            {"ID_Student": 1003, "ID_Course": "INFO201", "Note": 17.0, "Coefficient": 1},
        ]
    )

    stream = BytesIO()
    with pd.ExcelWriter(stream, engine="openpyxl") as writer:
        students_df.to_excel(writer, index=False, sheet_name="Students")
        courses_df.to_excel(writer, index=False, sheet_name="Courses")
        sessions_df.to_excel(writer, index=False, sheet_name="Sessions")
        attendance_df.to_excel(writer, index=False, sheet_name="Attendance")
        grades_df.to_excel(writer, index=False, sheet_name="Grades")
    stream.seek(0)
    return stream.read()


def generate_student_bulletin_pdf(db: OrmSession, student_id: int) -> bytes:
    student = db.get(Student, int(student_id))
    if not student:
        raise ServiceError("Etudiant introuvable pour export PDF.")

    dashboard = compute_student_dashboard(db, int(student_id))
    grades = (
        db.query(Grade)
        .join(Course, Course.code == Grade.course_code)
        .filter(Grade.student_id == int(student_id))
        .order_by(Grade.course_code.asc())
        .all()
    )

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except Exception as exc:
        raise ServiceError("La dependance reportlab est requise pour exporter le PDF.") from exc

    stream = BytesIO()
    c = canvas.Canvas(stream, pagesize=A4)
    width, height = A4
    y = height - 50

    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, "Bulletin Etudiant - SGA")
    y -= 30

    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Etudiant: {student.last_name} {student.first_name} (ID: {student.id})")
    y -= 18
    c.drawString(50, y, f"Email: {student.email}")
    y -= 18
    c.drawString(50, y, f"Date de naissance: {student.birth_date.isoformat() if student.birth_date else '-'}")
    y -= 24

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Indicateurs")
    y -= 18
    c.setFont("Helvetica", 11)
    c.drawString(50, y, f"Moyenne generale: {dashboard['average']}/20")
    y -= 16
    c.drawString(50, y, f"Taux d'absenteisme: {dashboard['absence_rate']}% ({dashboard['absences']}/{dashboard['total_sessions']})")
    y -= 26

    c.setFont("Helvetica-Bold", 12)
    c.drawString(50, y, "Notes par cours")
    y -= 18
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Cours")
    c.drawString(280, y, "Note")
    c.drawString(350, y, "Coeff")
    c.drawString(430, y, "Pondere")
    y -= 14
    c.line(50, y, 545, y)
    y -= 12

    c.setFont("Helvetica", 10)
    weighted_sum = 0.0
    coeff_sum = 0.0
    if not grades:
        c.drawString(50, y, "Aucune note enregistree.")
        y -= 18
    else:
        for grade in grades:
            weighted = grade.grade * grade.coefficient
            weighted_sum += weighted
            coeff_sum += grade.coefficient
            c.drawString(50, y, f"{grade.course_code} - {grade.course.label}")
            c.drawString(280, y, f"{grade.grade:.2f}")
            c.drawString(350, y, f"{grade.coefficient:.2f}")
            c.drawString(430, y, f"{weighted:.2f}")
            y -= 16
            if y < 90:
                c.showPage()
                y = height - 50
                c.setFont("Helvetica", 10)

    final_average = (weighted_sum / coeff_sum) if coeff_sum else 0.0
    y -= 8
    c.line(50, y, 545, y)
    y -= 18
    c.setFont("Helvetica-Bold", 11)
    c.drawString(50, y, f"Moyenne ponderee finale: {final_average:.2f}/20")

    c.showPage()
    c.save()
    stream.seek(0)
    return stream.read()


def generate_attendance_report_pdf(db: OrmSession, course_code: str | None = None) -> bytes:
    query = db.query(Session)
    if course_code:
        query = query.filter(Session.course_code == course_code.strip().upper())
    sessions = query.order_by(Session.date.asc()).all()

    if not sessions:
        raise ServiceError("Aucune seance disponible pour le rapport PDF.")

    try:
        from reportlab.lib.pagesizes import A4
        from reportlab.pdfgen import canvas
    except Exception as exc:
        raise ServiceError("La dependance reportlab est requise pour exporter le PDF.") from exc

    stream = BytesIO()
    c = canvas.Canvas(stream, pagesize=A4)
    width, height = A4
    y = height - 50

    title = "Rapport de Presences - SGA"
    if course_code:
        title += f" ({course_code.strip().upper()})"

    c.setFont("Helvetica-Bold", 16)
    c.drawString(50, y, title)
    y -= 30

    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, "Date")
    c.drawString(120, y, "Cours")
    c.drawString(250, y, "Theme")
    c.drawString(470, y, "Absents")
    y -= 14
    c.line(50, y, 545, y)
    y -= 12

    c.setFont("Helvetica", 10)
    for item in sessions:
        absent_count = len(item.attendance_rows)
        topic = item.topic if len(item.topic) <= 38 else f"{item.topic[:35]}..."

        c.drawString(50, y, item.date.isoformat())
        c.drawString(120, y, item.course_code)
        c.drawString(250, y, topic)
        c.drawString(470, y, str(absent_count))
        y -= 16

        if y < 70:
            c.showPage()
            y = height - 50
            c.setFont("Helvetica", 10)

    c.showPage()
    c.save()
    stream.seek(0)
    return stream.read()
