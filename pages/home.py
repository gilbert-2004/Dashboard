import dash
from dash import html


dash.register_page(__name__, path="/", name="Accueil")

layout = html.Div(
    className="page fade-in",
    children=[
        html.Div(
            className="hero-card",
            children=[
                html.H2("Bienvenue sur le SGA", className="hero-title"),
                html.P(
                    "Application de gestion scolaire avec base SQL, suivi pedagogique, presences et workflow notes Excel.",
                    className="hero-subtitle",
                ),
            ],
        ),
        html.Div(
            className="kpi-grid",
            children=[
                html.Div(className="kpi-card hover-lift", children=[html.H3("Cadre 1"), html.P("Gestion des cours, volumes horaires et progression")]),
                html.Div(className="kpi-card hover-lift", children=[html.H3("Cadre 2"), html.P("Planification des seances et suivi des presences")]),
                html.Div(className="kpi-card hover-lift", children=[html.H3("Cadre 3"), html.P("Gestion des etudiants, evaluations et import historique")]),
            ],
        ),
    ],
)
