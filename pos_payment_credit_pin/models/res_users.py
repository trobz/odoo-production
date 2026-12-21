import logging
from datetime import timedelta

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError
from odoo.tools import consteq

_logger = logging.getLogger(__name__)

PIN_MIN_LENGTH = 6
PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 15


class ResUsers(models.Model):
    _inherit = "res.users"

    pos_security_pin = fields.Char(
        string="POS Security PIN",
        help="Numeric PIN to authorize credit payment validation in the Point of Sale. "
        "At least 6 digits.",
        groups="point_of_sale.group_pos_manager",
        copy=False,
    )
    pos_pin_failure_count = fields.Integer(groups="base.group_system", copy=False)
    pos_pin_locked_until = fields.Datetime(groups="base.group_system", copy=False)

    @api.constrains("pos_security_pin")
    def _check_pos_security_pin(self):
        for user in self:
            pin = user.pos_security_pin
            if not pin:
                continue
            if not pin.isdigit():
                raise ValidationError(
                    self.env._("POS Security PIN must contain only digits.")
                )
            if len(pin) < PIN_MIN_LENGTH:
                raise ValidationError(
                    self.env._(
                        "POS Security PIN must contain at least %s digits.",
                        PIN_MIN_LENGTH,
                    )
                )

    @api.model
    def verify_pos_manager_pin(self, login, pin, partner_id=None, amount=None):
        """Verify a POS manager PIN server-side, returning only a boolean.

        The PIN is never sent to the client; comparison is constant-time. After
        several wrong PINs, the manager's PIN is locked for a while.

        With a customer and an amount, a correct PIN also records the approval
        that the server requires to run this credit operation.
        """
        if not self.env.user.has_group("point_of_sale.group_pos_user"):
            raise AccessError(
                self.env._("Only Point of Sale users can verify a manager PIN.")
            )
        if not login or not pin:
            return False
        manager = self.sudo().search(
            [
                ("login", "=", login),
                ("active", "=", True),
                (
                    "groups_id",
                    "in",
                    self.env.ref("point_of_sale.group_pos_manager").id,
                ),
                ("pos_security_pin", "!=", False),
            ],
            limit=1,
        )
        if not manager:
            return False
        now = fields.Datetime.now()
        if manager.pos_pin_locked_until and manager.pos_pin_locked_until > now:
            raise UserError(
                self.env._(
                    "Too many wrong PINs for this manager. Try again in a few "
                    "minutes, or ask another manager."
                )
            )
        if not consteq(manager.pos_security_pin.encode(), str(pin).encode()):
            manager._register_pos_pin_failure()
            return False
        if manager.pos_pin_failure_count:
            manager.pos_pin_failure_count = 0
        if partner_id and amount:
            self.env["pos.credit.approval"].sudo().create(
                {
                    "user_id": self.env.uid,
                    "manager_id": manager.id,
                    "partner_id": partner_id,
                    "amount": amount,
                }
            )
        return True

    def _register_pos_pin_failure(self):
        """Count a wrong PIN. Concurrent attempts update the same row, so they
        are serialized by the database and cannot exceed the limit."""
        self.ensure_one()
        failures = self.pos_pin_failure_count + 1
        vals = {"pos_pin_failure_count": failures}
        if failures >= PIN_MAX_FAILURES:
            vals = {
                "pos_pin_failure_count": 0,
                "pos_pin_locked_until": fields.Datetime.now()
                + timedelta(minutes=PIN_LOCK_MINUTES),
            }
            _logger.warning(
                "POS manager PIN of user %s locked after %s wrong attempts "
                "(last one by user %s)",
                self.id,
                failures,
                self.env.uid,
            )
        self.write(vals)
