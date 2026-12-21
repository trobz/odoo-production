from odoo.exceptions import AccessError
from odoo.service.model import get_public_method
from odoo.tests import common


class TestPrivateMethods(common.TransactionCase):
    def test_point_methods_not_callable_remotely(self):
        """These methods create point events with sudo: keep them off the RPC API."""
        registration = self.env["shift.registration"]
        for name in ("_balance_point_qty_ftop_shift", "_adjust_qty_on_holiday"):
            self.assertTrue(hasattr(registration, name))
            with self.assertRaises(AccessError):
                get_public_method(registration, name)
            self.assertFalse(hasattr(registration, name[1:]))

    def test_maintenance_methods_not_callable_remotely(self):
        methods = {
            "shift.counter.event": ["update_write_date"],
            "res.partner": [
                "update_is_unsubscribed_manually",
                "update_is_unsubscribed",
                "send_welcome_emails",
                "update_welcome_email_manually",
                "deactivate_designated_buyer",
                "cron_send_notify_mirror_children_email",
                "cron_update_mirror_children",
                "update_shift_type",
                "create_job_to_compute_current_template",
                "cron_compute_current_template",
                "update_working_state",
            ],
            "shift.template.registration.line": ["cron_update_partner_shift_type"],
            "shift.leave": [
                "send_mail_reminder_non_defined_leaves",
                "cron_send_mail_absence_leave",
                "cron_update_shift_leader_end_leave",
            ],
            "shift.shift": [
                "send_mail_reminder_ftop_members",
                "run_shift_confirmation",
            ],
            "shift.template": ["run_shift_creation"],
            "event.registration": ["send_mail_reminder"],
            "shift.holiday": ["cron_update_shifts"],
            "base.partner.merge.automatic.wizard": ["update_for_already_merged"],
        }
        for model, names in methods.items():
            for name in names:
                with self.subTest(model=model, method=name):
                    self.assertTrue(callable(getattr(self.env[model], name)))
                    with self.assertRaises(AccessError):
                        get_public_method(self.env[model], name)

    def test_crons_still_run(self):
        """The scheduled actions call the private methods by name."""
        for xmlid in (
            "coop_membership.cron_update_mirror_children",
            "coop_membership.cron_update_shift_leader_end_leave",
        ):
            with self.subTest(cron=xmlid):
                self.env.ref(xmlid).ir_actions_server_id.run()

    def test_plain_user_cannot_recompute_shift_weeks(self):
        """This one is a button: the settings access check protects it."""
        user = common.new_test_user(self.env, "weeks_user")
        settings = self.env["res.config.settings"].create({})
        with self.assertRaises(AccessError):
            settings.with_user(user).action_recompute_shift_weeks()
