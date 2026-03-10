from sqlalchemy import Column, Date, Float, ForeignKey, Integer, String, UniqueConstraint
from sqlalchemy.orm import relationship

from database import Base


class Student(Base):
    __tablename__ = "students"

    id = Column(Integer, primary_key=True, index=True)
    last_name = Column(String(120), nullable=False)
    first_name = Column(String(120), nullable=False)
    email = Column(String(255), unique=True, nullable=False)
    birth_date = Column(Date, nullable=True)

    grades = relationship("Grade", back_populates="student", cascade="all, delete-orphan")
    attendance_rows = relationship("Attendance", back_populates="student", cascade="all, delete-orphan")


class Course(Base):
    __tablename__ = "courses"

    code = Column(String(20), primary_key=True, index=True)
    label = Column(String(255), nullable=False)
    total_hours = Column(Float, nullable=False, default=0.0)
    teacher = Column(String(120), nullable=False)

    sessions = relationship("Session", back_populates="course", cascade="all, delete-orphan")
    grades = relationship("Grade", back_populates="course", cascade="all, delete-orphan")


class Session(Base):
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    course_code = Column(String(20), ForeignKey("courses.code", ondelete="CASCADE"), nullable=False)
    date = Column(Date, nullable=False)
    duration_hours = Column(Float, nullable=False, default=1.0)
    topic = Column(String(500), nullable=False)

    course = relationship("Course", back_populates="sessions")
    attendance_rows = relationship("Attendance", back_populates="session", cascade="all, delete-orphan")


class Attendance(Base):
    __tablename__ = "attendance"
    __table_args__ = (UniqueConstraint("session_id", "student_id", name="uq_attendance_session_student"),)

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(Integer, ForeignKey("sessions.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)

    session = relationship("Session", back_populates="attendance_rows")
    student = relationship("Student", back_populates="attendance_rows")


class Grade(Base):
    __tablename__ = "grades"
    __table_args__ = (UniqueConstraint("student_id", "course_code", name="uq_grade_student_course"),)

    id = Column(Integer, primary_key=True, index=True)
    student_id = Column(Integer, ForeignKey("students.id", ondelete="CASCADE"), nullable=False)
    course_code = Column(String(20), ForeignKey("courses.code", ondelete="CASCADE"), nullable=False)
    grade = Column(Float, nullable=False)
    coefficient = Column(Float, nullable=False, default=1.0)

    student = relationship("Student", back_populates="grades")
    course = relationship("Course", back_populates="grades")
