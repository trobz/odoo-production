from datetime import timedelta
from unittest.mock import patch

from odoo import fields, http
from odoo.tests import HttpCase, tagged

from odoo.addons.coop_membership.controllers.main import WebsiteRegisterMeeting


@tagged("post_install", "-at_install")
class TestDiscoveryRegister(HttpCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = cls.env.ref("base.user_admin")
        cls.env["ir.config_parameter"].set_param("register_user_id", cls.user.id)
        stage = cls.env["event.stage"].create({"name": "Open for registration"})
        cls.user.company_id.discovery_meeting_event_stage_ids = stage
        cls.user.company_id.email_meeting_contact = "meeting@example.com"
        now = fields.Datetime.now()
        cls.event = cls.env["event.event"].create(
            {
                "name": "Welcome meeting",
                "is_discovery_meeting": True,
                "stage_id": stage.id,
                "date_begin": now + timedelta(days=5),
                "date_end": now + timedelta(days=5, hours=2),
            }
        )
        cls.known = cls.env["res.partner"].create(
            {"name": "Known Member", "email": "known@example.com"}
        )

    def setUp(self):
        super().setUp()
        patcher = patch.object(
            WebsiteRegisterMeeting, "_verify_captcha", return_value=True
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.authenticate(None, None)

    def _post(self, url, token=True, **values):
        if token:
            values["csrf_token"] = http.Request.csrf_token(self)
        return self.url_open(url, data=values)

    def _submit(self, email, event_id=None):
        return self._post(
            "/web/membership/register/submit",
            name="Doe",
            first_name="Jane",
            email=email,
            dob="1990-01-01",
            select_event=event_id or self.event.id,
        )

    def _mails(self, email):
        return self.env["mail.mail"].search([("email_to", "ilike", email)])

    def test_known_and_new_email_get_the_same_page(self):
        new = self._submit("new@example.com")
        known = self._submit("known@example.com")
        self.assertEqual(new.status_code, 200)
        self.assertEqual(known.status_code, 200)
        self.assertIn("Votre demande a bien", new.text)
        self.assertEqual(known.text, new.text)

        self.assertEqual(
            self.event.registration_ids.mapped("email"), ["new@example.com"]
        )
        self.assertEqual(
            self.env["res.partner"].search_count([("email", "=", "known@example.com")]),
            1,
        )

    def test_known_email_receives_the_details(self):
        self._submit("known@example.com")
        mail = self._mails("known@example.com")
        self.assertEqual(len(mail), 1)
        self.assertIn("meeting@example.com", mail.body_html)
        self.assertEqual(mail.reply_to, "meeting@example.com")

    def test_invalid_event_gets_the_same_page(self):
        other = self.event.copy({"is_discovery_meeting": False})
        new = self._submit("new@example.com", other.id)
        known = self._submit("known@example.com", other.id)
        self.assertIn("/discovery/reregister", new.text)
        self.assertIn("/discovery/reregister", known.text)
        self.assertFalse(self._mails("known@example.com"))

    def test_reregister_needs_a_csrf_token(self):
        refused = self._post("/discovery/reregister", token=False, name="Doe")
        self.assertEqual(refused.status_code, 400)
        accepted = self._post("/discovery/reregister", name="Doe")
        self.assertEqual(accepted.status_code, 200)

    def test_error_page_sends_the_csrf_token(self):
        other = self.event.copy({"is_discovery_meeting": False})
        page = self._submit("new@example.com", other.id)
        self.assertIn('name="csrf_token"', page.text)
