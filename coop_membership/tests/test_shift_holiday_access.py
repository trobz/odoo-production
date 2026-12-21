from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestShiftHolidayAccess(TransactionCase):
    """Validating a holiday gives points to members: shift managers only."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.user = new_test_user(
            cls.env, login="test_holiday_user", groups="base.group_user"
        )
        cls.manager = new_test_user(
            cls.env,
            login="test_holiday_manager",
            groups="base.group_user,coop_shift.group_shift_manager",
        )
        cls.vals = {
            "name": "Test Holiday",
            "holiday_type": "long_period",
            "make_up_type": "1_make_up",
            "date_begin": "2091-01-01",
            "date_end": "2091-01-07",
        }

    def test_internal_user_is_read_only(self):
        holiday = self.env["shift.holiday"].create(self.vals)
        holiday.button_confirm()
        as_user = holiday.with_user(self.user)
        self.assertEqual(as_user.name, "Test Holiday")
        with self.assertRaises(AccessError):
            self.env["shift.holiday"].with_user(self.user).create(self.vals)
        with self.assertRaises(AccessError):
            as_user.write({"make_up_type": "0_make_up"})
        with self.assertRaises(AccessError):
            as_user.button_done()
        with self.assertRaises(AccessError):
            as_user.unlink()
        self.assertEqual(holiday.state, "confirmed")

    def test_point_methods_are_not_callable_over_rpc(self):
        """They create point events with sudo."""
        for name in (
            "attribute_point_qty_long_period",
            "attribute_point_qty_single_day",
            "reset_point_qty",
        ):
            self.assertFalse(hasattr(self.env["shift.holiday"], name))

    def test_shift_manager_can_run_the_whole_flow(self):
        holiday = self.env["shift.holiday"].with_user(self.manager).create(self.vals)
        holiday.button_confirm()
        holiday.button_done()
        self.assertEqual(holiday.state, "done")
        holiday.button_cancel()
        self.assertEqual(holiday.state, "cancel")
        holiday.button_draft()
        holiday.unlink()
        self.assertFalse(holiday.exists())
