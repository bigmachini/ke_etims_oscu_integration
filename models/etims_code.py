from odoo import api, fields, models


class EtimsCode(models.Model):
    _name = "etims.code"
    _description = "eTIMS Code Table Value"
    _rec_name = "display_name"

    code_type = fields.Char(required=True, index=True)
    code = fields.Char(required=True, index=True)
    name = fields.Char(required=True)
    active = fields.Boolean(default=True)
    raw_payload = fields.Text()
    display_name = fields.Char(compute="_compute_display_name", store=True)

    _sql_constraints = [
        (
            "etims_code_unique",
            "unique(code_type, code)",
            "Each code must be unique by code type.",
        )
    ]

    @api.depends("code_type", "code", "name")
    def _compute_display_name(self):
        for rec in self:
            rec.display_name = f"[{rec.code_type}] {rec.code} - {rec.name}"
