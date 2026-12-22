import warnings
from unittest.mock import patch

from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestFoodcoopAdminSettings(TransactionCase):
    """Foodcoop Admin may change the Membership settings and nothing else."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.fa_user = new_test_user(
            cls.env,
            login="test_settings_fa",
            groups="base.group_user,foodcoop_data_role.group_Foodcoop_Admin",
        )
        cls.Settings = cls.env["res.config.settings"]
        cls.ICP = cls.env["ir.config_parameter"].sudo()

    def test_allowed_setting_is_saved(self):
        self.Settings.with_user(self.fa_user).create(
            {"max_nb_associated_people": 7}
        ).execute()
        self.assertEqual(
            self.ICP.get_param("coop_membership.max_nb_associated_people"), "7"
        )

    def test_hidden_config_parameter_is_ignored(self):
        self.ICP.set_param("base_setup.show_effect", False)
        self.Settings.with_user(self.fa_user).create(
            {"show_effect": True, "max_nb_associated_people": 7}
        ).execute()
        self.assertFalse(self.ICP.get_param("base_setup.show_effect"))

    def test_module_and_group_keys_are_dropped(self):
        settings = self.Settings.with_user(self.fa_user).create(
            {"module_auth_oauth": True, "group_multi_currency": True}
        )
        self.assertFalse(settings.module_auth_oauth)
        settings.with_user(self.fa_user).write({"module_auth_oauth": True})
        self.assertFalse(settings.module_auth_oauth)

    def test_hidden_settings_not_readable(self):
        """SA-45: hidden settings, such as secret keys, are never returned."""
        self.ICP.set_param("captcha_secret_key", "SECRET-CAPTCHA")
        field = "discovery_meeting_captcha_secret_key"
        Settings = self.Settings.with_user(self.fa_user)
        self.assertNotIn(field, Settings.default_get([field]))
        settings = Settings.create({"max_nb_associated_people": 7})
        for values in (
            settings.read([field, "max_nb_associated_people"])[0],
            settings.web_read({field: {}, "max_nb_associated_people": {}})[0],
        ):
            self.assertNotIn(field, values)
            self.assertEqual(values["max_nb_associated_people"], 7)
        # Saving keeps the hidden value
        settings.execute()
        self.assertEqual(self.ICP.get_param("captcha_secret_key"), "SECRET-CAPTCHA")
        # Administrators still see it
        self.assertEqual(self.Settings.default_get([field])[field], "SECRET-CAPTCHA")

    def test_execute_refuses_hidden_changes(self):
        # A record holding a hidden change, e.g. left by another user
        settings = self.Settings.create({"module_auth_oauth": True})
        with self.assertRaises(AccessError):
            settings.with_user(self.fa_user).execute()

    def test_onchange_x2many_defaults_are_commands(self):
        """Opening the settings form must not hand recordsets to onchange()"""
        field = "discovery_meeting_event_stage_ids"
        self.env.company.discovery_meeting_event_stage_ids = self.env[
            "event.stage"
        ].search([], limit=1)
        Settings = self.Settings.with_user(self.fa_user)
        allowed = Settings._get_allowed_settings_fields() | {field}
        with patch.object(
            type(Settings), "_get_allowed_settings_fields", return_value=allowed
        ):
            self.assertIsInstance(Settings.default_get([field])[field], list)
            with warnings.catch_warnings(record=True) as caught:
                warnings.simplefilter("always")
                Settings.onchange({}, [], {field: {"fields": {"display_name": {}}}})
        self.assertFalse([w for w in caught if "unsupported operand" in str(w.message)])
