from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user


class TestBdmSaisieAccess(TransactionCase):
    """Member-office data entry staff must not edit user accounts."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env = cls.env(context=dict(cls.env.context, tracking_disable=True))
        cls.bdm_user = new_test_user(
            cls.env,
            login="test_bdm_saisie",
            groups="base.group_user,coop_membership.group_membership_bdm_saisie",
        )
        cls.admin = cls.env.ref("base.user_admin")

    def test_cannot_write_user_accounts(self):
        for vals in ({"password": "hijacked-pwd"}, {"login": "hijacked"}):
            with self.assertRaises(AccessError):
                self.admin.with_user(self.bdm_user).write(vals)

    def test_can_create_associated_member(self):
        member = self.env["res.partner"].create({"name": "Test Parent Member"})
        associated = (
            self.env["res.partner"]
            .with_user(self.bdm_user)
            .create({"name": "Test Associated", "parent_id": member.id})
        )
        self.assertEqual(associated.parent_id, member)
