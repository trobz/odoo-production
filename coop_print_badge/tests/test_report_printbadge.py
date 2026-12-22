from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

REPORT = "coop_print_badge.report_printbadge"


@tagged("post_install", "-at_install")
class TestReportPrintbadge(HttpCase):
    """SA-33: the report route does not check the groups of the report."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.member = cls.env["res.partner"].create({"name": "BADGE, Secret"})
        cls.portal_user = new_test_user(cls.env, "badge_portal", "base.group_portal")
        cls.basic_user = new_test_user(cls.env, "badge_basic", "base.group_user")
        cls.shift_user = new_test_user(
            cls.env, "badge_shift", "base.group_user,coop_shift.group_shift_user"
        )

    def test_only_shift_users_get_the_badge(self):
        report = self.env[f"report.{REPORT}"]
        for user in (self.portal_user, self.basic_user):
            with self.subTest(user=user.login), self.assertRaises(AccessError):
                report.with_user(user)._get_report_values(self.member.ids)
        self.assertFalse(self.member.badge_print_date)
        values = report.with_user(self.shift_user)._get_report_values(self.member.ids)
        self.assertEqual(values["docs"], self.member)
        self.assertTrue(self.member.badge_print_date)

    def test_report_route(self):
        url = f"/report/html/{REPORT}/{self.member.id}"
        self.authenticate("badge_portal", "badge_portal")
        response = self.url_open(url)
        self.assertNotEqual(response.status_code, 200)
        self.assertNotIn("Secret", response.text)
        self.authenticate("badge_shift", "badge_shift")
        self.assertEqual(self.url_open(url).status_code, 200)
