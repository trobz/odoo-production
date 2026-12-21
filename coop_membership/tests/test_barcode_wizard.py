from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestBarcodeWizardAccess(TransactionCase):
    """The "New Barcode (Card Lost)" wizard writes as the current user: only users
    who may edit the member can replace their badge."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.bdm_user = new_test_user(
            cls.env,
            login="test_barcode_bdm",
            groups="base.group_user,coop_membership.group_membership_bdm_saisie",
        )
        cls.user = new_test_user(
            cls.env, login="test_barcode_user", groups="base.group_user"
        )
        cls.partner = cls.env["res.partner"].create(
            {
                "name": "Test Barcode Member",
                "barcode_rule_id": cls.env.ref(
                    "coop_membership.coop_member_barcode"
                ).id,
                "badge_distribution_date": "2026-01-01",
            }
        )
        cls.partner.generate_base()
        cls.partner.generate_barcode()
        cls.old_barcode = cls.partner.barcode

    @classmethod
    def _run_wizard(cls, user, partner):
        wizard = (
            cls.env["res.partner.generate.barcode.wizard"]
            .with_user(user)
            .with_context(active_id=partner.id)
            .create({})
        )
        wizard.create_new_barcode()

    def test_member_office_can_replace_barcode(self):
        self.assertTrue(self.old_barcode)
        self._run_wizard(self.bdm_user, self.partner)
        self.assertTrue(self.partner.barcode)
        self.assertNotEqual(self.partner.barcode, self.old_barcode)
        # Same prefix, only the {NN} counter changes
        self.assertEqual(self.partner.barcode[:10], self.old_barcode[:10])
        self.assertFalse(self.partner.badge_distribution_date)

    def test_user_without_partner_write_cannot_replace_barcode(self):
        self.assertFalse(self.partner.with_user(self.user).has_access("write"))
        with self.assertRaises(AccessError):
            self._run_wizard(self.user, self.partner)
        self.assertEqual(self.partner.barcode, self.old_barcode)
