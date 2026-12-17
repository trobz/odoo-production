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
