from odoo.upgrade import util

OLD = 'pw_invoice_payment_reconcile-c9f82cc14981f363f6101cef94c97c6a94c9043d'
NEW = 'pw_invoice_payment_reconcile'


def migrate(cr, version):
    cr.execute(
        "SELECT state FROM ir_module_module WHERE name = %s",
        (OLD,)
    )
    result = cr.fetchone()

    if result and result[0] in ('installed', 'to install', 'to upgrade'):
        util.merge_module(cr, OLD, NEW)