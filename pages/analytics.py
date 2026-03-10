from datetime import date, timedelta

import dash
import pandas as pd
import plotly.express as px
from dash import Input, Output, callback, dash_table, dcc, html

from database import get_session
from models import Attendance, Course, Grade, Session, Student


dash.register_page(__name__, path="/analytics", name="Analyse")


def _build_last_14_days_frame(sessions: list[Session]) -> pd.DataFrame:
    last_day = date.today()
    first_day = last_day - timedelta(days=13)
    all_days = pd.date_range(start=first_day, end=last_day, freq="D")

    if sessions:
        sessions_df = pd.DataFrame(
            [
                {
                    "date": s.date,
                    "duration": float(s.duration_hours or 0),
                }
                for s in sessions
                if s.date
            ]
        )
        sessions_df["date"] = pd.to_datetime(sessions_df["date"])
        aggregated = sessions_df.groupby("date", as_index=False).agg(
            sessions=("date", "size"),
            duration=("duration", "sum"),
        )
    else:
        demo_sessions = [4, 5, 4, 6, 8, 7, 6, 7, 8, 7, 6, 8, 9, 5]
        demo_duration = [6, 7, 6, 8, 11, 10, 9, 10, 11, 10, 9, 11, 12, 7]
        aggregated = pd.DataFrame(
            {
                "date": all_days,
                "sessions": demo_sessions,
                "duration": demo_duration,
            }
        )

    base = pd.DataFrame({"date": all_days})
    merged = base.merge(aggregated, on="date", how="left").fillna(0)
    merged["sessions"] = merged["sessions"].astype(int)
    merged["duration"] = merged["duration"].round(2)
    merged["label"] = merged["date"].dt.strftime("%d-%m")
    return merged


layout = html.Div(
    className="page fade-in",
    children=[
        html.Div(
            className="hero-card",
            children=[
                html.H2("Tableau de bord des statistiques", className="section-title"),
                html.P(
                    "Vue globale des performances: activite, repartition des cours, charge horaire et qualite academique.",
                    className="hero-subtitle",
                ),
                html.Div(className="btn-row", children=[html.Button("Actualiser", id="btn-analytics-refresh", className="btn btn-primary")]),
            ],
        ),
        html.Div(
            className="dashboard-grid",
            children=[
                html.Div(
                    className="card",
                    children=[
                        html.H3("Vue generale"),
                        html.Div(
                            className="kpi-grid compact-kpis",
                            children=[
                                html.Div(className="kpi-card", children=[html.H4("Seances"), html.P(id="kpi-sessions")]),
                                html.Div(className="kpi-card", children=[html.H4("Etudiants"), html.P(id="kpi-students")]),
                                html.Div(className="kpi-card", children=[html.H4("Nouvelles notes"), html.P(id="kpi-grades")]),
                            ],
                        ),
                        dcc.Graph(id="overview-graph", config={"displayModeBar": False}),
                    ],
                ),
                html.Div(className="card", children=[html.H3("Repartition des cours"), dcc.Graph(id="landing-donut", config={"displayModeBar": False})]),
                html.Div(className="card", children=[html.H3("Temps cumule"), dcc.Graph(id="time-area", config={"displayModeBar": False})]),
                html.Div(className="card", children=[html.H3("Repartition des absences"), dcc.Graph(id="exit-donut", config={"displayModeBar": False})]),
                html.Div(
                    className="card",
                    children=[
                        html.H3("Performance des cours"),
                        dash_table.DataTable(
                            id="performance-table",
                            columns=[
                                {"name": "Cours", "id": "course"},
                                {"name": "Seances", "id": "sessions"},
                                {"name": "Etudiants evalues", "id": "students"},
                                {"name": "Moyenne", "id": "avg_grade"},
                                {"name": "Charge horaire", "id": "duration"},
                            ],
                            data=[],
                            style_table={"overflowX": "auto"},
                            style_cell={"padding": "10px", "border": "none", "fontSize": "13px"},
                            style_header={"fontWeight": "bold"},
                        ),
                    ],
                ),
                html.Div(
                    className="card split-card",
                    children=[
                        html.Div(children=[html.H3("Profondeur"), dcc.Graph(id="depth-bar", config={"displayModeBar": False})]),
                        html.Div(children=[html.H3("Stabilite"), dcc.Graph(id="bounce-line", config={"displayModeBar": False})]),
                    ],
                ),
            ],
        ),
    ],
)


