from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCompanyRules(TransactionCase):
    def test_label_of_other_company_is_hidden(self):
        company_b = self.env["res.company"].create({"name": "Other Coop"})
        Label = self.env["product.label"]
        shared, own, other = Label.create(
            [
                {"code": "SHARED", "name": "Shared"},
                {"code": "OWN", "name": "Own", "company_id": self.env.company.id},
                {"code": "OTHER", "name": "Other", "company_id": company_b.id},
            ]
        )
        labels = shared | own | other
        user = new_test_user(
            self.env,
            "label_user",
            groups="base.group_user,coop_default_pricetag.group_food_manager",
        )
        self.assertEqual(
            Label.with_user(user).search([("id", "in", labels.ids)]), shared | own
        )
        with self.assertRaises(AccessError):
            other.with_user(user).write({"name": "Changed"})
        user.company_ids |= company_b
        self.assertEqual(
            Label.with_user(user)
            .with_context(allowed_company_ids=user.company_ids.ids)
            .search([("id", "in", labels.ids)]),
            labels,
        )
