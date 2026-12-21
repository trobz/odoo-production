from odoo.tests.common import TransactionCase, new_test_user


class TestBarcodeWizardBadgeReprint(TransactionCase):
    """Replacing a lost card as member-office staff, without sudo, still runs the
    badge reprint logic of this module."""

    def test_member_office_replaces_barcode_and_badge_is_to_print(self):
        env = self.env(context=dict(self.env.context, tracking_disable=True))
        env.company.reprint_change_field_ids = env["ir.model.fields"].search(
            [("model", "=", "res.partner"), ("name", "=", "barcode")]
        )
        bdm_user = new_test_user(
            env,
            login="test_badge_bdm",
            groups="base.group_user,coop_membership.group_membership_bdm_saisie",
        )
        partner = env["res.partner"].create(
            {
                "name": "Test Badge Member",
                "barcode_rule_id": env.ref("coop_membership.coop_member_barcode").id,
            }
        )
        partner.generate_base()
        partner.generate_barcode()
        partner.badge_to_print = False
        old_barcode = partner.barcode

        env["res.partner.generate.barcode.wizard"].with_user(bdm_user).with_context(
            active_id=partner.id
        ).create({}).create_new_barcode()

        self.assertNotEqual(partner.barcode, old_barcode)
        self.assertTrue(partner.badge_to_print)
