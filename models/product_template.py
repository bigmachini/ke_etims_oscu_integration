import json
from datetime import datetime

from odoo import _, fields, models
from odoo.exceptions import ValidationError


class ProductTemplate(models.Model):
    _inherit = "product.template"

    etims_item_cls_cd = fields.Char(string="eTIMS Item Class Code")
    etims_item_ty_cd = fields.Char(string="eTIMS Item Type Code", default="1")
    etims_orgn_nat_cd = fields.Char(string="eTIMS Origin Nation Code", default="KE")
    etims_pkg_unit_cd = fields.Char(string="eTIMS Package Unit Code", default="NT")
    etims_qty_unit_cd = fields.Char(string="eTIMS Quantity Unit Code", default="U")
    etims_tax_ty_cd = fields.Char(string="eTIMS Tax Type Code", default="A")
    etims_status = fields.Selection(
        [("not_sent", "Not Sent"), ("queued", "Queued"), ("sent", "Sent"), ("failed", "Failed")],
        default="not_sent",
        tracking=True,
    )
    etims_last_response = fields.Text(readonly=True)

    def _etims_validate_for_send(self):
        for rec in self:
            if not rec.default_code:
                raise ValidationError(_("Set Internal Reference before sending item to eTIMS."))
            required = [
                rec.etims_item_cls_cd,
                rec.etims_item_ty_cd,
                rec.etims_orgn_nat_cd,
                rec.etims_pkg_unit_cd,
                rec.etims_qty_unit_cd,
                rec.etims_tax_ty_cd,
            ]
            if any(not item for item in required):
                raise ValidationError(_("Missing required eTIMS mapping fields for %s.") % rec.name)
            if rec.list_price < 0:
                raise ValidationError(_("Item price cannot be negative for %s.") % rec.name)

    def _etims_prepare_item_payload(self):
        self.ensure_one()
        self._etims_validate_for_send()
        return {
            "itemCd": self.default_code,
            "itemNm": self.name,
            "itemClsCd": self.etims_item_cls_cd,
            "itemTyCd": self.etims_item_ty_cd,
            "orgnNatCd": self.etims_orgn_nat_cd,
            "pkgUnitCd": self.etims_pkg_unit_cd,
            "qtyUnitCd": self.etims_qty_unit_cd,
            "taxTyCd": self.etims_tax_ty_cd,
            "prc": float(self.list_price),
            "useYn": "Y" if self.active else "N",
            "regrId": self.env.user.login,
            "regrNm": self.env.user.name,
            "modrId": self.env.user.login,
            "modrNm": self.env.user.name,
            "modDt": datetime.utcnow().strftime("%Y%m%d%H%M%S"),
        }

    def action_send_to_etims(self):
        queue_model = self.env["etims.outbound.queue"].sudo()
        for rec in self:
            payload = rec._etims_prepare_item_payload()
            queue_model.create(
                {
                    "name": f"Product {rec.default_code}",
                    "model_name": rec._name,
                    "res_id": rec.id,
                    "endpoint": "/saveItem",
                    "payload_json": json.dumps(payload, ensure_ascii=True),
                    "state": "pending",
                }
            )
            rec.etims_status = "queued"
        return True
