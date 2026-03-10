import dash
from dash import Input, Output, State, callback, dash_table, dcc, html

from database import get_session
from services import ServiceError, add_or_update_course, delete_course, get_course_progress_rows


dash.register_page(__name__, path="/courses", name="Cours")

layout = html.Div(
    className="page fade-in",
    children=[
        html.H2("Gestion des Cours", className="section-title"),
        html.Div(
            className="card",
            children=[
                html.Div(className="form-grid", children=[
                    dcc.Input(id="course-code", placeholder="Code (MATH101)", className="input"),
                    dcc.Input(id="course-label", placeholder="Libelle", className="input"),
                    dcc.Input(id="course-hours", type="number", placeholder="Volume horaire total", className="input"),
                    dcc.Input(id="course-teacher", placeholder="Enseignant", className="input"),
                ]),
                html.Div(
                    className="btn-row",
                    children=[
                        html.Button("Ajouter", id="btn-course-add", className="btn btn-primary"),
                        html.Button("Modifier", id="btn-course-update", className="btn btn-secondary"),
                        html.Button("Supprimer", id="btn-course-delete", className="btn btn-danger"),
                        html.Button("Actualiser", id="btn-course-refresh", className="btn"),
                    ],
                ),
                html.Div(id="course-feedback", className="feedback"),
            ],
        ),
        html.Div(
            className="card",
            children=[
                dash_table.DataTable(
                    id="course-table",
                    columns=[
                        {"name": "Code", "id": "code"},
                        {"name": "Libelle", "id": "label"},
                        {"name": "Enseignant", "id": "teacher"},
                        {"name": "Heures prevues", "id": "total_hours"},
                        {"name": "Heures effectuees", "id": "done_hours"},
                        {"name": "Progression (%)", "id": "progress"},
                    ],
                    data=[],
                    row_selectable="single",
                    style_table={"overflowX": "auto"},
                    style_cell={"padding": "10px", "border": "none"},
                    style_header={"fontWeight": "bold"},
                )
            ],
        ),
        html.Div(
            className="card",
            children=[
                html.H3("Progression visuelle"),
                html.Div(id="course-progress-bars"),
            ],
        ),
    ],
)


@callback(
    Output("course-table", "data"),
    Output("course-progress-bars", "children"),
    Input("btn-course-refresh", "n_clicks"),
    Input("btn-course-add", "n_clicks"),
    Input("btn-course-update", "n_clicks"),
    Input("btn-course-delete", "n_clicks"),
)
def refresh_courses(*_):
    with get_session() as db:
        rows = get_course_progress_rows(db)

    cards = []
    for item in rows:
        progress = float(item.get("progress") or 0)
        cards.append(
            html.Div(
                className="kpi-card",
                style={"marginBottom": "10px"},
                children=[
                    html.Div(f"{item['code']} - {item['label']}"),
                    html.Progress(value=progress, max=100, style={"width": "100%", "height": "16px"}),
                    html.Div(f"{item['done_hours']}h / {item['total_hours']}h ({progress}%)", className="hero-subtitle"),
                ],
            )
        )

    if not cards:
        cards = [html.Div("Aucun cours disponible.", className="hero-subtitle")]

    return rows, cards


@callback(
    Output("course-feedback", "children"),
    Input("btn-course-add", "n_clicks"),
    Input("btn-course-update", "n_clicks"),
    Input("btn-course-delete", "n_clicks"),
    State("course-code", "value"),
    State("course-label", "value"),
    State("course-hours", "value"),
    State("course-teacher", "value"),
    prevent_initial_call=True,
)
def handle_course_actions(add_clicks, update_clicks, delete_clicks, code, label, hours, teacher):
    triggered = dash.ctx.triggered_id
    try:
        with get_session() as db:
            if triggered == "btn-course-add":
                add_or_update_course(db, code, label, hours or 0, teacher, update_mode=False)
                return "Cours ajoute avec succes."
            if triggered == "btn-course-update":
                add_or_update_course(db, code, label, hours or 0, teacher, update_mode=True)
                return "Cours modifie avec succes."
            if triggered == "btn-course-delete":
                delete_course(db, code)
                return "Cours supprime avec succes."
    except ServiceError as exc:
        return str(exc)
    return ""


@callback(
    Output("course-code", "value"),
    Output("course-label", "value"),
    Output("course-hours", "value"),
    Output("course-teacher", "value"),
    Input("course-table", "selected_rows"),
    State("course-table", "data"),
)
def select_course(selected_rows, rows):
    if not selected_rows:
        return "", "", None, ""
    row = rows[selected_rows[0]]
    return row.get("code"), row.get("label"), row.get("total_hours"), row.get("teacher")
