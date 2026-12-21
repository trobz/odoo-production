from odoo import api, models
from odoo.exceptions import AccessError


class PosPayment(models.Model):
    _inherit = "pos.payment"

    @api.model_create_multi
    def create(self, vals_list):
        # pos_payment_credit changes the customer's credit when a credit payment
        # without transaction is created. The POS screen always sets one, because
        # it runs the approved operation first.
        if self.env["pos.credit.approval"]._is_approval_required():
            for vals in vals_list:
                method = self.env["pos.payment.method"].browse(
                    vals.get("payment_method_id")
                )
                if (
                    method.use_payment_terminal == "credit"
                    and vals.get("amount")
                    and not vals.get("transaction_id")
                ):
                    raise AccessError(
                        self.env._(
                            "A Point of Sale manager must approve this credit "
                            "operation."
                        )
                    )
        return super().create(vals_list)
