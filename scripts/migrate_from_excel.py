import argparse

import pandas as pd

from database import get_session, init_db
from models import Attendance, Course, Grade, Session, Student
from services import ServiceError, parse_date


# Mapping tolerant aux anciens fichiers Excel.
SHEET_MAP = {
    "students": "Students",
    "courses": "Courses",
    "sessions": "Sessions",
    "attendance": "Attendance",
    "grades": "Grades",
}


def read_sheet(file_path: str, sheet_name: str) -> pd.DataFrame:
    try:
        return pd.read_excel(file_path, sheet_name=sheet_name)
    except Exception:
        return pd.DataFrame()


def migrate(file_path: str):
    init_db()

    students_df = read_sheet(file_path, SHEET_MAP["students"])
    courses_df = read_sheet(file_path, SHEET_MAP["courses"])
    sessions_df = read_sheet(file_path, SHEET_MAP["sessions"])
    attendance_df = read_sheet(file_path, SHEET_MAP["attendance"])
    grades_df = read_sheet(file_path, SHEET_MAP["grades"])

    with get_session() as db:
        for _, row in students_df.iterrows():
            if pd.isna(row.get("ID")):
                continue
            student = db.get(Student, int(row.get("ID"))) or Student(id=int(row.get("ID")))
            student.last_name = str(row.get("Nom", "")).strip()
            student.first_name = str(row.get("Prenom", "")).strip()
            student.email = str(row.get("Email", f"student{student.id}@sga.local")).strip().lower()
            raw_birth = row.get("Date de naissance")
            student.birth_date = parse_date(str(raw_birth)[:10]) if pd.notna(raw_birth) else None
            db.add(student)

        for _, row in courses_df.iterrows():
            code = str(row.get("Code", "")).strip().upper()
            if not code:
                continue
            course = db.get(Course, code) or Course(code=code)
            course.label = str(row.get("Libelle", "")).strip()
            course.total_hours = float(row.get("Volume horaire total", 0) or 0)
            course.teacher = str(row.get("Enseignant", "")).strip()
            db.add(course)

        for _, row in sessions_df.iterrows():
            if pd.isna(row.get("ID")):
                continue
            session_obj = db.get(Session, int(row.get("ID"))) or Session(id=int(row.get("ID")))
            session_obj.course_code = str(row.get("ID_Course", "")).strip().upper()
            raw_date = row.get("Date")
            session_obj.date = parse_date(str(raw_date)[:10]) if pd.notna(raw_date) else None
            session_obj.duration_hours = float(row.get("Duree (h)", 0) or 0)
            session_obj.topic = str(row.get("Theme aborde", "")).strip()
            db.add(session_obj)

        for _, row in attendance_df.iterrows():
            sid = row.get("ID_Session")
            stid = row.get("ID_Student")
            if pd.isna(sid) or pd.isna(stid):
                continue
            exists = (
                db.query(Attendance)
                .filter(Attendance.session_id == int(sid), Attendance.student_id == int(stid))
                .one_or_none()
            )
            if not exists:
                db.add(Attendance(session_id=int(sid), student_id=int(stid)))

        for _, row in grades_df.iterrows():
            sid = row.get("ID_Student")
            code = str(row.get("ID_Course", "")).strip().upper()
            note = row.get("Note")
            coeff = row.get("Coefficient", 1)
            if pd.isna(sid) or not code or pd.isna(note):
                continue
            exists = (
                db.query(Grade)
                .filter(Grade.student_id == int(sid), Grade.course_code == code)
                .one_or_none()
            )
            if exists:
                exists.grade = float(note)
                exists.coefficient = float(coeff or 1)
            else:
                db.add(Grade(student_id=int(sid), course_code=code, grade=float(note), coefficient=float(coeff or 1)))

    print("Migration terminee avec succes.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Migration des donnees Excel vers SQL")
    parser.add_argument("excel_path", help="Chemin du fichier Excel source")
    args = parser.parse_args()

    try:
        migrate(args.excel_path)
    except ServiceError as exc:
        print(f"Erreur de migration: {exc}")
