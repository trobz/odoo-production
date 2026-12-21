import logging

from odoo import api, fields, models
from odoo.exceptions import UserError
from odoo.tools.safe_eval import safe_eval

_logger = logging.getLogger(__name__)


class ResPartner(models.Model):
    _inherit = "res.partner"

    related_user_id = fields.Many2one(
        comodel_name="res.users", compute="_compute_related_user", string="Related User"
    )

    def _compute_related_user(self):
        """
        Function to compute the related user of the partner
        """
        ResUsers = self.env["res.users"]
        for partner in self:
            related_users = ResUsers.search([("partner_id", "=", partner.id)], limit=1)
            partner.related_user_id = related_users and related_users[0] or False

    @api.model
    def get_warning_member_state(self):
        IrConfig = self.env["ir.config_parameter"]
        warning_member_state = (
            safe_eval(IrConfig.sudo().get_param("warning_member_state")) or {}
        )
        member_state = {}
        if not (
            self.cooperative_state and self.cooperative_state in warning_member_state
        ):
            member_state = warning_member_state.get("none", {})
        else:
            member_state = warning_member_state.get(self.cooperative_state, {})
        return (
            self.env._(member_state.get("alert", "")),
            self.env._(member_state.get("message", "")),
            member_state.get("css-class", ""),
        )

    public_avatar = fields.Boolean(help="Public your avatar in website", default=True)
    public_mobile = fields.Boolean(help="Public your mobile in website", default=False)
    public_email = fields.Boolean(
        "Public Email Address",
        help="Public your email address on website",
        default=False,
    )

    show_email_receipt = fields.Boolean(compute="_compute_show_email_receipt")

    def _compute_show_email_receipt(self):
        has_email_config = bool(
            self.env["pos.config"]
            .sudo()
            .search([("receipt_options", "in", ("3", "4"))], limit=1)
        )
        for record in self:
            record.show_email_receipt = has_email_config

    def create_memberspace_user(self):
        """
        This function is used to create user for existing partner when installing
        module coop_memberspace
        """
        # portal group
        portal_group = self.env.ref("base.group_portal")
        # memberspace group
        memberspace_group = self.env.ref("coop_memberspace.group_memberspace")
        Users = self.env["res.users"].with_context(no_check_validate_email=True)
        new_users = self.env["res.users"]
        vals = Users.with_context(
            default_groups_id=[(6, 0, [portal_group.id, memberspace_group.id])]
        ).default_get(list(Users._fields.keys()))
        for member in self:
            sql = """
                SELECT id
                FROM res_users
                WHERE login = %s
                LIMIT 1
            """
            self.env.cr.execute(sql, (member.email,))
            user = self.env.cr.fetchone()
            if user:
                user = Users.browse(user[0])
            try:
                with self.env.cr.savepoint():
                    if not user:
                        vals.update(
                            {
                                "partner_id": member.id,
                                "name": member.name,
                                "login": member.email,
                                "email": member.email,
                                "image_1920": member.image_1920,
                            }
                        )
                        # Users.with_context(no_reset_password=True).create(vals)
                        new_users |= Users.create(vals)
                    elif user.active:
                        user.partner_id = member.id
            except Exception as e:
                _logger.exception(e)
                self.env.invalidate_all()
        return new_users

    @api.model
    @api.private
    def cron_create_user_for_members(
        self, limit=100, check_welcome_email=False, welcome_email=False
    ):
        welcome_email_domain = (
            check_welcome_email
            and "AND welcome_email is {welcome_email}".format(
                welcome_email=welcome_email and "True" or "False"
            )
            or ""
        )
        sql = f"""
            SELECT rp.id
            FROM res_partner rp
            LEFT JOIN res_users ru ON
                (ru.partner_id = rp.id OR rp.email = ru.login)
            WHERE ru.partner_id ISNULL
                AND rp.is_member IS True
                AND rp.is_worker_member IS True
                AND rp.email NOTNULL
                {welcome_email_domain}
            LIMIT %s
        """
        self.env.cr.execute(sql, (limit,))
        partner_ids = [p[0] for p in self.env.cr.fetchall()]
        if not partner_ids:
            return False
        members = self.browse(partner_ids)
        members.create_memberspace_user()

    @api.model
    def get_partner_gender_website(self):
        if self.gender == "male":
            return self.env._("Man")
        elif self.gender == "female":
            return self.env._("Female")
        return self.env._("Other")

    @api.model
    def set_profile_visibility(self, field, value):
        """Update a visibility flag on the current user's partner."""
        allowed = {"public_avatar", "public_mobile", "public_email"}
        if field not in allowed:
            raise UserError(self.env._("Invalid field: %s") % field)
        self.env.user.partner_id.write({field: value})
        return True
