import logging
from datetime import timedelta

from passlib.context import CryptContext

from odoo import api, fields, models
from odoo.exceptions import AccessError, UserError, ValidationError

from odoo.addons.base.models.res_users import MIN_ROUNDS

_logger = logging.getLogger(__name__)

PIN_MIN_LENGTH = 6
PIN_MAX_FAILURES = 5
PIN_LOCK_MINUTES = 15


class ResUsers(models.Model):
    _inherit = "res.users"

    # Only a hash of the PIN is stored: the PIN itself is never read back.
    pos_security_pin = fields.Char(
        string="POS Security PIN",
        help="Numeric PIN to authorize credit payment validation in the Point of Sale. "
        "At least 6 digits. Leave empty to keep the current PIN.",
        groups="point_of_sale.group_pos_manager",
        compute="_compute_pos_security_pin",
        inverse="_inverse_pos_security_pin",
        copy=False,
    )
    pos_security_pin_hash = fields.Char(groups="base.group_system", copy=False)
    pos_security_pin_set = fields.Boolean(
        string="POS Security PIN Set",
        compute="_compute_pos_security_pin",
        groups="point_of_sale.group_pos_manager",
    )
    pos_pin_failure_count = fields.Integer(groups="base.group_system", copy=False)
    pos_pin_locked_until = fields.Datetime(groups="base.group_system", copy=False)

    @api.model
    def _pos_pin_crypt_context(self):
        # Unlike the password context, plain text values are never accepted
        rounds = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("password.hashing.rounds", 0)
        )
        return CryptContext(
            ["pbkdf2_sha512"], pbkdf2_sha512__rounds=max(MIN_ROUNDS, int(rounds))
        )

    @api.depends("pos_security_pin_hash")
    def _compute_pos_security_pin(self):
        for user in self:
            user.pos_security_pin = False
            user.pos_security_pin_set = bool(user.sudo().pos_security_pin_hash)

    def _inverse_pos_security_pin(self):
        for user in self:
            pin = user.pos_security_pin
            if not pin:
                continue
            self._check_pos_security_pin_format(pin)
            user.sudo().pos_security_pin_hash = self._pos_pin_crypt_context().hash(pin)

    def action_clear_pos_security_pin(self):
        self.check_access("write")
        self.sudo().pos_security_pin_hash = False

    @api.model
    def _check_pos_security_pin_format(self, pin):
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
    def _verify_pos_security_pin(self, manager, pin):
        try:
            return self._pos_pin_crypt_context().verify(
                str(pin), manager.pos_security_pin_hash
            )
        except ValueError:
            # Not a hash made by this context
            return False

    @api.model
    def verify_pos_manager_pin(self, login, pin, partner_id=None, amount=None):
        """Verify a POS manager PIN server-side, returning only a boolean.

        The PIN is never sent to the client; only its hash is stored. After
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
                ("pos_security_pin_hash", "!=", False),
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
        if not self._verify_pos_security_pin(manager, pin):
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
