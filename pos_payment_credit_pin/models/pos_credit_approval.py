from datetime import timedelta

from odoo import api, fields, models
from odoo.tools import float_compare

APPROVAL_VALIDITY_MINUTES = 5


class PosCreditApproval(models.Model):
    """Approval of one credit operation, given by a manager with their PIN.

    Only the server creates approvals (see ``verify_pos_manager_pin``). Each one
    is valid once, for one cashier, customer and amount.
    """

    _name = "pos.credit.approval"
    _description = "POS Credit Payment Approval"
    _order = "id desc"
    _rec_name = "partner_id"

    user_id = fields.Many2one(
        "res.users", string="Requested by", required=True, index=True
    )
    manager_id = fields.Many2one("res.users", string="Approved by", required=True)
    partner_id = fields.Many2one(
        "res.partner", string="Customer", required=True, ondelete="cascade"
    )
    amount = fields.Float(
        required=True, help="Positive for a payment, negative for a refund."
    )
    used = fields.Boolean()

    @api.model
    def _is_approval_required(self):
        return not self.env.su and not self.env.user.has_group(
            "point_of_sale.group_pos_manager"
        )

    @api.model
    def _find_valid(self, partner_id, amount):
        """Return the current user's unused approval for this operation."""
        limit_date = fields.Datetime.now() - timedelta(
            minutes=APPROVAL_VALIDITY_MINUTES
        )
        approvals = self.sudo().search(
            [
                ("user_id", "=", self.env.uid),
                ("partner_id", "=", partner_id),
                ("used", "=", False),
                ("create_date", ">=", limit_date),
            ]
        )
        return approvals.filtered(
            lambda a: float_compare(a.amount, amount, precision_digits=2) == 0
        )[:1]
