"""
Tests for what a portal member can reach over RPC.

Covers:
- registrations, template registrations and leaves limited to the own member
- res.partner read-only for portal members
- member pages and methods still working with these restrictions
"""

from datetime import timedelta

from odoo import fields, http
from odoo.exceptions import AccessError
from odoo.tests import HttpCase, new_test_user, tagged

from .common import MemberspaceCommon


@tagged("post_install", "-at_install")
class TestPortalAccess(MemberspaceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        today = fields.Date.today()
        cls.leave_type = cls.env["shift.leave.type"].create({"name": "Test Leave"})
        cls.leave_a, cls.leave_b = cls.env["shift.leave"].create(
            [
                {
                    "partner_id": partner.id,
                    "type_id": cls.leave_type.id,
                    "start_date": today + timedelta(days=400),
                    "stop_date": today + timedelta(days=430),
                }
                for partner in (cls.partner_a, cls.partner_b)
            ]
        )
        # Required to register on a template
        (cls.partner_a | cls.partner_b).write({"is_worker_member": True})
        cls.template = cls.template_standard.copy({"name": "Test Portal - Access"})
        ticket = cls.template.shift_ticket_ids.filtered(
            lambda t: t.shift_type == "standard"
        )[:1]
        TemplateReg = cls.env["shift.template.registration"].with_context(
            no_default_line=True
        )
        cls.tmpl_reg_a, cls.tmpl_reg_b = TemplateReg.create(
            [
                {
                    "partner_id": partner.id,
                    "shift_template_id": cls.template.id,
                    "shift_ticket_id": ticket.id,
                }
                for partner in (cls.partner_a, cls.partner_b)
            ]
        )
        cls.line_a, cls.line_b = cls.env["shift.template.registration.line"].create(
            [
                {
                    "registration_id": reg.id,
                    "date_begin": today + timedelta(days=500),
                    "date_end": today + timedelta(days=530),
                }
                for reg in (cls.tmpl_reg_a, cls.tmpl_reg_b)
            ]
        )
        cls.env.flush_all()

    def setUp(self):
        super().setUp()
        self.env.invalidate_all()

    def _assert_only_own(self, own, other):
        Model = self.env[own._name].with_user(self.user_a)
        found = Model.search([("id", "in", (own | other).ids)])
        self.assertEqual(found.ids, own.ids)
        self.assertEqual(Model.search([]).partner_id, self.partner_a)
        self.assertTrue(own.with_user(self.user_a).read(["partner_id"]))
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            other.with_user(self.user_a).read(["partner_id"])

    def test_read_own_registrations_only(self):
        self._assert_only_own(self.reg_a, self.reg_b)

    def test_contact_details_of_other_members_not_readable(self):
        Registration = self.env["shift.registration"].with_user(self.user_a)
        rows = Registration.search_read([], ["name", "email", "phone"])
        self.assertIn(self.reg_a.id, [row["id"] for row in rows])
        self.assertNotIn(self.reg_b.id, [row["id"] for row in rows])

    def test_read_own_template_registrations_only(self):
        self._assert_only_own(self.tmpl_reg_a, self.tmpl_reg_b)

    def test_read_own_template_registration_lines_only(self):
        self._assert_only_own(self.line_a, self.line_b)

    def test_read_own_leaves_only(self):
        self._assert_only_own(self.leave_a, self.leave_b)

    def test_internal_user_not_restricted(self):
        """The restrictions only target portal members."""
        user = new_test_user(
            self.env,
            login="shift_user_test",
            groups="base.group_user,coop_shift.group_shift_user,"
            "coop_memberspace.group_memberspace",
        )
        regs = self.reg_a | self.reg_b
        leaves = self.leave_a | self.leave_b
        self.assertEqual(
            regs.with_user(user).search([("id", "in", regs.ids)]).ids, regs.ids
        )
        self.assertEqual(
            set(leaves.with_user(user).search([("id", "in", leaves.ids)]).ids),
            set(leaves.ids),
        )

    def test_partner_not_writable(self):
        """Whatever the state of the core portal rule, which is noupdate."""
        rule = self.env.ref("base.res_partner_portal_public_rule")
        for perm_write in (False, True):
            rule.perm_write = perm_write
            for partner in (self.partner_a, self.partner_b):
                for vals in ({"total_partner_owned_share": 99}, {"comment": "Test"}):
                    with (
                        self.subTest(perm_write=perm_write, partner=partner, vals=vals),
                        self.assertRaises(AccessError),
                    ):
                        partner.with_user(self.user_a).write(vals)

    def test_profile_visibility_still_editable(self):
        self.partner_a.public_email = False
        self.env["res.partner"].with_user(self.user_a).set_profile_visibility(
            "public_email", True
        )
        self.assertTrue(self.partner_a.public_email)

    def test_market_methods_on_other_registration(self):
        """The market needs the dates of a registration the user cannot read."""
        self._put_reg_on_market(self.reg_a | self.reg_b)
        self.env.flush_all()
        self.env.invalidate_all()
        self.user_a.lang = "en_US"
        reg_b = self.reg_b.with_user(self.user_a)
        self.assertEqual(
            [shift["id"] for shift in reg_b.shifts_to_proposal()], self.reg_a.ids
        )
        code, _msg = reg_b.browse().shifts_to_confirm(
            self.reg_b.id, self.reg_a.id, False
        )
        self.assertEqual(code, 1)

    def test_cannot_exchange_registration_of_other_member(self):
        self._put_reg_on_market(self.reg_b)
        self.env.flush_all()
        self.env.invalidate_all()
        with self.assertRaises(AccessError):
            self.env["shift.registration"].with_user(self.user_a).create_proposal(
                False, self.reg_b.id, self.shift_a.id
            )
        self.assertFalse(self.reg_b.exchange_replacing_reg_id)

    def test_exchange_with_registration_on_market(self):
        """The source is the other member's registration on the market,
        the destination is the current member's own registration."""
        self._put_reg_on_market(self.reg_a | self.reg_b)
        self.env.flush_all()
        self.env.invalidate_all()
        self.env["shift.registration"].with_user(self.user_a).create_proposal(
            self.reg_b.id, self.reg_a.id, False
        )
        self.assertTrue(self.reg_a.exchange_replacing_reg_id)
        self.assertEqual(
            self.reg_a.exchange_replacing_reg_id.partner_id, self.partner_a
        )

    def test_own_registration_market_round_trip(self):
        reg = self.reg_a.with_user(self.user_a)
        self.assertEqual(reg.add_shift_regis_to_market()["code"], 1)
        self.assertEqual(self.reg_a.exchange_state, "in_progress")
        reg.remove_shift_regis_from_market()
        self.assertEqual(self.reg_a.exchange_state, "draft")

    def test_seats_count_includes_other_members(self):
        """Seats must not be computed on the visible registrations only."""
        shift = self.shift_b.with_user(self.user_a)
        self.assertEqual(shift.seats_reserved, self.shift_b.sudo().seats_reserved)
        self.assertGreaterEqual(shift.seats_reserved, 1)

    def test_register_ftop_shift(self):
        self.user_a.lang = "en_US"
        ftop_ticket = self.shift_b.shift_ticket_ids.filtered(
            lambda t: t.shift_type == "ftop"
        )
        ftop_ticket.seats_max = 5
        self.env.flush_all()
        self.env.invalidate_all()
        registration_id, _coordinators, msg = (
            self.env["shift.shift"]
            .with_user(self.user_a)
            .register_ftop_shift(self.shift_b.id)
        )
        self.assertTrue(registration_id, msg)
        registration = self.env["shift.registration"].browse(registration_id)
        self.assertEqual(registration.partner_id, self.partner_a)


@tagged("post_install", "-at_install")
class TestPortalPages(HttpCase, MemberspaceCommon):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.user_a.write({"password": "member_a_test", "lang": "en_US"})

    def setUp(self):
        super().setUp()
        self.authenticate(self.user_a.login, "member_a_test")

    def _post(self, url, **data):
        data["csrf_token"] = http.Request.csrf_token(self)
        response = self.url_open(url, data=data)
        self.assertEqual(response.status_code, 200)
        self.partner_a.invalidate_recordset()

    def test_edit_phone(self):
        self._post("/edit-phone", phone="0102030405", mobile="0602030405")
        self.assertEqual(self.partner_a.phone, "0102030405")
        self.assertEqual(self.partner_a.mobile, "0602030405")

    def test_edit_address_ignores_other_fields(self):
        barcode_base = self.partner_a.barcode_base
        self._post("/edit-address", city="Paris", zip="75018", barcode_base="999999")
        self.assertEqual(self.partner_a.city, "Paris")
        self.assertEqual(self.partner_a.zip, "75018")
        self.assertEqual(self.partner_a.barcode_base, barcode_base)

    def test_edit_email_pos_receipt(self):
        self._post("/edit-email-pos-receipt", pos_email_receipt="on")
        self.assertEqual(self.partner_a.pos_email_receipt, "email_pos_receipt")

    def test_member_pages(self):
        self._put_reg_on_market(self.reg_b)
        for url in (
            "/",
            "/mywork",
            "/myteam",
            "/profile",
            "/standard/counter_classic",
            "/standard/counter_extra",
            "/standard/programmer_un_extra",
            "/standard/echange_de_services",
            "/ftop/my_counter",
        ):
            with self.subTest(url=url):
                self.assertEqual(self.url_open(url).status_code, 200)
