from odoo import api, fields, models
from odoo.exceptions import AccessError


class MemberSpaceAlias(models.Model):
    _name = "memberspace.alias"
    _description = "Memberspace Alias"
    _inherit = ["mail.thread"]
    _inherits = {"mail.alias": "alias_id"}

    name = fields.Char(required=True)
    shift_id = fields.Many2one("shift.template", "Shift Template", required=True)
    alias_id = fields.Many2one(
        "mail.alias",
        "Alias",
        ondelete="restrict",
        required=True,
        help="The email address associated with this alias.\
            New emails received will automatically \
            create new conversation assigned to the alias.",
    )
    type = fields.Selection(
        selection=[("coordinator", "Coordinators"), ("team", "Team")],
        default="coordinator",
    )

    @api.model_create_multi
    def create(self, vals_list):
        # Always route to the conversations: the mail.alias record rule only lets
        # shift managers handle such aliases.
        alias_model_id = self.env["ir.model"]._get("memberspace.conversation").id
        alias_parent_model_id = self.env["ir.model"]._get(self._name).id
        for vals in vals_list:
            vals["alias_model_id"] = alias_model_id
            vals["alias_parent_model_id"] = alias_parent_model_id
        memberspace_alias = super(
            MemberSpaceAlias, self.with_context(mail_create_nolog=True)
        ).create(vals_list)
        memberspace_alias.alias_id.write(
            {
                "alias_parent_thread_id": memberspace_alias.id,
                "alias_defaults": {"memberspace_alias_id": memberspace_alias.id},
            }
        )
        return memberspace_alias

    def unlink(self):
        # Cascade-delete mail aliases as well
        # as they should not exist without the memberspace alias.
        aliases = self.mapped("alias_id")
        res = super().unlink()
        aliases.unlink()
        return res


class MailAlias(models.Model):
    _inherit = "mail.alias"

    def write(self, vals):
        # Record rules are checked before the write only: keep shift managers
        # from sending the mail of a team alias to another model.
        routing = {"alias_model_id", "alias_parent_model_id"} & set(vals)
        if routing and not (self.env.su or self.env.user._is_system()):
            expected = {
                "alias_model_id": self.env["ir.model"]
                ._get("memberspace.conversation")
                .id,
                "alias_parent_model_id": self.env["ir.model"]
                ._get("memberspace.alias")
                .id,
            }
            memberspace = self.filtered(
                lambda a: a.alias_parent_model_id.model == "memberspace.alias"
            )
            if memberspace and any(vals[f] != expected[f] for f in routing):
                raise AccessError(
                    self.env._(
                        "You are not allowed to change where the mail of a "
                        "memberspace alias is sent."
                    )
                )
        return super().write(vals)
