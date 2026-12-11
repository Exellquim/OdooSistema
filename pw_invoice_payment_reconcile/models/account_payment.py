# -*- coding: utf-8 -*-
from odoo import api, fields, models, _
from odoo.exceptions import UserError, ValidationError


class AccountPayment(models.Model):
    _inherit = 'account.payment'

    reconcile_invoice_ids = fields.One2many('account.payment.reconcile', 'payment_id', string="Invoices", copy=False)

    def open_invoice_selection_wizard(self):
        self.ensure_one()
        return {
            'name': 'Seleccione las facturas',
            'type': 'ir.actions.act_window',
            'res_model': 'account.payment.invoice.wizard',
            'view_mode': 'form',
            'target': 'new',
            'context': {'default_payment_id': self.id},
        }

    @api.onchange('partner_id', 'payment_type', 'partner_type')
    def _onchange_partner_id(self):
        if not self.partner_id:
            return
        partner_id = self.partner_id
        self.reconcile_invoice_ids = [(5,)]
        move_type = {'outbound': 'in_invoice', 'inbound': 'out_invoice'}
        moves = self.env['account.move'].sudo().search(
            ['|', ('partner_id.parent_id', '=', self.partner_id.id), ('partner_id', '=', self.partner_id.id),('state', '=', 'posted'),
             ('payment_state', 'not in', ['paid', 'reversed', 'in_payment']),
             ('move_type', '=', move_type[self.payment_type]), ('company_id', '=', self.company_id.id)])
        vals = []
        for move in moves:
            partial_paid = move._get_all_reconciled_invoice_partials()
            vals.append((0, 0, {
                'payment_id': self.id,
                'invoice_id': move.id,
                # 'already_paid': sum([payment['amount'] for payment in move._get_reconciled_info_JSON_values()]),
                'already_paid': sum([line['amount'] for line in partial_paid]) if partial_paid else 0.0,
                'amount_residual': move.amount_residual,
                'amount_untaxed': move.amount_untaxed,
                'amount_tax': move.amount_tax,
                'currency_id': move.currency_id.id,
                'amount_total': move.amount_total,
            }))
        self.reconcile_invoice_ids = vals
        self.partner_id = partner_id.id
        return

    @api.onchange('reconcile_invoice_ids')
    def _onchnage_reconcile_invoice_ids(self):
        payment_amount = 0.0
        for line in self.reconcile_invoice_ids.filtered(lambda x: x.amount_paid > 0):
            if self.currency_id != line.currency_id:
                payment_amount += line.currency_id._convert(line.amount_paid, self.currency_id, self.env.company, self.date)
            else:
                payment_amount += line.amount_paid
        self.amount = payment_amount

    def action_post(self):
        for payment in self:
            lines = payment.reconcile_invoice_ids.filtered(
                lambda line: line.amount_paid > 0
            )
            if not lines:
                continue

            currency = payment.company_id.currency_id

            if payment.state != 'draft':
                raise UserError(_('Only draft payments can be allocated.'))

            if payment.currency_id != currency or any(
                line.currency_id != currency for line in lines
            ):
                raise UserError(_('Multi-currency reconciliation is not yet supported.'))

            if currency.compare_amounts(
                sum(lines.mapped('amount_paid')), payment.amount
            ):
                raise UserError(_('Allocated amounts must equal the payment amount.'))

            for line in lines:
                if line.invoice_id.state != 'posted' or line.invoice_id.company_id != payment.company_id:
                    raise UserError(_('Invoice must be posted in the same company.'))

                if currency.compare_amounts(
                    line.amount_paid, line.invoice_id.amount_residual
                ) > 0:
                    raise UserError(_('Amount exceeds invoice residual.'))

        res = super().action_post()

        for payment in self:
            lines = payment.reconcile_invoice_ids.filtered(
                lambda line: line.amount_paid > 0
            )

            for line in lines:
                invoice_move = line.invoice_id.line_ids.filtered(
                    lambda aml: not aml.reconciled
                    and aml.account_id.account_type in ('asset_receivable', 'liability_payable')
                )
                payment_move = payment.move_id.line_ids.filtered(
                    lambda aml: not aml.reconciled
                    and aml.account_id.account_type in ('asset_receivable', 'liability_payable')
                )

                if len(invoice_move) != 1 or len(payment_move) != 1:
                    raise UserError(_('Expected one open receivable/payable line per entry.'))

                if invoice_move.account_id != payment_move.account_id:
                    raise UserError(_('Invoice and payment accounts do not match.'))

                if invoice_move.amount_residual > 0:
                    debit_line, credit_line = invoice_move, payment_move
                else:
                    debit_line, credit_line = payment_move, invoice_move

                amount = line.amount_paid
                currency = payment.company_id.currency_id

                if debit_line.amount_residual <= 0 or credit_line.amount_residual >= 0:
                    raise UserError(_('Invalid debit/credit balances.'))

                if (
                    currency.compare_amounts(amount, debit_line.amount_residual) > 0
                    or currency.compare_amounts(amount, -credit_line.amount_residual) > 0
                ):
                    raise UserError(_('Amount exceeds the available balance.'))

                self.env['account.partial.reconcile'].create({
                    'amount': amount,
                    'debit_amount_currency': amount,
                    'credit_amount_currency': amount,
                    'debit_move_id': debit_line.id,
                    'credit_move_id': credit_line.id,
                })

        return res

class AccountPaymentReconcile(models.Model):
    _name = 'account.payment.reconcile'
    _description = "Account Payment Reconciliation"

    payment_id = fields.Many2one('account.payment')
    reconcile = fields.Boolean(string="Select")
    invoice_id = fields.Many2one('account.move', required=True)
    currency_id = fields.Many2one('res.currency', related='invoice_id.currency_id', readonly=True)
    amount_total = fields.Monetary(string='Total')
    amount_untaxed = fields.Monetary(string='Untaxed Amount')
    amount_tax = fields.Monetary(string='Taxes Amount')
    already_paid = fields.Monetary("Amount Paid")
    amount_residual = fields.Monetary('Amount Due')
    amount_paid = fields.Monetary(string="Payment Amount")

    @api.onchange('amount_paid')
    def _onchange_amount_paid(self):
        if self.amount_paid > self.amount_residual:
            raise ValidationError(_('You cannot pay more than residual amount.'))
