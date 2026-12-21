from odoo import api, models


class PosPaymentMethod(models.Model):
    _inherit = "pos.payment.method"

    @api.model
    def _get_credit_approval(self, partner_id, amount):
        """Return the approval to consume, and the error to report if missing."""
        Approval = self.env["pos.credit.approval"]
        if not Approval._is_approval_required():
            return Approval, None
        approval = Approval._find_valid(partner_id, amount)
        if approval:
            return approval, None
        return approval, {
            "status": "error",
            "error": self.env._(
                "A Point of Sale manager must approve this credit operation."
            ),
        }

    @api.model
    def pos_payment_credit_payment(self, partner_id, amount, order_id=None):
        approval, error = self._get_credit_approval(partner_id, amount)
        if error:
            return error
        result = super().pos_payment_credit_payment(partner_id, amount, order_id)
        if result.get("status") == "success":
            approval.used = True
        return result

    @api.model
    def pos_payment_credit_refund(self, partner_id, amount, order_id=None):
        approval, error = self._get_credit_approval(partner_id, -amount)
        if error:
            return error
        result = super().pos_payment_credit_refund(partner_id, amount, order_id)
        if result.get("status") == "success":
            approval.used = True
        return result
