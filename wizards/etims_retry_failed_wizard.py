from odoo import fields, models


class EtimsRetryFailedWizard(models.TransientModel):
    _name = "etims.retry.failed.wizard"
    _description = "Retry Failed eTIMS Queue Jobs"

    queue_ids = fields.Many2many("etims.outbound.queue", string="Queue Jobs")

    def action_retry(self):
        self.ensure_one()
        self.queue_ids.action_retry()
        return {"type": "ir.actions.act_window_close"}
