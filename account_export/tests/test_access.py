from odoo.tests.common import TransactionCase, new_test_user


class TestAccountExportAccess(TransactionCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user = new_test_user(
            cls.env,
            login="test_account_export",
            groups="base.group_user,account_export.group_account_export",
        )

    def test_group_only_grants_write_on_export_models(self):
        """The group reads the accounting data but only edits the exports."""
        group = self.env.ref("account_export.group_account_export")
        writable = group.model_access.filtered(
            lambda a: a.perm_write or a.perm_create or a.perm_unlink
        )
        self.assertEqual(
            set(writable.model_id.mapped("model")),
            {
                "account.export",
                "account.export.config",
                "account.export.config.field",
            },
        )

    def test_export_user_access(self):
        for model in ("account.move.line", "account.journal", "account.tax"):
            records = self.env[model].with_user(self.user)
            self.assertTrue(records.has_access("read"), model)
            for operation in ("write", "create", "unlink"):
                self.assertFalse(records.has_access(operation), (model, operation))
        config = (
            self.env["account.export.config"]
            .with_user(self.user)
            .create({"name": "Test"})
        )
        export = (
            self.env["account.export"]
            .with_user(self.user)
            .create({"config_id": config.id})
        )
        export.date_from = "2026-01-01"
        self.assertTrue(export.action_create_report())
