"""SA-44: memberspace aliases are created with the rights of the current user."""

from odoo.exceptions import AccessError
from odoo.tests import new_test_user, tagged

from .common import MemberspaceCommon


@tagged("post_install", "-at_install")
class TestMemberspaceAlias(MemberspaceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.manager = new_test_user(
            cls.env,
            login="alias_shift_manager",
            groups="base.group_user,coop_shift.group_shift_manager",
            tz="Europe/Paris",
        )
        cls.partner_model = cls.env["ir.model"]._get("res.partner")

    def _alias_vals(self, name, **vals):
        return dict(
            {"name": name, "shift_id": self.template_standard.id, "alias_name": name},
            **vals,
        )

    def test_member_cannot_create_alias(self):
        with self.assertRaises(AccessError):
            self.env["memberspace.alias"].with_user(self.user_a).create(
                self._alias_vals("member-alias")
            )
        self.assertFalse(
            self.env["mail.alias"].search([("alias_name", "=", "member-alias")])
        )

    def test_shift_manager_creates_team_aliases(self):
        template = self.template_standard.with_user(self.manager).copy(
            {"name": "Week A - Mon 10"}
        )
        aliases = template.memberspace_alias_ids
        self.assertEqual(len(aliases), 2)
        conversation = self.env["ir.model"]._get("memberspace.conversation")
        self.assertEqual(aliases.alias_model_id, conversation)
        self.assertEqual(aliases.mapped("alias_parent_thread_id"), aliases.ids)
        aliases.with_user(self.manager).write({"name": "renamed"})
        mail_aliases = aliases.alias_id
        aliases.with_user(self.manager).unlink()
        self.assertFalse(mail_aliases.exists())

    def test_alias_routing_cannot_be_chosen(self):
        alias = (
            self.env["memberspace.alias"]
            .with_user(self.manager)
            .create(
                self._alias_vals(
                    "routed-alias",
                    alias_model_id=self.partner_model.id,
                    alias_contact="everyone",
                )
            )
        )
        self.assertEqual(alias.alias_model_id.model, "memberspace.conversation")
        with self.assertRaises(AccessError):
            alias.with_user(self.manager).write(
                {"alias_model_id": self.partner_model.id}
            )
            self.env.flush_all()

    def test_shift_manager_cannot_handle_other_aliases(self):
        MailAlias = self.env["mail.alias"]
        other = MailAlias.create(
            {"alias_name": "other-app", "alias_model_id": self.partner_model.id}
        )
        with self.assertRaises(AccessError):
            MailAlias.with_user(self.manager).create(
                {"alias_name": "new-other", "alias_model_id": self.partner_model.id}
            )
        for action in (
            lambda: other.with_user(self.manager).write({"alias_name": "stolen"}),
            lambda: other.with_user(self.manager).unlink(),
        ):
            with self.assertRaises(AccessError):
                action()
        self.assertEqual(other.alias_name, "other-app")
        # Administrators who are also shift managers keep their access
        admin = new_test_user(
            self.env,
            login="alias_admin_manager",
            groups="base.group_system,coop_shift.group_shift_manager",
        )
        other.with_user(admin).write({"alias_name": "renamed-by-admin"})
        self.assertEqual(other.alias_name, "renamed-by-admin")
