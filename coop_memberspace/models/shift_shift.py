from datetime import datetime, timedelta

from odoo import api, fields, models
from odoo.osv import expression
from odoo.tools import DEFAULT_SERVER_DATETIME_FORMAT as DTF


class ShiftShift(models.Model):
    _inherit = "shift.shift"

    ticket_seats_available = fields.Integer(compute="_compute_ticket_seats_shift")
    ticket_seats_max = fields.Integer(compute="_compute_ticket_seats_shift")
    css_color_style = fields.Char(compute="_compute_css_color_style")

    def _compute_css_color_style(self):
        """
        - Start within 3 days:
            color: #fbd4d4; background-color: #ee2c2c;
        - More than 75% of seats are available on a future shift:
            color: #664200; background-color: #ffa500;
        - Between 50% and 75% of seats are available on a future shift:
            color: #665600; background-color: #ffd700
        - Less than 50% of seats are available on a future shift:
            color: #665b4e; background-color: #ffe4c4
        """
        today = fields.Datetime.now()
        tomorrow = today + timedelta(days=3)
        for shift in self:
            css_color_style = ""
            if (
                shift.ticket_seats_available > 0
                and shift.date_begin >= today
                and shift.date_begin <= tomorrow
            ):
                css_color_style = "color: #fbd4d4; background-color: #ee2c2c;"
            elif shift.ticket_seats_max > 0:
                available_rate = round(
                    shift.ticket_seats_available / shift.ticket_seats_max, 2
                )
                if available_rate > 0.75:
                    css_color_style = "color: #664200; background-color: #ffa500;"
                elif available_rate >= 0.5:
                    css_color_style = "color: #665600; background-color: #ffd700"
                else:
                    css_color_style = "color: #665b4e; background-color: #ffe4c4"
            shift.css_color_style = css_color_style

    @api.depends("shift_ticket_ids")
    @api.depends_context("shift_exchange_policy")
    def _compute_ticket_seats_shift(self):
        ctx = self._context
        for shift in self:
            ticket_seats_available = ticket_seats_max = 0
            if shift.shift_ticket_ids:
                shift_tickets = shift.shift_ticket_ids
                shift_exchange_policy = ctx.get("shift_exchange_policy")
                if shift_exchange_policy == "registraion":
                    shift_tickets = self.env["shift.ticket"]
                elif shift_exchange_policy == "registraion_standard":
                    shift_tickets = shift_tickets.filtered(
                        lambda t: not t.sudo().product_id.shift_type_id.is_ftop
                    )
                ticket_seats_available = sum(shift_tickets.mapped("seats_available"))
                ticket_seats_max = sum(shift_tickets.mapped("seats_max"))
            shift.ticket_seats_available = ticket_seats_available
            shift.ticket_seats_max = ticket_seats_max

    @api.model
    def _get_exchange_period_domain(self):
        """Period in which members can pick the shift they get in exchange."""
        days = int(
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("coop.shift.shift_replacement_duration", 90)
        )
        now = fields.Datetime.now()
        return [
            ("date_begin", ">=", now),
            ("date_begin", "<=", now + timedelta(days=days)),
        ]

    def _has_free_seat(self):
        self.ensure_one()
        return (
            self.seats_availability == "unlimited"
            or self.seats_reserved < self.seats_max
        )

    @api.model
    def _search_exchangeable_shifts(self, domain):
        """Shifts that members can pick directly, without another member's
        registration, in exchange for one of their own."""
        policy = (
            self.env["ir.config_parameter"]
            .sudo()
            .get_param("coop.shift.shift_exchange_policy", "registraion")
        )
        domain = expression.AND(
            [
                domain,
                self._get_exchange_period_domain(),
                [("state", "not in", ("cancel", "done"))],
            ]
        )
        if policy != "registraion_standard_ftop":
            domain = expression.AND([domain, [("shift_type_id.is_ftop", "=", False)]])
        return (
            self.with_context(shift_exchange_policy=policy)
            .search(domain, order="date_begin")
            .filtered(lambda s: s.ticket_seats_available > 0 and s._has_free_seat())
        )

    def get_coordinators(self, get_alias_coordinator=False):
        self.ensure_one()
        # Function return name of the coordinators with format:
        #   A, B, C, D
        shift = self
        coordinators = shift.user_ids and shift.user_ids.mapped("name") or []
        coordinators = ", ".join(coordinators) if coordinators else ""
        if get_alias_coordinator:
            # Get alias coordinator
            alias_coordinator = self.env["memberspace.alias"].search(
                [
                    ("shift_id", "=", shift.shift_template_id.id),
                    ("type", "=", "coordinator"),
                ],
                limit=1,
            )
            alias_coordinator = (
                alias_coordinator.alias_id.display_name if alias_coordinator else ""
            )
            return coordinators, alias_coordinator
        return coordinators

    def _can_see_expected_attendee(self):
        """Members only see who attends the shifts offered to them.

        That is an upcoming shift with a free seat, or one they are registered for.
        """
        self.ensure_one()
        if self.env.user._is_internal():
            return True
        shift = self.sudo()
        if (
            not shift.exists()
            or shift.state in ("cancel", "done")
            or shift.date_begin < fields.Datetime.now()
        ):
            return False
        return (
            shift.seats_availability == "unlimited"
            or shift.seats_reserved < shift.seats_max
            or self.env.user.partner_id
            in shift.registration_ids.filtered(lambda r: r.state != "cancel").partner_id
        )

    def get_expected_attendee(self):
        self.ensure_one()
        if not self._can_see_expected_attendee():
            return []
        registrations = self.sudo().registration_ids.filtered(
            lambda r: r.state in ("draft", "open", "replacing")
        )
        partners = registrations.mapped("name")
        return partners

    @api.model
    def fetch_ftop_ticket(self, shift_id):
        msg = ""
        args = [("shift_id", "=", shift_id), ("shift_type", "=", "ftop")]
        ticket = self.env["shift.ticket"].search(args, limit=1)
        return ticket.ids, msg

    @api.model
    def register_ftop_shift(self, shift_id):
        """Create a ftop shift registration for the current user.

        Returns (registration_id, [coordinators_name, coordinators_alias], msg).
        registration_id is False when no ticket is available or an error occurs.
        """
        if "lang" not in self.env.context:
            self = self.with_context(lang=self.env.user.lang)

        shift = self.sudo().browse(shift_id)
        if not shift.exists() or shift.state == "cancel":
            return (
                False,
                [],
                self.env._("This shift is not available for registration."),
            )
        if shift.date_begin <= fields.Datetime.now():
            return (
                False,
                [],
                self.env._("You cannot register for a shift that has already started."),
            )
        if shift.shift_template_id and shift.shift_template_id.is_technical:
            return (
                False,
                [],
                self.env._("This shift is not available for registration."),
            )

        partner = self.env.user.partner_id
        already_registered = (
            self.env["shift.registration"]
            .sudo()
            .search(
                [
                    ("shift_id", "=", shift_id),
                    ("partner_id", "=", partner.id),
                    ("state", "!=", "cancel"),
                ],
                limit=1,
            )
        )
        if already_registered:
            return False, [], self.env._("You are already registered for this shift.")

        ticket_ids, msg = self.sudo().fetch_ftop_ticket(shift_id)
        if not ticket_ids:
            return False, [], msg
        # Members have no create access on registrations: create it as sudo
        # once the checks above passed.
        registration = (
            self.env["shift.registration"]
            .sudo()
            .create(
                {
                    "state": "draft",
                    "partner_id": partner.id,
                    "shift_id": shift_id,
                    "shift_ticket_id": ticket_ids[0],
                    "related_extension_id": False,
                }
            )
        )
        coordinators = (
            self.env["shift.registration"]
            .sudo()
            .get_coordinators(registration.id, get_alias_coordinator=True)
        )
        return registration.id, list(coordinators), msg

    @api.model
    def get_domain_programmer_un_extra(self, days=1):
        user = self.env.user
        tmpl = user.partner_id.tmpl_reg_line_ids.filtered(lambda r: r.is_current)
        domain = []
        if tmpl:
            domain = [
                ("shift_template_id.is_technical", "=", False),
                (
                    "shift_template_id",
                    "not in",
                    tmpl.mapped("shift_template_id.id"),
                ),
                (
                    "date_begin",
                    ">",
                    (datetime.now() + timedelta(days=days)).strftime(DTF),
                ),
                "|",
                ("registration_ids", "=", False),
                ("registration_ids.partner_id", "not in", user.partner_id.ids),
                ("shift_template_id.shift_type_id.is_ftop", "=", False),
                ("state", "!=", "cancel"),
            ]
        return domain
