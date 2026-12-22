from odoo import SUPERUSER_ID, api


def migrate(cr, version):
    """Replace the PINs stored as plain text by their hash."""
    cr.execute(
        """
        SELECT 1 FROM information_schema.columns
        WHERE table_name = 'res_users' AND column_name = 'pos_security_pin'
        """
    )
    if not cr.fetchone():
        return
    env = api.Environment(cr, SUPERUSER_ID, {})
    crypt_context = env["res.users"]._pos_pin_crypt_context()
    cr.execute(
        """
        SELECT id, pos_security_pin FROM res_users
        WHERE pos_security_pin IS NOT NULL AND pos_security_pin != ''
        """
    )
    for user_id, pin in cr.fetchall():
        cr.execute(
            "UPDATE res_users SET pos_security_pin_hash = %s WHERE id = %s",
            (crypt_context.hash(pin), user_id),
        )
    cr.execute("ALTER TABLE res_users DROP COLUMN pos_security_pin")
