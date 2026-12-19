"""Vues de StatLab.

Principe : chaque page lit ses parametres, appelle un service (le calcul
ou le graphique) et affiche le template. Toutes les pages demandent
d'etre connecte, et chaque utilisateur ne voit que SES donnees.
"""
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import UserCreationForm
from django.http import HttpResponse, JsonResponse
from django.shortcuts import redirect, render
from django.views.decorators.http import require_POST

from .models import Analysis
from .services import (chart_service, combinatorics_service, data_service,
                       distribution_service, export_service, probability_service,
                       stats_service, visualization_service)


# ---------------------------------------------------------------------
# Petites fonctions communes
# ---------------------------------------------------------------------

def param(request, name, default):
    """Lit ?name=... dans l'URL et le convertit au type de `default`.
    Si la valeur est absente ou invalide, on garde `default`."""
    try:
        return type(default)(request.GET.get(name, default))
    except (TypeError, ValueError):
        return default


def page(request, template, category, tool=None, **context):
    """Affiche une page avec les infos du jeu actif (barre laterale).
    Si `tool` est donne, l'utilisation est enregistree dans l'historique."""
    dataset = data_service.get_active(request.user)
    values = dataset.values
    if tool:
        Analysis.objects.create(user=request.user, tool=tool, dataset=dataset)
    context.update({
        "active_category": category,
        "dataset": values,
        "dataset_count": len(values),
        "dataset_mean": round(sum(values) / len(values), 2) if values else 0,
        "dataset_source": dataset.name,
    })
    return render(request, f"stat_app/{template}.html", context)


# ---------------------------------------------------------------------
# Comptes
# ---------------------------------------------------------------------

def signup_view(request):
    """Inscription : on cree le compte puis on connecte l'utilisateur."""
    form = UserCreationForm(request.POST or None)
    if form.is_valid():
        login(request, form.save())
        return redirect("stat_app:dashboard")
    return render(request, "registration/signup.html", {"form": form})


@login_required
def history_view(request):
    """Mes jeux de donnees et mes dernieres analyses."""
    return page(request, "history", "history",
                datasets=request.user.datasets.prefetch_related("columns")[:20],
                analyses=request.user.analyses.select_related("dataset")[:50])


# ---------------------------------------------------------------------
# 1. Dashboard
# ---------------------------------------------------------------------

@login_required
def dashboard_view(request):
    data = data_service.get_active_dataset(request.user)
    ct = var = chart_ct = chart_box = None
    if data:
        ct = stats_service.calculate_central_tendencies(data)
        var = stats_service.calculate_variability(data)
        chart_ct = chart_service.plot_central_tendencies(
            data, ct["mean"]["value"], ct["median"]["value"], ct["mode"]["value"])
        chart_box = chart_service.plot_boxplot(data)
    return page(request, "dashboard", "dashboard",
                ct=ct, var=var, chart_ct=chart_ct, chart_box=chart_box)


# ---------------------------------------------------------------------
# Visualisation des donnees (7 graphiques)
# ---------------------------------------------------------------------

# Options des graphiques et leur valeur par defaut
CHART_OPTIONS = {
    "bins": "auto", "show_kde": "true", "show_stats": "true", "show_points": "true",
    "mode": "index", "show_trend": "true", "show_sigma": "true", "style": "line_markers",
    "rolling": "", "fill_area": "true", "show_mean": "true", "freq_type": "absolute",
    "sort_by": "value", "highlight_mode": "true", "bandwidth": "standard", "show_rug": "true",
    "compare_normal": "true", "fill": "true", "lags": "4", "cmap": "coolwarm",
    "annot": "true", "theme": "indigo",
}


def read_chart_options(request, chart_id):
    options = {name: request.GET.get(name, default) for name, default in CHART_OPTIONS.items()}
    options["orientation"] = request.GET.get(
        "orientation", "horizontal" if chart_id == "boxplot" else "vertical")
    return options


def all_columns(user):
    """{nom: valeurs} de toutes les colonnes du jeu actif (pour la heatmap)."""
    return {c.name: c.values for c in data_service.get_active(user).columns.all()}


@login_required
def data_visualizations_view(request):
    data = data_service.get_active_dataset(request.user)
    chart_id = request.GET.get("chart", request.GET.get("type", "histogram"))
    options = read_chart_options(request, chart_id)
    columns = all_columns(request.user)
    meta = visualization_service.CHART_METADATA

    active_result, all_results = None, []
    if chart_id == "all":
        all_results = [visualization_service.get_visualization(cid, data, options, columns) for cid in meta]
    else:
        active_result = visualization_service.get_visualization(chart_id, data, options, columns)

    return page(request, "data_visualizations", "visualizations", tool="Visualisation",
                chart_id=chart_id,
                chart_catalog=list(meta.values()),
                current_chart_meta=meta.get(chart_id, meta["histogram"]),
                active_result=active_result,
                all_results=all_results,
                options=options)


