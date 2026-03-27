import json
from datetime import timedelta

from odoo import _, api, fields, models
from odoo.exceptions import UserError


class EtimsOutboundQueue(models.Model):
    _name = "etims.outbound.queue"
    _description = "eTIMS Outbound Queue"
    _order = "create_date desc"

    name = fields.Char(required=True)
    model_name = fields.Char(required=True)
    res_id = fields.Integer(required=True)
    endpoint = fields.Char(required=True)
    payload_json = fields.Text(required=True)
    response_json = fields.Text(readonly=True)
    state = fields.Selection(
        [
            ("pending", "Pending"),
            ("processing", "Processing"),
            ("sent", "Sent"),
            ("failed", "Failed"),
            ("cancelled", "Cancelled"),
        ],
        default="pending",
        required=True,
        index=True,
    )
    retry_count = fields.Integer(default=0)
    max_retries = fields.Integer(default=5)
    next_attempt_at = fields.Datetime(default=fields.Datetime.now, index=True)
    last_error = fields.Text()

    def _linked_record(self):
        self.ensure_one()
        return self.env[self.model_name].browse(self.res_id).exists()

    def _mark_linked_status(self, status, response=None):
        for rec in self:
            linked = rec._linked_record()
            if not linked:
                continue
            vals = {"etims_status": status}
            if response is not None and "etims_last_response" in linked._fields:
                vals["etims_last_response"] = response
            linked.write(vals)

    def action_retry(self):
        for rec in self:
            rec.write(
                {
                    "state": "pending",
                    "next_attempt_at": fields.Datetime.now(),
                    "last_error": False,
                }
            )
            rec._mark_linked_status("queued")
        return True

    def action_process_now(self):
        for rec in self:
            rec._process_one()
        return True

    def _process_one(self):
        self.ensure_one()
        if self.state not in ("pending", "failed"):
            return False
        self.write({"state": "processing"})
        client = self.env["etims.api.client"]
        try:
            payload = json.loads(self.payload_json or "{}")
            result = client._post(self.endpoint, payload)
            result_dump = json.dumps(result, ensure_ascii=True, default=str, indent=2)
            self.write({"state": "sent", "response_json": result_dump, "last_error": False})
            self._mark_linked_status("sent", result_dump)
            return True
        except Exception as err:
            retry_count = self.retry_count + 1
            if retry_count >= self.max_retries:
                state = "failed"
                next_attempt = False
            else:
                state = "pending"
                backoff_minutes = 2 ** min(retry_count, 6)
                next_attempt = fields.Datetime.now() + timedelta(minutes=backoff_minutes)
            self.write(
                {
                    "state": state,
                    "retry_count": retry_count,
                    "next_attempt_at": next_attempt,
                    "last_error": str(err),
                }
            )
            self._mark_linked_status("failed", str(err))
            raise UserError(_("Queue job failed: %s") % err) from err

    @api.model
    def cron_process_queue(self, limit=50):
        domain = [
            ("state", "in", ("pending", "failed")),
            "|",
            ("next_attempt_at", "=", False),
            ("next_attempt_at", "<=", fields.Datetime.now()),
        ]
        jobs = self.search(domain, limit=limit, order="next_attempt_at asc, id asc")
        for job in jobs:
            try:
                job._process_one()
            except UserError:
                continue
        return len(jobs)
