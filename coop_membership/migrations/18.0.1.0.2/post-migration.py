# License AGPL-3.0 or later (http://www.gnu.org/licenses/agpl.html).


def migrate(cr, version):
    cr.execute(
        "SELECT 1 FROM information_schema.columns "
        "WHERE table_name = 'res_company' "
        "AND column_name = 'stock_move_sms_validation'"
    )
    if not cr.fetchone():
        return

    cr.execute(
        "UPDATE res_company SET stock_move_sms_validation = false "
        "WHERE stock_move_sms_validation = true"
    )
