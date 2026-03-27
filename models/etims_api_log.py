import json

from odoo import fields, models


class EtimsApiLog(models.Model):
    _name = "etims.api.log"
    _description = "eTIMS API Request/Response Log"
    _order = "create_date desc"

    name = fields.Char(required=True, default="eTIMS API Call")
    endpoint = fields.Char(required=True)
    method = fields.Char(default="POST", required=True)
    status = fields.Selection(
        [("success", "Success"), ("error", "Error")], default="success", required=True
    )
    http_status = fields.Integer()
    request_payload = fields.Text()
    response_payload = fields.Text()
    error_message = fields.Text()
    duration_ms = fields.Integer()

    def set_payloads(self, request_data=None, response_data=None):
        for rec in self:
            rec.request_payload = (
                json.dumps(request_data, ensure_ascii=True, default=str, indent=2)
                if request_data is not None
                else False
            )
            rec.response_payload = (
                json.dumps(response_data, ensure_ascii=True, default=str, indent=2)
                if response_data is not None
                else False
            )
