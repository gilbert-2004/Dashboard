import os

import dash
import dash_auth
from dash import Dash, Input, Output, dcc, html

from config import AUTH_CREDENTIALS, AUTH_ENABLED
from database import init_db

init_db()

app = Dash(__name__, use_pages=True, suppress_callback_exceptions=True, title="SGA - Systeme de Gestion Academique")
server = app.server

if AUTH_ENABLED:
    credentials = {}
    for pair in AUTH_CREDENTIALS.split(","):
        if ":" in pair:
            user, password = pair.split(":", 1)
            credentials[user.strip()] = password.strip()
    if credentials:
        dash_auth.BasicAuth(app, credentials)


def nav_link(label: str, href: str) -> html.A:
    return html.A(label, href=href, className="nav-link")


app.layout = html.Div(
    className="app-shell",
    children=[
        html.Header(
            className="topbar",
            children=[
                html.Div(
                    className="brand",
                    children=[
                        html.Div("SGA", className="brand-badge"),
                        html.Div(
                            [
                                html.H1("Systeme de Gestion Academique", className="brand-title"),
                                html.P("Pilotage des cours, presences et evaluations", className="brand-subtitle"),
                            ]
                        ),
                    ],
                ),
                html.Nav(
                    className="navbar",
                    children=[
                        nav_link("Accueil", "/"),
                        nav_link("Migration Excel", "/migration"),
                        nav_link("Cours", "/courses"),
                        nav_link("Seances & Presences", "/sessions"),
                        nav_link("Etudiants & Notes", "/students"),
                        nav_link("Analyse", "/analytics"),
                    ],
                ),
            ],
        ),
        html.Main(className="page-body", children=[dash.page_container]),
        html.Footer(
            className="app-footer",
            children=[
                html.Div("SGA 2026 - Plateforme academique et analytique"),
                html.Div("Suivi des cours, presences, notes et indicateurs de performance."),
            ],
        ),
        dcc.Store(id="theme-store", data={"version": 1}),
    ],
)


@app.callback(Output("theme-store", "data"), Input("theme-store", "data"))
def keep_alive(data):
    return data


if __name__ == "__main__":
    app.run(debug=os.getenv("DEBUG", "false").lower() == "true", host="0.0.0.0", port=int(os.getenv("PORT", 8050)))
