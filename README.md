# Systeme de Gestion Academique (SGA) - Dash + SQLAlchemy

Application web de gestion scolaire construite avec **Python**, **Dash Plotly** et **SQLAlchemy**.

## Fonctionnalites

- Base SQL + creation automatique des tables
- Script de migration Excel vers SQL
- Import historique Excel depuis l'interface (module dedie avec resume des erreurs)
- CRUD complet des cours + progression (heures faites / heures prevues)
- CRUD complet des cours + progression (heures faites / heures prevues) avec barre visuelle
- Enregistrement des seances + appel numerique des absents + historique
- Gestion etudiants + tableau de bord (absenteisme, moyenne generale)
- Workflow Note-Excel (template, saisie hors app, upload)
- Bonus: authentication de base via `dash-auth`
- Bonus: analyse des notes avec graphiques Plotly
- Bonus: export PDF (bulletin etudiant et rapport de presences)

## Structure

- `app.py`: point d'entree Dash
- `config.py`: configuration environnement
- `database.py`: engine SQLAlchemy + session + init
- `models.py`: modeles relationnels
- `services.py`: logique metier
- `excel_utils.py`: parsing upload Excel
- `pages/`: une page Dash par module
- `scripts/migrate_from_excel.py`: migration initiale depuis Excel
- `assets/styles.css`: theme UI professionnel + effets de survol

## Installation locale

```bash
pip install -r requirements.txt
python app.py
```

URL locale: `http://127.0.0.1:8050`

## Base de donnees

Par defaut (local): SQLite

- `DATABASE_URL=sqlite:///instance/sga.db`

En production Render (PostgreSQL recommande):

- `DATABASE_URL=postgresql://...`

## Migration Excel

Le fichier source doit contenir les feuilles:

- `Students`
- `Courses`
- `Sessions`
- `Attendance`
- `Grades`

Commande:

```bash
python scripts/migrate_from_excel.py chemin/vers/fichier.xlsx
```

Option web (recommandee):

- Ouvrir l'onglet **Migration Excel**
- Telecharger le **template historique** multi-feuilles (Students, Courses, Sessions, Attendance, Grades)
- Charger un fichier `.xlsx` historique
- Lancer la migration et consulter le tableau de synthese par feuille (creees, mises a jour, ignorees, erreurs)

## Deploiement sur Render

### 1) Push des livrables sur GitHub

```bash
git add .
git commit -m "Mise a jour dashboard, import historique, footer et Docker Render"
git push origin main
```

Si votre branche principale est differente, remplacer `main` par votre branche.

### 2) Deploiement Docker avec Blueprint (`render.yaml`)

1. Pousser le projet sur GitHub
2. Dans Render: New + Blueprint
3. Selectionner le repo
4. Render detecte `render.yaml` et construit l'image via `Dockerfile`
5. Ajouter une base PostgreSQL sur Render et lier `DATABASE_URL`

### 3) Option manuelle (Docker Web Service)

- Dockerfile path: `./Dockerfile`
- Docker context: `.`
- Variables:
  - `DATABASE_URL`
  - `AUTH_ENABLED`
  - `AUTH_CREDENTIALS`
  - `SECRET_KEY`

## Robustesse

- Gestion des erreurs metier (doublons, champs obligatoires, fichier corrompu)
- Validation basique des dates et des imports
- Contraintes SQL uniques sur email et couples clefs critiques

## Remarque

Pour activer l'authentification:

- `AUTH_ENABLED=true`
- `AUTH_CREDENTIALS=admin:motdepasse`
