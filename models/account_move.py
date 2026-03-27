import json
from datetime import datetime

from odoo import _, fields, models
from odoo.exceptions import ValidationError


class AccountMove(models.Model):
    _inherit = "account.move"

    etims_status = fields.Selection(
        [("not_sent", "Not Sent"), ("queued", "Queued"), ("sent", "Sent"), ("failed", "Failed")],
        default="not_sent",
        tracking=True,
    )
    etims_last_response = fields.Text(readonly=True)

    def _etims_validate_invoice(self):
        for inv in self:
            if inv.move_type not in ("out_invoice", "out_refund"):
                raise ValidationError(_("Only customer invoices/credit notes can be sent to eTIMS."))
            if not inv.invoice_line_ids:
                raise ValidationError(_("Invoice %s has no lines.") % inv.name)
            if inv.amount_total < 0:
                raise ValidationError(_("Invoice %s total cannot be negative.") % inv.name)

    def _etims_prepare_sales_payload(self):
        self.ensure_one()
        self._etims_validate_invoice()
        item_list = []
        for line in self.invoice_line_ids.filtered(lambda l: not l.display_type):
            item_code = line.product_id.default_code or f"LINE-{line.id}"
            item_list.append(
                {
                    "itemCd": item_code,
                    "itemNm": line.name[:100],
                    "qty": float(line.quantity),
                    "prc": float(line.price_unit),
                    "splyAmt": float(line.price_subtotal),
                    "taxAmt": float(line.price_total - line.price_subtotal),
                    "totAmt": float(line.price_total),
                }
            )
        return {
            "invcNo": self.name or str(self.id),
            "custTin": self.partner_id.vat or "",
            "custNm": self.partner_id.name or "",
            "salesTyCd": "N",
            "pmtTyCd": "01",
            "salesDt": self.invoice_date.strftime("%Y%m%d") if self.invoice_date else "",
            "cfmDt": datetime.utcnow().strftime("%Y%m%d%H%M%S"),
            "totItemCnt": len(item_list),
            "taxblAmtA": float(self.amount_untaxed),
            "taxAmtA": float(self.amount_tax),
            "totAmt": float(self.amount_total),
            "itemList": item_list,
        }

    def _enqueue_etims_send(self):
        queue_model = self.env["etims.outbound.queue"].sudo()
        for inv in self.filtered(lambda m: m.move_type in ("out_invoice", "out_refund") and m.state == "posted"):
            # POS paid without invoice already queued eTIMS on pos.order; skip duplicate if that order was submitted.
            if inv.pos_order_ids:
                if inv.pos_order_ids.filtered(
                    lambda o: o.etims_status in ("queued", "sent")
                ):
                    continue
            payload = inv._etims_prepare_sales_payload()
            queue_model.create(
                {
                    "name": f"Invoice {inv.name or inv.id}",
                    "model_name": inv._name,
                    "res_id": inv.id,
                    "endpoint": "/sendSalesTransaction",
                    "payload_json": json.dumps(payload, ensure_ascii=True),
                    "state": "pending",
                }
            )
            inv.etims_status = "queued"

    def action_post(self):
        res = super().action_post()
        self._enqueue_etims_send()
        return res
