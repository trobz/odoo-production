from odoo.exceptions import AccessError
from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestCompanyRules(TransactionCase):
    """Capital fundraising records stay inside their company."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.company_a = cls.env.company
        cls.company_b = cls.env["res.company"].create({"name": "Other Coop"})
        groups = "account.group_account_manager"
        cls.user_a = new_test_user(cls.env, "cf_user_a", groups=groups)
        cls.user_ab = new_test_user(
            cls.env,
            "cf_user_ab",
            groups=groups,
            company_ids=[(6, 0, (cls.company_a | cls.company_b).ids)],
        )
        cls.records_a = cls._create_records(cls.company_a)
        cls.records_b = cls._create_records(cls.company_b)

    @classmethod
    def _create_records(cls, company):
        journal = cls.env["account.journal"].create(
            {
                "name": "Capital",
                "code": "CAPT",
                "type": "sale",
                "company_id": company.id,
            }
        )
        fundraising = cls.env["capital.fundraising"].create(
            {
                "name": "Fundraising",
                "company_id": company.id,
                "journal_id": journal.id,
            }
        )
        partner_type = cls.env["capital.fundraising.partner.type"].create(
            {"name": "Type"}
        )
        category = cls.env["capital.fundraising.category"].create(
            {
                "name": "Category",
                "fundraising_id": fundraising.id,
                "product_id": cls.env["product.product"].create({"name": "Share"}).id,
                "line_ids": [(0, 0, {"fundraising_partner_type_id": partner_type.id})],
                "deficit_share_amount_ids": [
                    (0, 0, {"start_date": "2026-01-01", "amount_by_share": 1})
                ],
            }
        )
        return [
            fundraising,
            category,
            category.line_ids,
            category.deficit_share_amount_ids,
        ]

    def _visible(self, records, user, companies):
        model = records.with_user(user).with_context(allowed_company_ids=companies.ids)
        return model.search([("id", "in", records.ids)])

    def test_other_company_is_hidden(self):
        for own, other in zip(self.records_a, self.records_b, strict=True):
            with self.subTest(model=own._name):
                both = own | other
                self.assertEqual(self._visible(both, self.user_a, self.company_a), own)
                with self.assertRaises(AccessError):
                    other.with_user(self.user_a).write({"create_uid": self.user_a.id})

    def test_multi_company_user_sees_selected_companies(self):
        companies = self.company_a | self.company_b
        for own, other in zip(self.records_a, self.records_b, strict=True):
            with self.subTest(model=own._name):
                both = own | other
                self.assertEqual(self._visible(both, self.user_ab, companies), both)
                self.assertEqual(
                    self._visible(both, self.user_ab, self.company_b), other
                )

    def test_deficit_without_category_stays_visible(self):
        deficit = self.env["capital.fundraising.deficit"].create(
            {"start_date": "2026-01-01", "amount_by_share": 1}
        )
        self.assertEqual(self._visible(deficit, self.user_a, self.company_a), deficit)
