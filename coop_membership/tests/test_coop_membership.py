from odoo.exceptions import UserError

from .common import CoopMembershipTest


class TestCoopMembership(CoopMembershipTest):
    def test_member_not_concerned_to_up_to_date(self):
        """Test the Member Status."""

        partner = self.standard_member_1

        self.assertEqual(
            partner.cooperative_state,
            "not_concerned",
            "Member Status: not Concerned state",
        )

        self.assertEqual(partner.is_member, False, "Member: not is member False")

        wiz = self.CapitalFundWizard.create(
            {
                "date_invoice": self.date_invoice,
                "partner_id": partner.id,
                "category_id": self.capital_fundraising_category_A,
                "share_qty": 120,
                "payment_journal_id": self.payment_journal_id,
                "confirm_payment": True,
                "payment_term_id": self.payment_term_id,
            }
        )

        invoice_dict = wiz.button_confirm()
        invoice = self.env[invoice_dict["res_model"]].browse(invoice_dict["res_id"])
        self.assertEqual(invoice.is_capital_fundraising, 1)
        self.assertEqual(
            invoice.fundraising_category_id.id, self.capital_fundraising_category_A
        )
        self.assertEqual(invoice.invoice_line_ids[0].quantity, 120)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.payment_state, "paid")

        self.assertEqual(partner.cooperative_state, "unsubscribed")
        self.assertEqual(partner.is_member, True)
        self.assertEqual(partner.is_unsubscribed, True)

        shift_ticket = self.ShiftTemplateTicket.search(
            [
                ("shift_template_id", "=", self.shift_template_id),
                ("shift_type", "=", "standard"),
            ],
            limit=1,
        )

        self.ShiftTemplateRegLine.create(
            {
                "shift_template_id": self.shift_template_id,
                "shift_ticket_id": shift_ticket.id,
                "partner_id": partner.id,
                "date_begin": self.date_invoice,
                "date_end": self.date_invoice,
            }
        )
        self.assertEqual(partner.is_member, True)
        self.assertEqual(partner.is_unsubscribed, False)
        self.assertEqual(partner.cooperative_state, "up_to_date")

    def _create_capital_invoice(self, confirm_payment):
        wizard = self.CapitalFundWizard.create(
            {
                "date_invoice": self.date_invoice,
                "partner_id": self.standard_member_1.id,
                "category_id": self.capital_fundraising_category_A,
                "share_qty": 10,
                "payment_journal_id": self.payment_journal_id,
                "confirm_payment": confirm_payment,
                "payment_term_id": self.payment_term_id,
            }
        )
        action = wizard.button_confirm()
        return self.env[action["res_model"]].browse(action["res_id"])

    def test_refund_unpaid_capital_subscription_refused(self):
        invoice = self._create_capital_invoice(confirm_payment=False)
        self.assertEqual(invoice.state, "posted")
        self.assertEqual(invoice.payment_state, "not_paid")
        with self.assertRaisesRegex(UserError, "has not been paid"):
            invoice.action_reverse_capital_subscription()

    def test_refund_paid_capital_subscription_allowed(self):
        invoice = self._create_capital_invoice(confirm_payment=True)
        self.assertEqual(invoice.payment_state, "paid")
        action = invoice.action_reverse_capital_subscription()
        self.assertEqual(action["res_model"], "account.move.reversal")
