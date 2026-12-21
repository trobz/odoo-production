from odoo.tests.common import TransactionCase, new_test_user, tagged


@tagged("post_install", "-at_install")
class TestViewAccess(TransactionCase):
    def test_only_print_category_managers_read_views(self):
        """Choosing the pricetag template needs the views, other users do not."""
        user = new_test_user(self.env, "views_user")
        manager = new_test_user(
            self.env,
            "views_manager",
            groups="base.group_user,coop_default_pricetag.group_food_manager",
        )
        View = self.env["ir.ui.view"]
        self.assertFalse(View.with_user(user).has_access("read"))
        self.assertTrue(View.with_user(manager).has_access("read"))
        self.assertFalse(View.with_user(manager).has_access("write"))

        category = self.env["product.print.category"].search([], limit=1)
        self.assertTrue(category.with_user(user).get_xml_id_view())
        category.with_user(user).web_read(
            {"qweb_view_id": {"fields": {"display_name": {}}}}
        )
