from odoo.tests.common import TransactionCase
from odoo.tools import html2plaintext


class TestMailMessage(TransactionCase):
    def test_task_description_without_tracking_is_body(self):
        task = self.env["project.task"].create({"name": "Task for message"})
        msg = self.env["mail.message"].create(
            {
                "body": "Body only",
                "message_type": "comment",
                "model": "project.task",
                "res_id": task.id,
            }
        )
        msg._compute_task_description()
        self.assertEqual(html2plaintext(msg.task_description).strip(), "Body only")

    def test_tracked_values_are_escaped(self):
        task = self.env["project.task"].create({"name": "Before"})
        self.flush_tracking()
        task.name = "<b>After</b>"
        self.flush_tracking()
        msg = task.message_ids.filtered("tracking_value_ids")[:1]
        self.assertIn("&lt;b&gt;After&lt;/b&gt;", msg.task_description)
        self.assertNotIn("<b>", msg.task_description)
        self.assertIn("<ul>", msg.task_description)
        self.assertIn("Before =&gt; ", msg.task_description)

    def flush_tracking(self):
        self.env.flush_all()
        self.cr.precommit.run()
