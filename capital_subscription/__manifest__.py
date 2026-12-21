# Copyright (C) 2016-Today: La Louve (<http://www.lalouve.net/>)
# Copyright (C) 2019-Today: Druidoo (<https://www.druidoo.io>)
# @author: Sylvain LE GAL (https://twitter.com/legalsylvain)
# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).

{
    "name": "Capital Subscription",
    "version": "18.0.1.0.1",
    "category": "Accounting",
    "summary": "Provide extra accounting features for Capital Subscription",
    "author": "La Louve, Druidoo",
    "website": "https://github.com/AwesomeFoodCoops/odoo-production",
    "license": "AGPL-3",
    "depends": [
        "account",
        "barcodes_generator_partner",
    ],
    "data": [
        "data/data_product_product.xml",
        "security/res_groups.xml",
        "security/ir.model.access.csv",
        "security/ir_rule.xml",
        "views/action.xml",
        "views/view_capital_fundraising_wizard.xml",
        "views/view_product_template.xml",
        "views/view_res_partner.xml",
        "views/view_account_move.xml",
        "views/view_account_move_reversal.xml",
        "views/view_account_journal.xml",
        "views/view_capital_fundraising_deficit.xml",
        "views/view_capital_fundraising_partner_type.xml",
        "views/view_capital_fundraising_category.xml",
        "views/view_capital_fundraising.xml",
        "views/view_account_payment_term.xml",
        "views/menu.xml",
    ],
    "demo": [
        "demo/account_payment_term.xml",
        "demo/account_account.xml",
        "demo/account_journal.xml",
        "demo/product_category.xml",
        "demo/product_product.xml",
        "demo/capital_fundraising.xml",
        "demo/capital_fundraising_partner_type.xml",
        "demo/capital_fundraising_category.xml",
        "demo/capital_fundraising_category_line.xml",
        "demo/res_partner.xml",
    ],
    "installable": True,
}
