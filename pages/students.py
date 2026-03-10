import dash
import plotly.express as px
import plotly.graph_objects as go
from plotly.subplots import make_subplots
from dash import Input, Output, State, callback, dash_table, dcc, html

from database import get_session
from excel_utils import decode_uploaded_excel
from services import (
    ServiceError,
    add_or_update_student,
    compute_student_dashboard,
    delete_student,
    generate_student_bulletin_pdf,
    generate_grade_template,
    import_grades_from_dataframe,
    list_courses,
    list_grades,
    list_students,
)


dash.register_page(__name__, path="/students", name="Etudiants & Notes")

layout = html.Div(
    className="page fade-in",
    children=[
        html.H2("Etudiants & Evaluations", className="section-title"),
        html.Div(
            className="card",
            children=[
                html.H3("Fiche Etudiant"),
                html.Div(className="form-grid", children=[
                    dcc.Input(id="student-id", type="number", placeholder="ID (laisser vide pour creation)", className="input"),
                    dcc.Input(id="student-last", placeholder="Nom", className="input"),
                    dcc.Input(id="student-first", placeholder="Prenom", className="input"),
                    dcc.Input(id="student-email", placeholder="Email", className="input"),
                    dcc.Input(id="student-birth", type="text", placeholder="Date de naissance YYYY-MM-DD", className="input"),
                ]),
                html.Div(className="btn-row", children=[
                    html.Button("Ajouter / Modifier", id="btn-student-save", className="btn btn-primary"),
                    html.Button("Supprimer", id="btn-student-delete", className="btn btn-danger"),
                ]),
                html.Div(id="student-feedback", className="feedback"),
            ],
        ),
        html.Div(
            className="card",
            children=[
                html.H3("Tableau de bord etudiant"),
                dcc.Dropdown(id="dashboard-student", placeholder="Choisir un etudiant"),
                html.Div(
                    className="btn-row",
                    children=[
                        html.Button("Exporter bulletin PDF", id="btn-export-student-pdf", className="btn btn-secondary"),
                    ],
                ),
                dcc.Download(id="download-student-pdf"),
                html.Div(id="dashboard-content", className="kpi-grid"),
                html.Div(
                    className="chart-grid",
                    children=[
                        html.Div(className="card", children=[html.H4("Notes par matiere"), dcc.Graph(id="student-notes-progress-chart", config={"displayModeBar": False})]),
                        html.Div(className="card", children=[html.H4("Heures presence / absence"), dcc.Graph(id="student-attendance-hours-chart", config={"displayModeBar": False})]),
                    ],
                ),
                html.Div(className="card", children=[html.H4("Barometres de niveau par module"), dcc.Graph(id="student-module-gauge-chart", config={"displayModeBar": False})]),
            ],
        ),
        html.Div(
            className="card",
            children=[
                html.H3("Workflow Note-Excel"),
                dcc.Dropdown(id="grade-course", placeholder="Selectionner un cours"),
                html.Div(
                    className="import-highlight",
                    children=[
                        html.P("Import historique"),
                        html.P("Selectionner un fichier Excel historique puis cliquer sur Importer notes.", className="hero-subtitle"),
                    ],
                ),
                html.Div(className="btn-row", children=[
                    html.Button("Telecharger template", id="btn-download-template", className="btn btn-secondary"),
                    dcc.Upload(id="upload-grades", children=html.Button("Importer fichier historique (.xlsx)", className="btn"), multiple=False),
                    html.Button("Importer notes", id="btn-import-grades", className="btn btn-primary"),
                ]),
                dcc.Download(id="download-template"),
                dcc.Store(id="uploaded-contents"),
                html.Div(id="grade-feedback", className="feedback"),
                dash_table.DataTable(
                    id="grades-table",
                    columns=[
                        {"name": "ID", "id": "student_id"},
                        {"name": "Etudiant", "id": "student"},
                        {"name": "Cours", "id": "course"},
                        {"name": "Note", "id": "grade"},
                        {"name": "Coeff", "id": "coefficient"},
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
    Output("dashboard-student", "options"),
    Output("grade-course", "options"),
    Input("btn-student-save", "n_clicks"),
    Input("btn-student-delete", "n_clicks"),
    Input("btn-import-grades", "n_clicks"),
)
def refresh_options(*_):
    with get_session() as db:
        student_options = [
            {"label": f"{s.last_name} {s.first_name} (ID:{s.id})", "value": s.id}
            for s in list_students(db)
        ]
        course_options = [{"label": f"{c.code} - {c.label}", "value": c.code} for c in list_courses(db)]
        return student_options, course_options


@callback(
    Output("student-feedback", "children"),
    Input("btn-student-save", "n_clicks"),
    Input("btn-student-delete", "n_clicks"),
    State("student-id", "value"),
    State("student-last", "value"),
    State("student-first", "value"),
    State("student-email", "value"),
    State("student-birth", "value"),
    prevent_initial_call=True,
)
def handle_student(_, __, student_id, last_name, first_name, email, birth):
    triggered = dash.ctx.triggered_id
    try:
        with get_session() as db:
            if triggered == "btn-student-save":
                add_or_update_student(db, student_id, last_name, first_name, email, birth)
                return "Etudiant enregistre avec succes."
            if triggered == "btn-student-delete":
                if not student_id:
                    raise ServiceError("ID etudiant requis pour suppression.")
                delete_student(db, int(student_id))
                return "Etudiant supprime avec succes."
    except ServiceError as exc:
        return str(exc)
    return ""


@callback(
    Output("dashboard-content", "children"),
    Output("student-notes-progress-chart", "figure"),
    Output("student-attendance-hours-chart", "figure"),
    Output("student-module-gauge-chart", "figure"),
    Input("dashboard-student", "value"),
)
def update_dashboard(student_id):
    empty_notes_fig = go.Figure()
    empty_notes_fig.add_annotation(
        text="Selectionnez un etudiant pour afficher ses notes",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
    )
    empty_notes_fig.update_layout(
        template="plotly_white",
        margin={"l": 20, "r": 20, "t": 30, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )

    empty_attendance_fig = go.Figure()
    empty_attendance_fig.add_annotation(
        text="Selectionnez un etudiant",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
    )
    empty_attendance_fig.update_layout(
        template="plotly_white",
        margin={"l": 20, "r": 20, "t": 30, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )

    empty_gauge_fig = go.Figure()
    empty_gauge_fig.add_annotation(
        text="Aucun module a afficher",
        x=0.5,
        y=0.5,
        xref="paper",
        yref="paper",
        showarrow=False,
    )
    empty_gauge_fig.update_layout(
        template="plotly_white",
        margin={"l": 20, "r": 20, "t": 30, "b": 20},
        xaxis={"visible": False},
        yaxis={"visible": False},
    )

    if not student_id:
        return [], empty_notes_fig, empty_attendance_fig, empty_gauge_fig
    try:
        with get_session() as db:
            payload = compute_student_dashboard(db, int(student_id))
            student = payload["student"]
            module_rows = payload.get("module_rows", [])

            if module_rows:
                notes_progress_fig = px.bar(
                    module_rows,
                    x="course_code",
                    y="grade",
                    text="progress_pct",
                    labels={"course_code": "Cours", "grade": "Note /20"},
                    color_discrete_sequence=["#0f766e"],
                )
                notes_progress_fig.update_traces(texttemplate="%{text}%", textposition="outside")
                notes_progress_fig.update_layout(
                    title="Barres de progression des notes",
                    template="plotly_white",
                    margin={"l": 20, "r": 20, "t": 50, "b": 20},
                    yaxis={"range": [0, 20]},
                )

                gauge_count = min(len(module_rows), 6)
                cols = 3
                rows = (gauge_count + cols - 1) // cols
                gauge_fig = make_subplots(rows=rows, cols=cols, specs=[[{"type": "indicator"}] * cols for _ in range(rows)])

                for idx, item in enumerate(module_rows[:gauge_count], start=1):
                    row_idx = ((idx - 1) // cols) + 1
                    col_idx = ((idx - 1) % cols) + 1
                    gauge_fig.add_trace(
                        go.Indicator(
                            mode="gauge+number",
                            value=float(item["grade"]),
                            number={"suffix": "/20"},
                            title={"text": item["course_code"]},
                            gauge={
                                "axis": {"range": [0, 20]},
                                "bar": {"color": "#0f766e"},
                                "steps": [
                                    {"range": [0, 10], "color": "#fee2e2"},
                                    {"range": [10, 14], "color": "#fef3c7"},
                                    {"range": [14, 20], "color": "#dcfce7"},
                                ],
                            },
                        ),
                        row=row_idx,
                        col=col_idx,
                    )

                gauge_fig.update_layout(
                    template="plotly_white",
                    height=260 + (rows - 1) * 220,
                    margin={"l": 20, "r": 20, "t": 40, "b": 20},
                )
            else:
                notes_progress_fig = go.Figure()
                notes_progress_fig.add_annotation(
                    text="Aucune note disponible pour cet etudiant",
                    x=0.5,
                    y=0.5,
                    xref="paper",
                    yref="paper",
                    showarrow=False,
                )
                notes_progress_fig.update_layout(
                    template="plotly_white",
                    margin={"l": 20, "r": 20, "t": 30, "b": 20},
                    xaxis={"visible": False},
                    yaxis={"visible": False},
                )
                gauge_fig = empty_gauge_fig

            attendance_hours_fig = go.Figure(
                data=[
                    go.Bar(name="Heures presence", x=["Heures"], y=[payload.get("presence_hours", 0)], marker_color="#0f766e"),
                    go.Bar(name="Heures absence", x=["Heures"], y=[payload.get("absence_hours", 0)], marker_color="#ef4444"),
                ]
            )
            attendance_hours_fig.update_layout(
                barmode="stack",
                template="plotly_white",
                margin={"l": 20, "r": 20, "t": 40, "b": 20},
                yaxis_title="Volume horaire",
            )
        return [
            html.Div(className="kpi-card hover-lift", children=[html.H4("Etudiant"), html.P(f"{student.last_name} {student.first_name}")]),
            html.Div(className="kpi-card hover-lift", children=[html.H4("Absentisme"), html.P(f"{payload['absence_rate']}% ({payload['absences']}/{payload['total_sessions']})")]),
            html.Div(className="kpi-card hover-lift", children=[html.H4("Moyenne"), html.P(f"{payload['average']}/20")]),
            html.Div(className="kpi-card hover-lift", children=[html.H4("Heures d'absence"), html.P(f"{payload['absence_hours']} h")]),
        ], notes_progress_fig, attendance_hours_fig, gauge_fig
    except ServiceError as exc:
        return [html.Div(str(exc), className="feedback")], empty_notes_fig, empty_attendance_fig, empty_gauge_fig


@callback(
    Output("download-student-pdf", "data"),
    Input("btn-export-student-pdf", "n_clicks"),
    State("dashboard-student", "value"),
    prevent_initial_call=True,
)
def export_student_pdf(_, student_id):
    if not student_id:
        return dash.no_update
    with get_session() as db:
        file_bytes = generate_student_bulletin_pdf(db, int(student_id))
    return dcc.send_bytes(file_bytes, filename=f"bulletin_etudiant_{student_id}.pdf")


@callback(
    Output("download-template", "data"),
    Input("btn-download-template", "n_clicks"),
    State("grade-course", "value"),
    prevent_initial_call=True,
)
def download_template(_, course_code):
    if not course_code:
        return dash.no_update
    with get_session() as db:
        file_bytes = generate_grade_template(db, course_code)
    return dcc.send_bytes(file_bytes, filename=f"template_notes_{course_code}.xlsx")


@callback(Output("uploaded-contents", "data"), Input("upload-grades", "contents"), prevent_initial_call=True)
def cache_upload(contents):
    return contents


@callback(
    Output("grade-feedback", "children"),
    Output("grades-table", "data"),
    Input("btn-import-grades", "n_clicks"),
    State("uploaded-contents", "data"),
    State("grade-course", "value"),
    prevent_initial_call=True,
)
def import_grades(_, contents, course_code):
    try:
        if not course_code:
            raise ServiceError("Selectionnez un cours avant l'import.")
        df = decode_uploaded_excel(contents)
        with get_session() as db:
            count = import_grades_from_dataframe(db, course_code, df)
            grades = list_grades(db)
        return f"{count} note(s) importee(s) avec succes.", grades
    except ServiceError as exc:
        with get_session() as db:
            return str(exc), list_grades(db)


@callback(
    Output("grades-table", "data", allow_duplicate=True),
    Input("btn-student-save", "n_clicks"),
    Input("btn-student-delete", "n_clicks"),
    prevent_initial_call=True,
)
def refresh_grade_table(*_):
    with get_session() as db:
        return list_grades(db)
