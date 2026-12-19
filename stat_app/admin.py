import csv

from django.contrib import admin
from django.contrib.admin.views.decorators import staff_member_required
from django.contrib.auth.models import User
from django.db.models import Count
from django.db.models.functions import TruncDate
from django.http import HttpResponse
from django.shortcuts import render
from django.utils.html import format_html, format_html_join

from .models import Analysis, Column, Dataset

admin.site.site_header = "StatLab - Administration"


@admin.action(description="Exporter la selection en CSV")
def export_csv(modeladmin, request, queryset):
    """Un fichier CSV : une ligne par valeur (jeu, utilisateur, colonne, ligne, valeur)."""
    response = HttpResponse(content_type="text/csv")
    response["Content-Disposition"] = 'attachment; filename="jeux_de_donnees.csv"'
    writer = csv.writer(response)
    writer.writerow(["jeu", "utilisateur", "colonne", "ligne", "valeur"])
    for dataset in queryset:
        for column in dataset.columns.all():
            for i, value in enumerate(column.values, start=1):
                writer.writerow([dataset.name, dataset.user.username, column.name, i, value])
    return response


class ColumnInline(admin.TabularInline):
    """Les colonnes s'affichent dans la page du jeu de donnees."""
    model = Column
    extra = 0
    fields = ["name", "size", "values"]
    readonly_fields = ["size"]

    @admin.display(description="nb valeurs")
    def size(self, column):
        return len(column.values)


@admin.register(Dataset)
class DatasetAdmin(admin.ModelAdmin):
    list_display = ["name", "user", "column_count", "is_active", "created_at"]
    list_filter = ["is_active", "created_at", "user"]
    search_fields = ["name", "user__username"]
    date_hierarchy = "created_at"
    inlines = [ColumnInline]
    actions = [export_csv]
    readonly_fields = ["created_at", "preview"]

    @admin.display(description="colonnes")
    def column_count(self, dataset):
        return dataset.columns.count()

    @admin.display(description="apercu (10 premieres lignes)")
    def preview(self, dataset):
        """Tableau HTML en lecture seule des premieres lignes."""
        if not dataset.pk:
            return "-"
        header = format_html_join("", "<th>{}</th>", ((c.name,) for c in dataset.columns.all()))
        rows = format_html_join("", "<tr>{}</tr>", (
            (format_html_join("", "<td>{}</td>", ((v,) for v in row)),)
            for row in dataset.preview_rows()))
        return format_html("<table><tr>{}</tr>{}</table>", header, rows)


@admin.register(Analysis)
class AnalysisAdmin(admin.ModelAdmin):
    list_display = ["tool", "user", "dataset", "created_at"]
    list_filter = ["tool", "created_at", "user"]
    search_fields = ["tool", "user__username"]
    date_hierarchy = "created_at"


@staff_member_required
def admin_dashboard(request):
    """Statistiques d'usage avec des requetes d'agregation (GROUP BY)."""
    per_day = (Analysis.objects
               .annotate(day=TruncDate("created_at"))   # date sans l'heure
               .values("day")                          # GROUP BY jour
               .annotate(total=Count("id"))            # COUNT(*)
               .order_by("-day")[:30])
    top_tools = (Analysis.objects
                 .values("tool")                         # GROUP BY outil
                 .annotate(total=Count("id"))
                 .order_by("-total")[:10])
    top_users = (User.objects
                 .annotate(total=Count("analyses"))
                 .filter(total__gt=0)
                 .order_by("-total")[:5])
    return render(request, "admin/dashboard.html", {
        **admin.site.each_context(request),   # garde le menu et le style de l'admin
        "title": "Tableau de bord",
        "totals": {
            "Utilisateurs": User.objects.count(),
            "Jeux de donnees": Dataset.objects.count(),
            "Analyses": Analysis.objects.count(),
        },
        "per_day": per_day,
        "top_tools": top_tools,
        "top_users": top_users,
    })
