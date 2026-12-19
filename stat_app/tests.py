import io

import pandas as pd
from django.contrib.auth.models import User
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse

from .models import Analysis
from .services import data_service

PAGES = ["dashboard", "visualizations", "central", "variability", "combinatorics",
         "discrete", "conditional", "distributions", "history"]


class LoggedIn(TestCase):
    def setUp(self):
        self.user = User.objects.create_user("alice", "alice@example.com", "motdepasse123")
        self.client.force_login(self.user)


class PageTests(LoggedIn):
    def test_all_pages(self):
        for name in PAGES:
            self.assertEqual(self.client.get(reverse(f"stat_app:{name}")).status_code, 200, name)

    def test_every_chart_and_law(self):
        for chart in ["histogram", "boxplot", "scatter", "line", "bars", "kde", "heatmap", "all"]:
            self.assertEqual(self.client.get("/visualisations/", {"chart": chart}).status_code, 200, chart)
        for law in ["bernoulli", "binomial", "uniform_discrete", "poisson",
                    "uniform_continuous", "exponential", "standard_normal", "normal"]:
            self.assertEqual(self.client.get("/lois-de-probabilite/", {"law": law}).status_code, 200, law)

    def test_bad_parameter_uses_default(self):
        self.assertEqual(self.client.get("/analyse-combinatoire/", {"n": "abc"}).status_code, 200)

    def test_png_download(self):
        resp = self.client.get(reverse("stat_app:download_chart_png", args=["histogram"]))
        self.assertEqual(resp["Content-Type"], "image/png")

    def test_excel_export(self):
        self.assertEqual(self.client.get(reverse("stat_app:export_excel")).status_code, 200)


class DataTests(LoggedIn):
    def test_manual_add_edit_delete(self):
        self.client.post(reverse("stat_app:api_manual"), {"data_text": "5, 10, 20"})
        self.client.post(reverse("stat_app:api_add"), {"value": "12,5"})
        self.client.post(reverse("stat_app:api_edit"), {"index": 0, "value": "6"})
        resp = self.client.post(reverse("stat_app:api_delete"), {"index": 1})
        self.assertEqual(resp.json()["data"], [6.0, 20.0, 12.5])

    def test_parse_manual_input(self):
        self.assertEqual(data_service.parse_manual_input("12,5\n14;x"), ([12.5, 14.0], ["x"]))

    def test_csv_import_keeps_all_columns(self):
        f = SimpleUploadedFile("notes.csv", b"nom,maths,age\nA,16.5,21\nB,14,22\n")
        preview = self.client.post(reverse("stat_app:api_excel_preview"), {"file": f}).json()
        self.assertEqual(preview["numeric_columns"], ["maths", "age"])
        f.seek(0)
        resp = self.client.post(reverse("stat_app:api_excel_confirm"), {"file": f, "column_name": "age"})
        self.assertEqual(resp.json()["count"], 2)
        dataset = data_service.get_active(self.user)
        self.assertEqual([c.name for c in dataset.columns.all()], ["age", "maths"])
        self.assertEqual(dataset.preview_rows(), [[21.0, 16.5], [22.0, 14.0]])

    def test_xlsx_import(self):
        buf = io.BytesIO()
        pd.DataFrame({"v": [25, 30, 35], "t": ["a", "b", "c"]}).to_excel(buf, index=False)
        f = SimpleUploadedFile("test.xlsx", buf.getvalue())
        resp = self.client.post(reverse("stat_app:api_excel_confirm"), {"file": f, "column_name": "v"})
        self.assertEqual(resp.json()["count"], 3)

    def test_data_is_private(self):
        self.client.post(reverse("stat_app:api_manual"), {"data_text": "1 2 3"})
        bob = User.objects.create_user("bob", password="motdepasse123")
        self.client.force_login(bob)
        self.assertEqual(data_service.get_active_dataset(bob), [12, 15, 18, 20, 15, 25, 30])
        self.assertEqual(data_service.get_active_dataset(self.user), [1, 2, 3])

    def test_tools_are_logged(self):
        self.client.get(reverse("stat_app:central"))
        self.client.get("/lois-de-probabilite/", {"law": "poisson"})
        self.assertEqual(list(self.user.analyses.values_list("tool", flat=True)),
                         ["Loi Poisson", "Tendances centrales"])


class AuthTests(TestCase):
    def test_pages_need_login(self):
        resp = self.client.get(reverse("stat_app:dashboard"))
        self.assertRedirects(resp, reverse("login") + "?next=/")

    def test_signup_then_logged_in(self):
        resp = self.client.post(reverse("signup"), {
            "username": "carol", "password1": "Tr3sSecret!x", "password2": "Tr3sSecret!x"})
        self.assertRedirects(resp, reverse("stat_app:dashboard"))

    def test_login_logout(self):
        User.objects.create_user("dan", password="motdepasse123")
        resp = self.client.post(reverse("login"), {"username": "dan", "password": "motdepasse123"})
        self.assertRedirects(resp, reverse("stat_app:dashboard"))
        self.assertRedirects(self.client.post(reverse("logout")), reverse("login"))

    def test_password_reset_email(self):
        User.objects.create_user("eve", "eve@example.com", "motdepasse123")
        resp = self.client.post(reverse("password_reset"), {"email": "eve@example.com"})
        self.assertRedirects(resp, reverse("password_reset_done"))
        self.assertEqual(len(mail.outbox), 1)


class AdminTests(TestCase):
    def setUp(self):
        self.admin = User.objects.create_superuser("admin", "a@a.fr", "motdepasse123")
        self.client.force_login(self.admin)
        self.dataset = data_service.save_dataset(self.admin, "Notes", {"maths": [10, 14]})
        Analysis.objects.create(user=self.admin, tool="Loi Binomiale", dataset=self.dataset)

    def test_admin_pages(self):
        for url in [reverse("admin:index"), reverse("admin_dashboard"),
                    reverse("admin:stat_app_dataset_changelist"),
                    reverse("admin:stat_app_dataset_change", args=[self.dataset.pk]),
                    reverse("admin:stat_app_analysis_changelist")]:
            self.assertEqual(self.client.get(url).status_code, 200, url)
        self.assertContains(self.client.get(reverse("admin_dashboard")), "Loi Binomiale")

    def test_export_csv_action(self):
        resp = self.client.post(reverse("admin:stat_app_dataset_changelist"),
                                {"action": "export_csv", "_selected_action": [self.dataset.pk]})
        self.assertIn("Notes,admin,maths,2,14", resp.content.decode())

    def test_dashboard_staff_only(self):
        self.client.force_login(User.objects.create_user("x", password="motdepasse123"))
        self.assertEqual(self.client.get(reverse("admin_dashboard")).status_code, 302)
