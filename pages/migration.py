import dash
from dash import Input, Output, State, callback, dash_table, dcc, html

from database import get_session
from excel_utils import decode_uploaded_excel_sheets
from services import ServiceError, generate_historical_template_workbook, import_historical_workbook


dash.register_page(__name__, path="/migration", name="Migration Excel")

layout = html.Div(
    className="page fade-in",
    children=[
        html.H2("Migration Excel Historique", className="section-title"),
        html.Div(
            className="card",
            children=[
                html.H3("Module 0 - Persistance & Migration"),
                html.P(
                    "Importez votre fichier historique (.xlsx) contenant les feuilles Students, Courses, Sessions, Attendance et Grades.",
                    className="hero-subtitle",
                ),
                html.Div(
                    className="import-highlight",
                    children=[
                        html.P("Valeur pedagogique ajoutee"),
                        html.P(
                            "Resume detaille par feuille: lignes creees, mises a jour, ignorees et erreurs detectees.",
                            className="hero-subtitle",
                        ),
                    ],
                ),
                html.Div(
                    className="btn-row",
                    children=[
                        html.Button("Telecharger template historique", id="btn-download-history-template", className="btn btn-secondary"),
                        dcc.Upload(
                            id="upload-history",
                            children=html.Button("Charger fichier historique (.xlsx)", className="btn"),
                            multiple=False,
                        ),
                        html.Button("Lancer migration", id="btn-import-history", className="btn btn-primary"),
                    ],
                ),
                dcc.Download(id="download-history-template"),
                dcc.Store(id="history-contents"),
                html.Div(id="history-feedback", className="feedback"),
                dash_table.DataTable(
                    id="history-summary-table",
                    columns=[
                        {"name": "Feuille", "id": "sheet"},
                        {"name": "Creees", "id": "inserted"},
                        {"name": "MAJ", "id": "updated"},
                        {"name": "Ignorees", "id": "skipped"},
                        {"name": "Erreurs", "id": "errors"},
                        {"name": "Total traite", "id": "processed"},
                    ],
                    data=[],
                    style_table={"overflowX": "auto", "marginTop": "10px"},
                    style_cell={"padding": "10px", "border": "none"},
                    style_header={"fontWeight": "bold"},
                ),
            ],
        ),
    ],
)


@callback(Output("history-contents", "data"), Input("upload-history", "contents"), prevent_initial_call=True)
def cache_history_upload(contents):
    return contents


@callback(
    Output("download-history-template", "data"),
    Input("btn-download-history-template", "n_clicks"),
    prevent_initial_call=True,
)
def download_history_template(_):
    file_bytes = generate_historical_template_workbook()
    return dcc.send_bytes(file_bytes, filename="template_historique_sga.xlsx")


@callback(
    Output("history-feedback", "children"),
    Output("history-summary-table", "data"),
    Input("btn-import-history", "n_clicks"),
    State("history-contents", "data"),
    prevent_initial_call=True,
)
def import_history(_, contents):
    try:
        sheets = decode_uploaded_excel_sheets(contents)
        with get_session() as db:
            report = import_historical_workbook(db, sheets)

        totals = report["totals"]
        lines = [
            html.Div(
                f"Migration terminee: {totals['processed']} lignes traitees | "
                f"{totals['inserted']} creees | {totals['updated']} mises a jour | "
                f"{totals['skipped']} ignorees | {totals['errors']} erreurs."
            )
        ]

        if report["missing_sheets"]:
            lines.append(
                html.Div(
                    "Feuilles absentes (import partiel): " + ", ".join(report["missing_sheets"]),
                    className="hero-subtitle",
                )
            )

        if report["error_samples"]:
            lines.append(
                html.Div(
                    [
                        html.Div("Exemples d'erreurs detectees:"),
                        html.Ul([html.Li(item) for item in report["error_samples"]]),
                    ],
                    className="hero-subtitle",
                )
            )

        return html.Div(lines), report["summary_rows"]
    except ServiceError as exc:
        return str(exc), []
