from odoo import SUPERUSER_ID, fields, models
from odoo.exceptions import AccessError

from .res_users import PROTECTED_GROUP_XMLIDS, _get_groups


class ResPartner(models.Model):
    _inherit = "res.partner"

    signup_type = fields.Char(
        groups="base.group_erp_manager,foodcoop_module.functional_admin"
    )

    def _check_administrator_email(self, new_email):
        """Block non-sysadmins from changing the email of an administrator.

        The password reset link is sent to this address. The current user is
        checked even in sudo: other modules (e.g. hr, from the work email of an
        employee) write the email of a contact with sudo.
        """
        if self.env.uid == SUPERUSER_ID or self.env.user.has_group(
            "base.group_erp_manager"
        ):
            return
        changed = self.filtered(lambda p: (p.email or "") != (new_email or ""))
        if not changed:
            return
        users = (
            self.env["res.users"]
            .sudo()
            .with_context(active_test=False)
            .search([("partner_id", "in", changed.ids)])
        )
        if users.groups_id & _get_groups(self.env, PROTECTED_GROUP_XMLIDS).sudo():
            raise AccessError(
                self.env._(
                    "You are not allowed to change the email of an administrator. "
                    "Please contact a system administrator."
                )
            )

    def write(self, vals):
        if "email" in vals:
            self._check_administrator_email(vals["email"])
        return super().write(vals)
