# -*- coding: utf-8 -*-
import json
from datetime import datetime

from odoo import _, fields, models
from odoo.exceptions import ValidationError
from odoo.tools import float_is_zero


class PosOrder(models.Model):
    _inherit = "pos.order"

    etims_status = fields.Selection(
        [
            ("not_sent", "Not Sent"),
            ("queued", "Queued"),
            ("sent", "Sent"),
            ("failed", "Failed"),
        ],
        default="not_sent",
        tracking=True,
    )
    etims_last_response = fields.Text(readonly=True)

    def _etims_pos_payment_code(self):
        """Map first POS payment to OSCU payment type code (extend for KRA code tables)."""
        self.ensure_one()
        pay = self.payment_ids[:1]
        if not pay:
            return "01"
        if pay.payment_method_id.is_cash_count:
            return "01"
        return "02"

    def _etims_prepare_pos_sales_payload(self):
        """Build /sendSalesTransaction payload from a paid POS order (no account.move invoice)."""
        self.ensure_one()
        if not self.lines:
            raise ValidationError(_("POS order %s has no lines.") % (self.name or self.pos_reference or ""))
        partner = self.partner_id
        commercial = partner.commercial_partner_id if partner else self.env["res.partner"]
        sale_date = self.date_order.date() if self.date_order else fields.Date.context_today(self)
        sales_dt = sale_date.strftime("%Y%m%d") if sale_date else ""

        prec = self.currency_id.rounding or 0.01
        item_list = []
        for line in self.lines:
            if line.combo_parent_id:
                continue
            if float_is_zero(line.qty, precision_rounding=prec):
                continue
            product = line.product_id
            code = product.default_code or f"LINE-{line.id}"
            item_name = (line.full_product_name or product.name or "")[:100]
            tax_amt = line.price_subtotal_incl - line.price_subtotal
            item_list.append(
                {
                    "itemCd": code,
                    "itemNm": item_name,
                    "qty": float(line.qty),
                    "prc": float(line.price_unit),
                    "splyAmt": float(line.price_subtotal),
                    "taxAmt": float(tax_amt),
                    "totAmt": float(line.price_subtotal_incl),
                }
            )
        if not item_list:
            raise ValidationError(
                _("No billable lines to send to eTIMS for POS order %s.")
                % (self.name or self.pos_reference or "")
            )

        cust_tin = ""
        cust_nm = ""
        if partner:
            cust_tin = commercial.vat or partner.vat or ""
            cust_nm = (commercial.name or partner.name or "")[:200]

        invc_no = (self.pos_reference or self.name or str(self.id))[:80]
        taxbl = float(self.amount_total - self.amount_tax)

        return {
            "invcNo": invc_no,
            "custTin": cust_tin,
            "custNm": cust_nm,
            "salesTyCd": "N",
            "pmtTyCd": self._etims_pos_payment_code(),
            "salesDt": sales_dt,
            "cfmDt": datetime.utcnow().strftime("%Y%m%d%H%M%S"),
            "totItemCnt": len(item_list),
            "taxblAmtA": taxbl,
            "taxAmtA": float(self.amount_tax),
            "totAmt": float(self.amount_total),
            "itemList": item_list,
        }

    def _etims_enqueue_pos_sale(self):
        """Queue OSCU sales for POS orders that are not invoiced from POS (invoice path uses account.move)."""
        queue_model = self.env["etims.outbound.queue"].sudo()
        for order in self:
            if order.to_invoice:
                continue
            if order.state != "paid":
                continue
            existing = queue_model.search(
                [
                    ("model_name", "=", "pos.order"),
                    ("res_id", "=", order.id),
                    ("endpoint", "=", "/sendSalesTransaction"),
                    ("state", "in", ("pending", "processing", "sent")),
                ],
                limit=1,
            )
            if existing:
                continue
            payload = order._etims_prepare_pos_sales_payload()
            queue_model.create(
                {
                    "name": _("POS %(ref)s", ref=order.pos_reference or order.name or order.id),
                    "model_name": order._name,
                    "res_id": order.id,
                    "endpoint": "/sendSalesTransaction",
                    "payload_json": json.dumps(payload, ensure_ascii=True),
                    "state": "pending",
                }
            )
            order.etims_status = "queued"

    def action_pos_order_paid(self):
        res = super().action_pos_order_paid()
        self._etims_enqueue_pos_sale()
        return res
