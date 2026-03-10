import dash
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from dash import Input, Output, callback, dash_table, dcc, html

from database import get_session
from models import Attendance, Course, Grade, Session, Student


dash.register_page(__name__, path="/analytics", name="Analyse")


def _empty_figure(title: str) -> go.Figure:
    fig = go.Figure()
    fig.add_annotation(
        text="Aucune donnee disponible",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
        font={"size": 14},
    )
    fig.update_layout(
        title=title,
        template="plotly_white",
        margin={"l": 20, "r": 20, "t": 50, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )
    return fig


def _demo_grade_df() -> pd.DataFrame:
    return pd.DataFrame(
        [
            {"course": "MATH101", "grade": 14.5},
            {"course": "MATH101", "grade": 11.0},
            {"course": "MATH101", "grade": 16.0},
            {"course": "INFO201", "grade": 12.0},
            {"course": "INFO201", "grade": 15.5},
            {"course": "INFO201", "grade": 13.0},
            {"course": "STAT102", "grade": 10.5},
            {"course": "STAT102", "grade": 14.0},
            {"course": "STAT102", "grade": 17.0},
        ]
    )


layout = html.Div(
    className="page fade-in",
    children=[
        html.Div(
            className="hero-card",
            children=[
                html.H2("Analyse academique", className="section-title"),
                html.P(
                    "Vue claire avec 4 graphiques utiles: notes, moyennes, activite des seances et absences.",
                    className="hero-subtitle",
                ),
                html.Div(className="btn-row", children=[html.Button("Actualiser", id="btn-analytics-refresh", className="btn btn-primary")]),
            ],
        ),
        html.Div(
            className="kpi-grid compact-kpis",
            children=[
                html.Div(className="kpi-card", children=[html.H4("Seances"), html.P(id="kpi-sessions")]),
                html.Div(className="kpi-card", children=[html.H4("Etudiants"), html.P(id="kpi-students")]),
                html.Div(className="kpi-card", children=[html.H4("Notes"), html.P(id="kpi-grades")]),
            ],
        ),
        html.Div(
            className="chart-grid",
            children=[
                html.Div(className="card", children=[html.H3("Distribution des notes"), dcc.Graph(id="grades-hist", config={"displayModeBar": False})]),
                html.Div(className="card", children=[html.H3("Moyenne par cours"), dcc.Graph(id="avg-course-chart", config={"displayModeBar": False})]),
                html.Div(className="card", children=[html.H3("Evolution des seances"), dcc.Graph(id="sessions-trend-chart", config={"displayModeBar": False})]),
                html.Div(className="card", children=[html.H3("Absences par cours"), dcc.Graph(id="absences-course-chart", config={"displayModeBar": False})]),
            ],
        ),
        html.Div(
            className="card",
            children=[
                html.H3("Synthese par cours"),
                dash_table.DataTable(
                    id="performance-table",
                    columns=[
                        {"name": "Cours", "id": "course"},
                        {"name": "Seances", "id": "sessions"},
                        {"name": "Etudiants evalues", "id": "students"},
                        {"name": "Moyenne", "id": "avg_grade"},
                    ],
                    data=[],
                    style_table={"overflowX": "auto"},
                    style_cell={"padding": "10px", "border": "none", "fontSize": "13px"},
                    style_header={"fontWeight": "bold"},
                ),
            ],
        ),
    ],
)


@callback(
    Output("kpi-sessions", "children"),
    Output("kpi-students", "children"),
    Output("kpi-grades", "children"),
    Output("grades-hist", "figure"),
    Output("avg-course-chart", "figure"),
    Output("sessions-trend-chart", "figure"),
    Output("absences-course-chart", "figure"),
    Output("performance-table", "data"),
    Input("btn-analytics-refresh", "n_clicks"),
)
def update_dashboard(_):
    with get_session() as db:
        sessions = db.query(Session).all()
        courses = db.query(Course).order_by(Course.code.asc()).all()
        grades = db.query(Grade).all()
        students = db.query(Student).all()
        attendance_rows = db.query(Attendance).all()

    sessions_total = len(sessions)
    students_total = len(students)
    grades_total = len(grades)

    grade_df = pd.DataFrame([{"course": g.course_code, "grade": float(g.grade)} for g in grades]) if grades else _demo_grade_df()
    hist_chart = px.histogram(
        grade_df,
        x="grade",
        nbins=10,
        labels={"grade": "Note"},
        color_discrete_sequence=["#0f766e"],
    )
    hist_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    avg_df = grade_df.groupby("course", as_index=False).agg(avg_grade=("grade", "mean"))
    avg_df["avg_grade"] = avg_df["avg_grade"].round(2)
    avg_chart = px.bar(
        avg_df,
        x="course",
        y="avg_grade",
        labels={"course": "Cours", "avg_grade": "Moyenne"},
        color_discrete_sequence=["#f59e0b"],
    )
    avg_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    if sessions:
        sessions_df = pd.DataFrame([{"date": s.date, "count": 1} for s in sessions if s.date])
        if not sessions_df.empty:
            sessions_df["date"] = pd.to_datetime(sessions_df["date"])
            trend_df = sessions_df.groupby("date", as_index=False).agg(sessions=("count", "sum"))
            trend_chart = px.line(
                trend_df,
                x="date",
                y="sessions",
                markers=True,
                labels={"date": "Date", "sessions": "Nombre de seances"},
                color_discrete_sequence=["#14b8a6"],
            )
            trend_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})
        else:
            trend_chart = _empty_figure("Evolution des seances")
    else:
        trend_df = pd.DataFrame(
            {
                "date": pd.date_range(end=pd.Timestamp.today().normalize(), periods=7, freq="D"),
                "sessions": [2, 3, 2, 4, 3, 5, 4],
            }
        )
        trend_chart = px.line(
            trend_df,
            x="date",
            y="sessions",
            markers=True,
            labels={"date": "Date", "sessions": "Nombre de seances"},
            color_discrete_sequence=["#14b8a6"],
        )
        trend_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    if attendance_rows and sessions:
        session_map = {s.id: s.course_code for s in sessions}
        absence_agg: dict[str, int] = {}
        for row in attendance_rows:
            code = session_map.get(row.session_id)
            if not code:
                continue
            absence_agg[code] = absence_agg.get(code, 0) + 1

        if absence_agg:
            absence_df = pd.DataFrame(
                {
                    "course": list(absence_agg.keys()),
                    "absences": list(absence_agg.values()),
                }
            )
            absence_chart = px.bar(
                absence_df,
                x="course",
                y="absences",
                labels={"course": "Cours", "absences": "Absences"},
                color_discrete_sequence=["#ef4444"],
            )
            absence_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})
        else:
            absence_chart = _empty_figure("Absences par cours")
    else:
        absence_df = pd.DataFrame(
            {
                "course": ["MATH101", "INFO201", "STAT102"],
                "absences": [3, 2, 4],
            }
        )
        absence_chart = px.bar(
            absence_df,
            x="course",
            y="absences",
            labels={"course": "Cours", "absences": "Absences"},
            color_discrete_sequence=["#ef4444"],
        )
        absence_chart.update_layout(template="plotly_white", margin={"l": 20, "r": 20, "t": 20, "b": 20})

    perf_rows = []
    if courses:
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
                }
            )
    else:
        perf_rows = [
            {"course": "MATH101 - Analyse mathematique", "sessions": 8, "students": 26, "avg_grade": 13.8},
            {"course": "INFO201 - Programmation Python", "sessions": 7, "students": 24, "avg_grade": 14.2},
            {"course": "STAT102 - Statistiques", "sessions": 6, "students": 22, "avg_grade": 12.9},
        ]

    return (
        f"{sessions_total}",
        f"{students_total}",
        f"{grades_total}",
        hist_chart,
        avg_chart,
        trend_chart,
        absence_chart,
        perf_rows,
    )
