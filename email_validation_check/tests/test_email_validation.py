from odoo.exceptions import AccessError
from odoo.tests import common


class TestEmailValidation(common.TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.ResPartner = cls.env["res.partner"]

    def test_email_validation_string(self):
        """Test email validation string generation"""
        partner = self.ResPartner.create(
            {
                "name": "Test Partner",
                "email": "test@example.com",
            }
        )
        self.assertTrue(partner.email_validation_string)

    def test_check_email_validation_string(self):
        """Test email validation with correct string"""
        partner = self.ResPartner.create(
            {
                "name": "Test Partner",
                "email": "test@example.com",
            }
        )
        result = partner.check_email_validation_string(partner.email_validation_string)
        self.assertTrue(result)
        self.assertTrue(partner.is_checked_email)
        self.assertFalse(partner.show_send_email)

    def test_check_email_validation_string_wrong(self):
        """Test email validation with wrong string"""
        partner = self.ResPartner.create(
            {
                "name": "Test Partner",
                "email": "test@example.com",
            }
        )
        result = partner.check_email_validation_string("wrong_string")
        self.assertFalse(result)
        self.assertFalse(partner.is_checked_email)

    def test_recompute_hash_confirm_email(self):
        """Test recompute hash and send email"""
        partner = self.ResPartner.create(
            {
                "name": "Test Partner",
                "email": "test@example.com",
                "is_checked_email": True,
            }
        )
        old_string = partner.email_validation_string
        partner.recompute_hash_confirm_email()
        self.assertNotEqual(partner.email_validation_string, old_string)

    def test_token_is_hidden_from_users(self):
        """Members and staff cannot read the token, the emails still hold the link."""
        fields_to_hide = ["email_validation_string", "validation_url"]
        member = common.new_test_user(
            self.env, "token_member", groups="base.group_portal", email="m@example.com"
        )
        staff = common.new_test_user(
            self.env,
            "token_staff",
            groups="base.group_user,base.group_partner_manager",
        )
        for user in (member, staff):
            for record in (
                member.partner_id.with_user(user),
                member.with_user(user),
            ):
                self.assertFalse(set(fields_to_hide) & set(record.fields_get()))
                for name in fields_to_hide:
                    with (
                        self.subTest(user=user.login, model=record._name, field=name),
                        self.assertRaises(AccessError),
                    ):
                        record.read([name])
        self.assertFalse(
            self.env["mail.message"]
            .with_user(member)
            .search([("body", "like", "/validate/")])
        )

    def test_staff_can_change_email_and_send_link(self):
        staff = common.new_test_user(
            self.env,
            "token_staff",
            groups="base.group_user,base.group_partner_manager",
        )
        partner = self.ResPartner.with_user(staff).create(
            {
                "name": "Test Partner",
                "email": "staff-made@example.com",
                "is_interested_people": True,
            }
        )
        partner.email = "changed@example.com"
        self.assertFalse(partner.is_checked_email)
        partner.recompute_hash_confirm_email()
        mail = self.env["mail.mail"].search([("email_to", "=", "changed@example.com")])
        self.assertEqual(len(mail), 2)
        self.assertIn(partner.sudo().validation_url, mail[0].body_html)
        self.assertTrue(
            partner.check_email_validation_string(
                partner.sudo().email_validation_string
            )
        )
        self.assertTrue(partner.is_checked_email)

    def test_member_cannot_send_a_new_link(self):
        member = common.new_test_user(
            self.env, "token_member", groups="base.group_portal", email="m@example.com"
        )
        with self.assertRaises(AccessError):
            member.partner_id.with_user(member).recompute_hash_confirm_email()
