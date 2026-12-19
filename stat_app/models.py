from django.conf import settings
from django.db import models


class Dataset(models.Model):
    """Un jeu de donnees appartenant a un utilisateur.
    Les nombres sont ranges dans une ou plusieurs colonnes (modele Column)."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="datasets", verbose_name="utilisateur")
    name = models.CharField("nom", max_length=200)
    is_active = models.BooleanField("actif", default=True)
    created_at = models.DateTimeField("cree le", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "jeu de donnees"
        verbose_name_plural = "jeux de donnees"

    def __str__(self):
        return self.name

    @property
    def values(self):
        """La serie analysee = la premiere colonne."""
        first = self.columns.first()
        return first.values if first else []

    def preview_rows(self, limit=10):
        """Les premieres lignes du tableau (une valeur par colonne)."""
        columns = list(self.columns.all())
        size = max((len(c.values) for c in columns), default=0)
        return [[c.values[i] if i < len(c.values) else "" for c in columns]
                for i in range(min(limit, size))]


class Column(models.Model):
    """Une colonne de nombres d'un jeu de donnees."""
    dataset = models.ForeignKey(Dataset, on_delete=models.CASCADE, related_name="columns",
                                verbose_name="jeu de donnees")
    name = models.CharField("nom", max_length=100)
    values = models.JSONField("valeurs", default=list)

    class Meta:
        ordering = ["id"]
        verbose_name = "colonne"

    def __str__(self):
        return f"{self.name} ({len(self.values)} valeurs)"


class Analysis(models.Model):
    """Historique : une ligne a chaque fois qu'un utilisateur utilise un outil."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                             related_name="analyses", verbose_name="utilisateur")
    tool = models.CharField("outil", max_length=100)
    dataset = models.ForeignKey(Dataset, on_delete=models.SET_NULL, null=True, blank=True,
                                verbose_name="jeu de donnees")
    created_at = models.DateTimeField("date", auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "analyse"

    def __str__(self):
        return f"{self.tool} ({self.user})"