@login_required
def download_chart_png(request, chart_name):
    data = data_service.get_active_dataset(request.user)
    chart_name = {"distribution": "kde", "pie": "bars"}.get(chart_name, chart_name)  # anciens noms
    result = visualization_service.get_visualization(
        chart_name, data, read_chart_options(request, chart_name), all_columns(request.user))
    if not result.get("success"):
        return HttpResponse(result.get("error", "Erreur de generation du graphique"), status=400)
    response = HttpResponse(result["raw_bytes"], content_type="image/png")
    response["Content-Disposition"] = f'attachment; filename="statlab_{chart_name}.png"'
    return response


# ---------------------------------------------------------------------
# 2. Tendances centrales / 3. Variabilite
# ---------------------------------------------------------------------

@login_required
def central_tendencies_view(request):
    data = data_service.get_active_dataset(request.user)
    ct = chart_ct = None
    if data:
        ct = stats_service.calculate_central_tendencies(data)
        chart_ct = chart_service.plot_central_tendencies(
            data, ct["mean"]["value"], ct["median"]["value"], ct["mode"]["value"])
    return page(request, "central_tendencies", "central", tool="Tendances centrales",
                ct=ct, chart_ct=chart_ct)


@login_required
def variability_view(request):
    data = data_service.get_active_dataset(request.user)
    var = chart_var = chart_box = None
    if data:
        var = stats_service.calculate_variability(data)
        chart_var = chart_service.plot_variability(data, var["mean"], var["std_dev"]["val_sample"])
        chart_box = chart_service.plot_boxplot(data)
    return page(request, "variability", "variability", tool="Variabilite",
                var=var, chart_var=chart_var, chart_box=chart_box)


# ---------------------------------------------------------------------
# 4. Analyse combinatoire
# ---------------------------------------------------------------------

@login_required
def combinatorics_view(request):
    n = max(1, min(param(request, "n", 8), 30))   # 1 <= n <= 30
    k = max(0, min(param(request, "k", 3), n))    # 0 <= k <= n
    return page(request, "combinatorics", "combinatorics", tool="Analyse combinatoire",
                n=n, k=k,
                comb=combinatorics_service.get_all_combinatorics(n, k),
                chart_growth=chart_service.plot_combinatorics_comparison(n))


# ---------------------------------------------------------------------
# 5. Probabilite discrete (urne)
# ---------------------------------------------------------------------

@login_required
def discrete_probability_view(request):
    balls = {
        "Rouge": param(request, "rouge", 5),
        "Bleue": param(request, "bleue", 3),
        "Verte": param(request, "verte", 2),
        "Jaune": param(request, "jaune", 0),
    }
    urn = probability_service.calculate_discrete_urn(balls)
    return page(request, "discrete_probability", "discrete", tool="Probabilite discrete",
                balls=balls, urn=urn,
                chart_urn=chart_service.plot_urn_probabilities(urn["balls_distribution"]))


# ---------------------------------------------------------------------
# 6. Probabilite conditionnelle
# ---------------------------------------------------------------------

@login_required
def conditional_probability_view(request):
    cond = probability_service.calculate_conditional_probabilities(
        param(request, "p_b", 0.01),
        param(request, "p_a_given_b", 0.95),
        param(request, "p_a_given_not_b", 0.05),
    )
    venn_mode = request.GET.get("venn_mode", "A_inter_B")
    return page(request, "conditional_probability", "conditional", tool="Probabilite conditionnelle",
                cond=cond, venn_mode=venn_mode,
                chart_venn=chart_service.plot_venn_diagram(venn_mode),
                chart_tree=chart_service.plot_probability_tree(
                    cond["p_b"], cond["p_a_given_b"], cond["p_a_given_not_b"]))


# ---------------------------------------------------------------------
# 7. Lois de probabilite
# ---------------------------------------------------------------------

LAW_NAMES = {
    "bernoulli": "Bernoulli", "binomial": "Binomiale", "uniform_discrete": "Uniforme discrete",
    "poisson": "Poisson", "uniform_continuous": "Uniforme continue", "exponential": "Exponentielle",
    "standard_normal": "Normale centree reduite", "normal": "Normale",
}


