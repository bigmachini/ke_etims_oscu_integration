from odoo import api, fields, models


class EtimsItemClass(models.Model):
    _name = "etims.item.class"
    _description = "eTIMS Item Class"
    _rec_name = "display_name"

    item_cls_cd = fields.Char(required=True, index=True)
    item_cls_nm = fields.Char(required=True)
    level = fields.Char()
    tax_ty_cd = fields.Char()
    active = fields.Boolean(default=True)
    raw_payload = fields.Text()
    display_name = fields.Char(compute="_compute_display_name", store=True)

    _sql_constraints = [
        ("etims_item_class_unique", "unique(item_cls_cd)", "Item class must be unique.")
    ]

    @api.depends("item_cls_cd", "item_cls_nm")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"{rec.item_cls_cd} - {rec.item_cls_nm}"
