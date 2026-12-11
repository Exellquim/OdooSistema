from odoo import fields, models


class AccountPaymentInvoiceWizard(models.TransientModel):
    _name = 'account.payment.invoice.wizard'
    _description = 'Seleccionar facturas para pago'

    payment_id = fields.Many2one('account.payment', string='Payment')
    partner_id = fields.Many2one(
        'res.partner', related='payment_id.partner_id', readonly=True
    )
    payment_type = fields.Selection(
        related='payment_id.payment_type', readonly=True
    )
    invoice_ids = fields.Many2many(
        'account.move',
        string='Invoices',
        domain="[('partner_id', '=', partner_id), "
               "('state', '=', 'posted'), "
               "('payment_state', 'not in', ['paid', 'reversed', 'in_payment']), "
               "('move_type', 'in', ['out_invoice', 'in_invoice'])]"
    )

    def action_add_invoices(self):
        self.ensure_one()
        lines = [(5, 0, 0)]

        for invoice in self.invoice_ids:
            lines.append((0, 0, {
                'invoice_id': invoice.id,
                'already_paid': invoice.amount_total - invoice.amount_residual,
                'amount_residual': invoice.amount_residual,
                'amount_untaxed': invoice.amount_untaxed,
                'amount_tax': invoice.amount_tax,
                'amount_total': invoice.amount_total,
            }))

        self.payment_id.reconcile_invoice_ids = lines
        return {'type': 'ir.actions.act_window_close'}
