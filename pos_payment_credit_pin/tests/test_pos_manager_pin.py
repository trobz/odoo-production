from datetime import timedelta

from odoo import Command, fields
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tests import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestPosManagerPin(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.cashier = new_test_user(
            cls.env,
            login="test_pin_cashier",
            groups="base.group_user,point_of_sale.group_pos_user",
        )
        cls.manager = new_test_user(
            cls.env,
            login="test_pin_manager",
            groups="base.group_user,point_of_sale.group_pos_manager",
        )
        cls.manager.pos_security_pin = "123456"
        cls.partner = cls.env["res.partner"].create(
            {"name": "Test Credit Customer", "credit_amount": 100.0}
        )

    def _verify(self, pin, user=None, **kwargs):
        return (
            self.env["res.users"]
            .with_user(user or self.cashier)
            .verify_pos_manager_pin("test_pin_manager", pin, **kwargs)
        )

    def _method(self, user=None):
        return self.env["pos.payment.method"].with_user(user or self.cashier)

    # PIN

    def test_pin_format(self):
        for pin in ("12345", "12345a"):
            with self.subTest(pin=pin), self.assertRaises(ValidationError):
                self.manager.pos_security_pin = pin

    def test_pin_stored_as_hash(self):
        """SA-41: the PIN itself is never stored nor read back."""
        self.assertFalse(self.manager.pos_security_pin)
        self.assertTrue(self.manager.pos_security_pin_set)
        self.env.flush_all()
        self.env.cr.execute(
            "SELECT pos_security_pin_hash FROM res_users WHERE id = %s",
            [self.manager.id],
        )
        stored = self.env.cr.fetchone()[0]
        self.assertTrue(stored.startswith("$pbkdf2-sha512$"))
        self.assertNotIn("123456", stored)
        other_manager = new_test_user(
            self.env,
            login="test_pin_other_manager",
            groups="base.group_user,point_of_sale.group_pos_manager",
        )
        self.assertFalse(
            self.manager.with_user(other_manager).read(["pos_security_pin"])[0][
                "pos_security_pin"
            ]
        )
        with self.assertRaises(AccessError):
            self.manager.with_user(other_manager).read(["pos_security_pin_hash"])

    def test_plain_text_hash_refused(self):
        """A plain text value in the hash column never matches."""
        self.manager.pos_security_pin_hash = "123456"
        self.assertFalse(self._verify("123456"))

    def test_change_and_remove_pin(self):
        self.manager.pos_security_pin = "654321"
        self.assertFalse(self._verify("123456"))
        self.assertTrue(self._verify("654321"))
        self.manager.action_clear_pos_security_pin()
        self.assertFalse(self.manager.pos_security_pin_set)
        self.assertFalse(self._verify("654321"))

    def test_verify_requires_pos_user(self):
        for login, group in (
            ("test_pin_portal", "base.group_portal"),
            ("test_pin_internal", "base.group_user"),
        ):
            user = new_test_user(self.env, login=login, groups=group)
            with self.subTest(group=group), self.assertRaises(AccessError):
                self._verify("123456", user=user)

    def test_verify(self):
        self.assertTrue(self._verify("123456"))
        self.assertFalse(self._verify("654321"))
        self.assertFalse(self._verify("é"))
        self.assertFalse(
            self.env["res.users"]
            .with_user(self.cashier)
            .verify_pos_manager_pin("unknown", "123456")
        )

    def test_pin_locked_after_failures(self):
        for _i in range(5):
            self.assertFalse(self._verify("000000"))
        with self.assertRaises(UserError):
            self._verify("123456")
        self.manager.pos_pin_locked_until = fields.Datetime.now() - timedelta(minutes=1)
        self.assertTrue(self._verify("123456"))

    def test_success_resets_failures(self):
        for _i in range(4):
            self._verify("000000")
        self.assertTrue(self._verify("123456"))
        for _i in range(4):
            self._verify("000000")
        self.assertTrue(self._verify("123456"))

    # Approval

    def test_cashier_needs_approval(self):
        """A cashier cannot change a customer's credit without a manager's PIN."""
        method = self._method()
        for result in (
            method.pos_payment_credit_payment(self.partner.id, 30.0),
            method.pos_payment_credit_refund(self.partner.id, 30.0),
            method.pos_payment_credit_payment(self.partner.id, -30.0),
        ):
            self.assertEqual(result["status"], "error")
        self.assertEqual(self.partner.credit_amount, 100.0)

    def test_approval_is_valid_once(self):
        self._verify("123456", partner_id=self.partner.id, amount=30.0)
        method = self._method()
        result = method.pos_payment_credit_payment(self.partner.id, 30.0)
        self.assertEqual(result["status"], "success")
        self.assertEqual(self.partner.credit_amount, 70.0)
        result = method.pos_payment_credit_payment(self.partner.id, 30.0)
        self.assertEqual(result["status"], "error")
        self.assertEqual(self.partner.credit_amount, 70.0)
        approval = self.env["pos.credit.approval"].search(
            [("partner_id", "=", self.partner.id)]
        )
        self.assertEqual(approval.user_id, self.cashier)
        self.assertEqual(approval.manager_id, self.manager)
        self.assertTrue(approval.used)

    def test_approval_for_refund(self):
        self._verify("123456", partner_id=self.partner.id, amount=-30.0)
        method = self._method()
        result = method.pos_payment_credit_payment(self.partner.id, 30.0)
        self.assertEqual(result["status"], "error")
        result = method.pos_payment_credit_refund(self.partner.id, 30.0)
        self.assertEqual(result["status"], "success")
        self.assertEqual(self.partner.credit_amount, 130.0)

    def test_approval_is_bound_to_the_operation(self):
        other_partner = self.env["res.partner"].create(
            {"name": "Other", "credit_amount": 100.0}
        )
        other_cashier = new_test_user(
            self.env,
            login="test_pin_cashier2",
            groups="base.group_user,point_of_sale.group_pos_user",
        )
        self._verify("123456", partner_id=self.partner.id, amount=30.0)
        for user, partner, amount in (
            (self.cashier, self.partner, 50.0),
            (self.cashier, other_partner, 30.0),
            (other_cashier, self.partner, 30.0),
        ):
            result = self._method(user).pos_payment_credit_payment(partner.id, amount)
            self.assertEqual(result["status"], "error")

    def test_approval_expires(self):
        self._verify("123456", partner_id=self.partner.id, amount=30.0)
        self.env.flush_all()
        self.env.cr.execute(
            "UPDATE pos_credit_approval SET create_date = create_date "
            "- interval '6 minutes' WHERE partner_id = %s",
            [self.partner.id],
        )
        self.env.invalidate_all()
        result = self._method().pos_payment_credit_payment(self.partner.id, 30.0)
        self.assertEqual(result["status"], "error")

    def test_failed_payment_keeps_approval(self):
        self._verify("123456", partner_id=self.partner.id, amount=150.0)
        method = self._method()
        result = method.pos_payment_credit_payment(self.partner.id, 150.0)
        self.assertEqual(result["available_credit"], 100.0)
        self.partner.credit_amount = 200.0
        result = method.pos_payment_credit_payment(self.partner.id, 150.0)
        self.assertEqual(result["status"], "success")

    def test_cashier_cannot_forge_approval(self):
        with self.assertRaises(AccessError):
            self.env["pos.credit.approval"].with_user(self.cashier).create(
                {
                    "user_id": self.cashier.id,
                    "manager_id": self.manager.id,
                    "partner_id": self.partner.id,
                    "amount": 30.0,
                }
            )

    def test_manager_needs_no_approval(self):
        result = self._method(self.manager).pos_payment_credit_payment(
            self.partner.id, 30.0
        )
        self.assertEqual(result["status"], "success")

    def test_payment_creation(self):
        """Creating the payment directly must not move credit without approval."""
        journal = self.env["account.journal"].create(
            {"name": "Test Credit", "code": "TCRED", "type": "bank"}
        )
        method = self.env["pos.payment.method"].create(
            {
                "name": "Test Credit",
                "journal_id": journal.id,
                "payment_method_type": "terminal",
                "use_payment_terminal": "credit",
            }
        )
        config = self.env["pos.config"].create(
            {
                "name": "Test Credit POS",
                "payment_method_ids": [Command.set(method.ids)],
            }
        )
        config.with_user(self.manager).open_ui()
        order = self.env["pos.order"].create(
            {
                "session_id": config.current_session_id.id,
                "partner_id": self.partner.id,
                "amount_tax": 0.0,
                "amount_total": 30.0,
                "amount_paid": 0.0,
                "amount_return": 0.0,
            }
        )
        vals = {
            "pos_order_id": order.id,
            "payment_method_id": method.id,
            "amount": -30.0,
        }
        Payment = self.env["pos.payment"]
        with self.assertRaises(AccessError):
            Payment.with_user(self.cashier).create(vals)
        self.assertEqual(self.partner.credit_amount, 100.0)
        # The POS screen syncs the payment after the approved operation
        Payment.with_user(self.cashier).create(dict(vals, transaction_id="REFUND-1"))
        self.assertEqual(self.partner.credit_amount, 100.0)
        Payment.with_user(self.manager).create(vals)
        self.assertEqual(self.partner.credit_amount, 130.0)
