"""Lecture et enregistrement des donnees de l'utilisateur (base de donnees)."""
import io
import re

import numpy as np
import pandas as pd

from stat_app.models import Column, Dataset

PRESET_DATASETS = {
    "cours": {
        "name": "Exemple du cours (7 valeurs)",
        "data": [12.0, 15.0, 18.0, 20.0, 15.0, 25.0, 30.0],
    },
    "notes": {
        "name": "Notes d'etudiants (15 valeurs)",
        "data": [11.5, 14.0, 8.5, 16.0, 12.0, 15.5, 9.0, 14.0, 13.5, 17.0, 10.0, 14.0, 12.5, 15.0, 18.0],
    },
    "outliers": {
        "name": "Distribution avec valeur extreme (10 valeurs)",
        "data": [10.0, 12.0, 11.5, 13.0, 12.0, 11.0, 10.5, 12.5, 11.8, 85.0],
    },
    "bimodale": {
        "name": "Distribution bimodale (12 valeurs)",
        "data": [5.0, 5.0, 5.0, 6.0, 7.0, 8.0, 14.0, 15.0, 15.0, 15.0, 16.0, 17.0],
    },
}


# ---------- Jeu actif de l'utilisateur ----------

def get_active(user):
    """Le jeu actif de l'utilisateur. S'il n'en a pas, on cree l'exemple du cours."""
    dataset = user.datasets.filter(is_active=True).first()
    if dataset is None:
        preset = PRESET_DATASETS["cours"]
        dataset = save_dataset(user, preset["name"], {"valeurs": preset["data"]})
    return dataset


def get_active_dataset(user):
    """La serie de nombres analysee (premiere colonne du jeu actif)."""
    return [float(v) for v in get_active(user).values]


def save_dataset(user, name, columns):
    """Cree un nouveau jeu actif. `columns` = {nom_colonne: [nombres]}."""
    user.datasets.update(is_active=False)
    dataset = Dataset.objects.create(user=user, name=name)
    for col_name, values in columns.items():
        Column.objects.create(dataset=dataset, name=col_name, values=values)
    return dataset


def update_values(user, change):
    """Modifie la serie active. `change` est une fonction qui recoit la liste."""
    column = get_active(user).columns.first()
    change(column.values)
    column.save()
    return column.values


def load_preset(user, key):
    preset = PRESET_DATASETS.get(key, PRESET_DATASETS["cours"])
    return save_dataset(user, preset["name"], {"valeurs": preset["data"]}).values


# ---------- Saisie manuelle ----------

def parse_manual_input(text):
    """'12, 15 18;20' -> ([12, 15, 18, 20], []). Accepte '12,5' comme 12.5
    quand les nombres sont separes par des espaces, des ; ou des retours a la ligne."""
    text = (text or "").strip()
    if ";" in text or "\n" in text:
        tokens = re.split(r"[;\n\r\t]+", text)
    elif "," in text and " " not in text:
        tokens = text.split(",")
    else:
        tokens = re.split(r"[,\s]+", text)

    numbers, invalid = [], []
    for token in filter(None, (t.strip() for t in tokens)):
        try:
            value = float(token.replace(",", "."))
        except ValueError:
            value = None
        if value is not None and np.isfinite(value):
            numbers.append(value)
        else:
            invalid.append(token)
    return numbers, invalid


# ---------- Import Excel / CSV ----------

def read_file(uploaded_file):
    """Lit un fichier .csv, .xlsx ou .xls dans un DataFrame pandas."""
    name = uploaded_file.name.lower()
    uploaded_file.seek(0)
    content = io.BytesIO(uploaded_file.read())
    if name.endswith(".csv"):
        # sep=None : pandas devine le separateur (virgule ou point-virgule)
        try:
            return pd.read_csv(content, sep=None, engine="python", encoding="utf-8")
        except UnicodeDecodeError:
            content.seek(0)
            return pd.read_csv(content, sep=None, engine="python", encoding="latin-1")
    if name.endswith((".xlsx", ".xls")):
        return pd.read_excel(content)
    raise ValueError("Format non supporte. Utilisez .xlsx, .xls ou .csv")


def numeric_columns(df):
    """{nom: [nombres]} pour chaque colonne qui contient au moins un nombre."""
    columns = {}
    for name in df.columns:
        series = pd.to_numeric(df[name], errors="coerce").dropna()
        if len(series):
            columns[str(name)] = [float(v) for v in series]
    return columns


def inspect_uploaded_file(uploaded_file):
    """Apercu du fichier avant import (colonnes + 5 premieres lignes)."""
    try:
        df = read_file(uploaded_file)
    except Exception as e:
        return {"success": False, "error": f"Erreur de lecture : {e}"}
    return {
        "success": True,
        "filename": uploaded_file.name,
        "columns": [str(c) for c in df.columns],
        "numeric_columns": list(numeric_columns(df)),
        "preview_rows": df.head(5).fillna("").astype(str).to_dict(orient="records"),
        "total_rows": len(df),
    }


def import_file(user, uploaded_file, chosen_column):
    """Enregistre toutes les colonnes numeriques ; la colonne choisie passe en premier."""
    try:
        columns = numeric_columns(read_file(uploaded_file))
    except Exception as e:
        return None, f"Erreur de lecture : {e}"
    if chosen_column not in columns:
        return None, f"La colonne '{chosen_column}' ne contient aucun nombre."
    columns = {chosen_column: columns.pop(chosen_column), **columns}
    dataset = save_dataset(user, f"{uploaded_file.name} [{chosen_column}]", columns)
    return dataset, None
