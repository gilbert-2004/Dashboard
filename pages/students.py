import dash
from dash import Input, Output, State, callback, dash_table, dcc, html

from database import get_session
from excel_utils import decode_uploaded_excel
from services import (
    ServiceError,
    add_or_update_student,
    compute_student_dashboard,
    delete_student,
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
                html.Div(id="dashboard-content", className="kpi-grid"),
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
    Input("dashboard-student", "value"),
)
def update_dashboard(student_id):
    if not student_id:
        return []
    try:
        with get_session() as db:
            payload = compute_student_dashboard(db, int(student_id))
        student = payload["student"]
        return [
            html.Div(className="kpi-card hover-lift", children=[html.H4("Etudiant"), html.P(f"{student.last_name} {student.first_name}")]),
            html.Div(className="kpi-card hover-lift", children=[html.H4("Absentisme"), html.P(f"{payload['absence_rate']}% ({payload['absences']}/{payload['total_sessions']})")]),
            html.Div(className="kpi-card hover-lift", children=[html.H4("Moyenne"), html.P(f"{payload['average']}/20")]),
        ]
    except ServiceError as exc:
        return [html.Div(str(exc), className="feedback")]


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
