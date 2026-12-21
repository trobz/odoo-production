from unittest.mock import MagicMock, patch

import requests

from odoo.tests.common import TransactionCase

from odoo.addons.coop_membership.controllers import main as controller_module


class TestDiscoveryCaptcha(TransactionCase):
    """The public registration form refuses submissions it cannot verify."""

    def setUp(self):
        super().setUp()
        self.controller = controller_module.WebsiteRegisterMeeting()
        self.ICP = self.env["ir.config_parameter"].sudo()
        patcher = patch.object(controller_module, "request", MagicMock(env=self.env))
        patcher.start()
        self.addCleanup(patcher.stop)

    def _verify(self, response="token", google_answer=None, side_effect=None):
        reply = MagicMock()
        reply.json.return_value = google_answer or {}
        with patch.object(
            controller_module.requests,
            "post",
            return_value=reply,
            side_effect=side_effect,
        ) as post:
            return self.controller._verify_captcha(response), post

    def test_refused_without_secret_key(self):
        self.ICP.set_param("captcha_secret_key", False)
        result, post = self._verify(google_answer={"success": True})
        self.assertFalse(result)
        post.assert_not_called()

    def test_refused_without_response(self):
        self.ICP.set_param("captcha_secret_key", "test-secret")
        result, post = self._verify(response="", google_answer={"success": True})
        self.assertFalse(result)
        post.assert_not_called()

    def test_refused_when_google_unreachable(self):
        self.ICP.set_param("captcha_secret_key", "test-secret")
        result, _post = self._verify(side_effect=requests.ConnectionError())
        self.assertFalse(result)

    def test_google_answer_is_used(self):
        self.ICP.set_param("captcha_secret_key", "test-secret")
        self.assertTrue(self._verify(google_answer={"success": True})[0])
        self.assertFalse(self._verify(google_answer={"success": False})[0])
        self.assertFalse(self._verify(google_answer={})[0])

    def test_submit_route_is_on_the_handler(self):
        controller = controller_module.WebsiteRegisterMeeting
        routing = controller.subscribe_discovery_meeting.original_routing
        self.assertEqual(routing["routes"], ["/web/membership/register/submit"])
        self.assertFalse(hasattr(controller._verify_captcha, "original_routing"))