def compute_law(request, law_id):
    """Renvoie (resultats, graphique) pour la loi demandee."""
    d, c = distribution_service, chart_service
    if law_id == "bernoulli":
        p = param(request, "p", 0.6)
        return d.calculate_bernoulli(p), c.plot_discrete_dist("bernoulli", {"p": p})
    if law_id == "binomial":
        n, p, k = param(request, "n", 10), param(request, "p", 0.5), param(request, "k", 5)
        return d.calculate_binomial(n, p, k), c.plot_discrete_dist("binomial", {"n": n, "p": p}, k_highlight=k)
    if law_id == "uniform_discrete":
        a, b, k = param(request, "a", 1), param(request, "b", 6), param(request, "k", 3)
        return d.calculate_uniform_discrete(a, b, k), c.plot_discrete_dist("uniform_discrete", {"a": a, "b": b}, k_highlight=k)
    if law_id == "poisson":
        lam, k = param(request, "lambda", 4.0), param(request, "k", 3)
        return d.calculate_poisson(lam, k), c.plot_discrete_dist("poisson", {"lambda": lam}, k_highlight=k)
    if law_id == "uniform_continuous":
        a, b = param(request, "a", 0.0), param(request, "b", 10.0)
        x1, x2 = param(request, "x1", 2.0), param(request, "x2", 6.0)
        return (d.calculate_uniform_continuous(a, b, x1, x2),
                c.plot_continuous_dist("uniform_continuous", {"a": a, "b": b, "x1": x1, "x2": x2}))
    if law_id == "exponential":
        lam, x = param(request, "lambda", 0.5), param(request, "x", 2.0)
        return d.calculate_exponential(lam, x), c.plot_continuous_dist("exponential", {"lambda": lam, "x": x})
    if law_id == "standard_normal":
        z = param(request, "z", 1.96)
        return d.calculate_standard_normal(z), c.plot_z_score_rule(z)
    # Par defaut : loi normale
    mu, sigma, x = param(request, "mu", 100.0), param(request, "sigma", 15.0), param(request, "x", 115.0)
    r1, r2 = param(request, "range_x1", 85.0), param(request, "range_x2", 115.0)
    return (d.calculate_normal(mu, sigma, x, r1, r2),
            c.plot_continuous_dist("normal", {"mu": mu, "sigma": sigma, "range_x1": r1, "range_x2": r2}))


@login_required
def distributions_view(request):
    law_id = request.GET.get("law", "normal")
    if law_id not in LAW_NAMES:
        law_id = "normal"
    law, chart = compute_law(request, law_id)
    return page(request, "distributions", "distributions", tool=f"Loi {LAW_NAMES[law_id]}",
                current_law_id=law_id, law=law, chart_law=chart)


# ---------------------------------------------------------------------
# Actions sur les donnees (appelees en JavaScript, reponse JSON)
# ---------------------------------------------------------------------

def read_number(request, name):
    """Lit un nombre envoye en POST ('12,5' accepte). Leve ValueError si invalide."""
    return float(request.POST.get(name, "").replace(",", "."))


@login_required
@require_POST
def api_update_manual_data(request):
    numbers, invalid = data_service.parse_manual_input(request.POST.get("data_text", ""))
    if not numbers:
        return JsonResponse({"success": False, "error": "Aucun nombre valide dans la saisie."})
    data_service.save_dataset(request.user, "Saisie manuelle", {"valeurs": numbers})
    message = f"{len(numbers)} valeur(s) enregistree(s)."
    if invalid:
        message += f" {len(invalid)} ignoree(s) : {', '.join(invalid[:5])}"
    return JsonResponse({"success": True, "count": len(numbers), "message": message})


@login_required
@require_POST
def api_add_value(request):
    try:
        value = read_number(request, "value")
    except ValueError:
        return JsonResponse({"success": False, "error": "Valeur numerique invalide."})
    data = data_service.update_values(request.user, lambda values: values.append(value))
    return JsonResponse({"success": True, "count": len(data), "data": data})


@login_required
@require_POST
def api_edit_value(request):
    try:
        index, value = int(request.POST.get("index")), read_number(request, "value")
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "Parametres invalides."})

    def edit(values):
        if 0 <= index < len(values):
            values[index] = value

    data = data_service.update_values(request.user, edit)
    return JsonResponse({"success": True, "count": len(data), "data": data})


@login_required
@require_POST
def api_delete_value(request):
    try:
        index = int(request.POST.get("index"))
    except (TypeError, ValueError):
        return JsonResponse({"success": False, "error": "Index invalide."})

    def delete(values):
        if 0 <= index < len(values):
            values.pop(index)

    data = data_service.update_values(request.user, delete)
    return JsonResponse({"success": True, "count": len(data), "data": data})


@login_required
@require_POST
def api_clear_data(request):
    data_service.update_values(request.user, lambda values: values.clear())
    return JsonResponse({"success": True, "count": 0})


@login_required
@require_POST
def api_load_preset(request):
    data = data_service.load_preset(request.user, request.POST.get("preset", "cours"))
    return JsonResponse({"success": True, "count": len(data), "data": data})


@login_required
@require_POST
def api_upload_excel_preview(request):
    uploaded = request.FILES.get("file")
    if not uploaded:
        return JsonResponse({"success": False, "error": "Aucun fichier recu."})
    return JsonResponse(data_service.inspect_uploaded_file(uploaded))


@login_required
@require_POST
def api_confirm_excel_import(request):
    uploaded, column = request.FILES.get("file"), request.POST.get("column_name")
    if not uploaded or not column:
        return JsonResponse({"success": False, "error": "Fichier ou colonne manquant."})
    dataset, error = data_service.import_file(request.user, uploaded, column)
    if error:
        return JsonResponse({"success": False, "error": error})
    count = len(dataset.values)
    return JsonResponse({"success": True, "count": count,
                         "message": f"{count} valeurs importees de la colonne '{column}'."})


@login_required
def api_export_excel(request):
    data = data_service.get_active_dataset(request.user)
    if not data:
        return HttpResponse("Aucune donnee a exporter.", status=400)
    response = HttpResponse(
        export_service.export_stats_to_excel(data),
        content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    response["Content-Disposition"] = 'attachment; filename="statistiques_resultats.xlsx"'
    return response
