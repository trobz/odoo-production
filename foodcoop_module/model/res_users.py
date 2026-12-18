from odoo import api, fields, models
from odoo.exceptions import AccessError

# Users holding one of these groups can grant themselves anything: only a
# system administrator may edit, reset or delete their accounts.
PROTECTED_GROUP_XMLIDS = ("base.group_system", "base.group_erp_manager")
# Groups that only a system administrator may grant, directly or via a role.
RESTRICTED_GROUP_XMLIDS = PROTECTED_GROUP_XMLIDS + ("foodcoop_module.functional_admin",)


def _get_groups(env, xmlids):
    groups = env["res.groups"]
    for xmlid in xmlids:
        groups |= env.ref(xmlid, raise_if_not_found=False) or groups
    return groups


def _is_restricted_actor(env):
    # Access Rights managers can already grant any group: no point checking.
    return not env.su and not env.user.has_group("base.group_erp_manager")


class ResUsers(models.Model):
    _inherit = "res.users"

    role_line_ids = fields.One2many(
        groups="base.group_erp_manager,foodcoop_module.functional_admin",
    )

    role_ids = fields.One2many(
        groups="base.group_erp_manager,foodcoop_module.functional_admin",
    )

    def _check_not_protected_user(self):
        """Block non-sysadmins from changing administrator accounts.

        Otherwise a user allowed to edit accounts could set the password or
        login of an administrator and sign in as them.
        """
        if not _is_restricted_actor(self.env):
            return
        protected = _get_groups(self.env, PROTECTED_GROUP_XMLIDS)
        if self.sudo().filtered(lambda user: user.groups_id & protected):
            raise AccessError(
                self.env._(
                    "You are not allowed to modify an administrator account. "
                    "Please contact a system administrator."
                )
            )

    def _get_restricted_groups_by_user(self):
        restricted = _get_groups(self.env, RESTRICTED_GROUP_XMLIDS)
        return {user.id: user.groups_id & restricted for user in self.sudo()}

    def _check_no_restricted_group_gained(self, groups_before):
        restricted = _get_groups(self.env, RESTRICTED_GROUP_XMLIDS)
        for user in self.sudo():
            gained = (user.groups_id & restricted) - groups_before.get(
                user.id, restricted.browse()
            )
            if gained:
                raise AccessError(
                    self.env._(
                        "You are not allowed to grant the group(s) %(groups)s. "
                        "Please contact a system administrator.",
                        groups=", ".join(gained.mapped("full_name")),
                    )
                )

    @api.model_create_multi
    def create(self, vals_list):
        users = super().create(vals_list)
        if _is_restricted_actor(self.env):
            users._check_no_restricted_group_gained({})
        return users

    def write(self, vals):
        if not _is_restricted_actor(self.env):
            return super().write(vals)
        self._check_not_protected_user()
        groups_before = self._get_restricted_groups_by_user()
        res = super().write(vals)
        self._check_no_restricted_group_gained(groups_before)
        return res

    def unlink(self):
        self._check_not_protected_user()
        return super().unlink()

    def action_reset_password(self):
        # The reset link goes to the partner's email, which the caller may
        # be able to change.
        self._check_not_protected_user()
        return super().action_reset_password()


class ResUsersRoleLine(models.Model):
    _inherit = "res.users.role.line"

    def _check_role_privilege(self, role):
        """Block non-sysadmin from assigning roles that grant restricted groups
        (system administration, access rights or Foodcoop Administration)."""
        if not _is_restricted_actor(self.env):
            return
        restricted = _get_groups(self.env, RESTRICTED_GROUP_XMLIDS)
        role = role.sudo()
        if restricted & (role.group_id | role.implied_ids | role.trans_implied_ids):
            raise AccessError(
                self.env._(
                    "You are not allowed to assign roles that grant "
                    "Foodcoop Administration privileges. "
                    "Please contact a system administrator."
                )
            )

    @api.model_create_multi
    def create(self, vals_list):
        role_ids = {vals["role_id"] for vals in vals_list if vals.get("role_id")}
        for role in self.env["res.users.role"].browse(role_ids):
            self._check_role_privilege(role)
        return super().create(vals_list)

    def write(self, vals):
        if "role_id" in vals:
            role = self.env["res.users.role"].browse(vals["role_id"])
            self._check_role_privilege(role)
        return super().write(vals)