@callback(
    Output("kpi-sessions", "children"),
    Output("kpi-students", "children"),
    Output("kpi-grades", "children"),
    Output("overview-graph", "figure"),
    Output("landing-donut", "figure"),
    Output("time-area", "figure"),
    Output("exit-donut", "figure"),
    Output("performance-table", "data"),
    Output("depth-bar", "figure"),
    Output("bounce-line", "figure"),
    Input("btn-analytics-refresh", "n_clicks"),
)
def update_dashboard(_):
    with get_session() as db:
        sessions = db.query(Session).order_by(Session.date.asc()).all()
        courses = db.query(Course).order_by(Course.code.asc()).all()
        grades = db.query(Grade).all()
        students = db.query(Student).all()
        attendance_rows = db.query(Attendance).all()

    daily = _build_last_14_days_frame(sessions)

    sessions_total = len(sessions)
    students_total = len(students)
    grades_total = len(grades)

    overview = px.bar(
        daily,
        x="label",
        y="sessions",
        labels={"label": "Jour", "sessions": "Seances"},
        color_discrete_sequence=["#0ea5e9"],
    )
    overview.add_scatter(
        x=daily["label"],
        y=daily["duration"],
        mode="lines+markers",
        name="Charge horaire",
        line={"color": "#f97316", "width": 2},
    )
    overview.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20}, legend={"orientation": "h"})

    sessions_per_course = {}
    for item in sessions:
        sessions_per_course[item.course_code] = sessions_per_course.get(item.course_code, 0) + 1
    if not sessions_per_course:
        sessions_per_course = {"Cours A": 11, "Cours B": 9, "Cours C": 7, "Cours D": 5}

    landing_df = pd.DataFrame(
        {
            "course": list(sessions_per_course.keys()),
            "sessions": list(sessions_per_course.values()),
        }
    )
    landing = px.pie(landing_df, values="sessions", names="course", hole=0.62)
    landing.update_traces(textposition="outside", textinfo="label+percent")
    landing.update_layout(template="plotly_white", margin={"l": 10, "r": 10, "t": 10, "b": 10})

    time_chart = px.area(
        daily,
        x="label",
        y="duration",
        labels={"label": "Jour", "duration": "Heures"},
        color_discrete_sequence=["#f97316"],
    )
    time_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    absences_by_course = {}
    session_map = {s.id: s.course_code for s in sessions}
    for row in attendance_rows:
        course_code = session_map.get(row.session_id, "Autres")
        absences_by_course[course_code] = absences_by_course.get(course_code, 0) + 1
    if not absences_by_course:
        absences_by_course = {"Cours A": 9, "Cours B": 7, "Cours C": 4}

    exit_df = pd.DataFrame(
        {
            "course": list(absences_by_course.keys()),
            "absences": list(absences_by_course.values()),
        }
    )
    exit_chart = px.pie(exit_df, values="absences", names="course", hole=0.55, color_discrete_sequence=px.colors.sequential.Teal)
    exit_chart.update_layout(template="plotly_white", margin={"l": 10, "r": 10, "t": 10, "b": 10})

    perf_rows = []
    for course in courses:
        c_sessions = [s for s in sessions if s.course_code == course.code]
        c_grades = [g for g in grades if g.course_code == course.code]
        avg_grade = round(sum(g.grade for g in c_grades) / len(c_grades), 2) if c_grades else 0
        perf_rows.append(
            {
                "course": f"{course.code} - {course.label}",
                "sessions": len(c_sessions),
                "students": len({g.student_id for g in c_grades}),
                "avg_grade": avg_grade,
                "duration": round(sum(s.duration_hours or 0 for s in c_sessions), 2),
            }
        )

    if not perf_rows:
        perf_rows = [
            {"course": "Cours A", "sessions": 10, "students": 32, "avg_grade": 13.6, "duration": 20.0},
            {"course": "Cours B", "sessions": 8, "students": 28, "avg_grade": 12.9, "duration": 16.0},
            {"course": "Cours C", "sessions": 7, "students": 25, "avg_grade": 14.1, "duration": 14.0},
        ]

    depth_df = pd.DataFrame(perf_rows)
    depth_chart = px.bar(
        depth_df,
        x="course",
        y="sessions",
        labels={"course": "Cours", "sessions": "Seances"},
        color_discrete_sequence=["#06b6d4"],
    )
    depth_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20}, xaxis={"tickangle": -15})

    bounce_df = pd.DataFrame(perf_rows)
    bounce_df["stability"] = (20 - bounce_df["avg_grade"]).clip(lower=0)
    bounce_chart = px.line(
        bounce_df,
        x="course",
        y="stability",
        markers=True,
        labels={"course": "Cours", "stability": "Indice"},
        color_discrete_sequence=["#f97316"],
    )
    bounce_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    return (
        f"{sessions_total}",
        f"{students_total}",
        f"{grades_total}",
        overview,
        landing,
        time_chart,
        exit_chart,
        perf_rows,
        depth_chart,
        bounce_chart,
    )
