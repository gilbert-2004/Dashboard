from datetime import date

import dash
from dash import Input, Output, State, callback, dash_table, dcc, html

from database import get_session
from services import ServiceError, create_session_with_attendance, list_courses, list_sessions, list_students


dash.register_page(__name__, path="/sessions", name="Seances & Presences")

layout = html.Div(
    className="page fade-in",
    children=[
        html.H2("Cahier de Texte & Presences", className="section-title"),
        html.Div(
            className="card",
            children=[
                dcc.Dropdown(id="session-course", placeholder="Selectionner un cours"),
                dcc.DatePickerSingle(id="session-date", date=date.today().isoformat(), className="input"),
                dcc.Input(id="session-duration", type="number", value=2, placeholder="Duree (h)", className="input"),
                dcc.Textarea(id="session-topic", placeholder="Theme aborde", className="textarea"),
                html.H4("Etudiants absents"),
                dcc.Checklist(id="absent-checklist", className="checklist"),
                html.Button("Enregistrer la seance", id="btn-session-save", className="btn btn-primary"),
                html.Div(id="session-feedback", className="feedback"),
            ],
        ),
        html.Div(
            className="card",
            children=[
                html.Div(className="row-inline", children=[
                    dcc.Dropdown(id="history-course-filter", placeholder="Filtrer par cours"),
                    dcc.Dropdown(
                        id="history-sort",
                        options=[
                            {"label": "Date", "value": "date"},
                            {"label": "Cours", "value": "course"},
                        ],
                        value="date",
                        clearable=False,
                    ),
                    html.Button("Actualiser l'historique", id="btn-session-refresh", className="btn"),
                ]),
                dash_table.DataTable(
                    id="session-table",
                    columns=[
                        {"name": "ID", "id": "id"},
                        {"name": "Cours", "id": "course_code"},
                        {"name": "Date", "id": "date"},
                        {"name": "Duree", "id": "duration_hours"},
                        {"name": "Theme", "id": "topic"},
                    ],
                    data=[],
                    style_table={"overflowX": "auto"},
                    style_cell={"padding": "10px", "border": "none"},
                    style_header={"fontWeight": "bold"},
                ),
            ],
        ),
    ],
)


@callback(
    Output("session-course", "options"),
    Output("history-course-filter", "options"),
    Input("btn-session-refresh", "n_clicks"),
    Input("btn-session-save", "n_clicks"),
)
def load_course_options(*_):
    with get_session() as db:
        options = [{"label": f"{c.code} - {c.label}", "value": c.code} for c in list_courses(db)]
        return options, options


@callback(
    Output("absent-checklist", "options"),
    Input("session-course", "value"),
)
def build_absence_checklist(_):
    with get_session() as db:
        students = list_students(db)
        return [{"label": f"{s.last_name} {s.first_name} (ID:{s.id})", "value": s.id} for s in students]


@callback(
    Output("session-feedback", "children"),
    Input("btn-session-save", "n_clicks"),
    State("session-course", "value"),
    State("session-date", "date"),
    State("session-duration", "value"),
    State("session-topic", "value"),
    State("absent-checklist", "value"),
    prevent_initial_call=True,
)
def save_session(_, course_code, date_value, duration, topic, absent_ids):
    try:
        with get_session() as db:
            create_session_with_attendance(
                db,
                course_code=course_code,
                date_str=date_value,
                duration_hours=duration or 0,
                topic=topic,
                absent_ids=absent_ids or [],
            )
        return "Seance enregistree avec succes."
    except ServiceError as exc:
        return str(exc)


@callback(
    Output("session-table", "data"),
    Input("btn-session-refresh", "n_clicks"),
    Input("btn-session-save", "n_clicks"),
    State("history-course-filter", "value"),
    State("history-sort", "value"),
)
def refresh_session_history(_, __, course_filter, sort_value):
    with get_session() as db:
        sessions = list_sessions(db, course_filter, sort_value or "date")
        return [
            {
                "id": s.id,
                "course_code": s.course_code,
                "date": s.date.isoformat(),
                "duration_hours": s.duration_hours,
                "topic": s.topic,
            }
            for s in sessions
        ]
