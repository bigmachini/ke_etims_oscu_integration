import json
from unittest.mock import patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestQueueStates(TransactionCase):
    @patch("odoo.addons.ke_etims_oscu_integration.models.etims_api_client.requests.post")
    @patch("odoo.addons.ke_etims_oscu_integration.models.etims_api_client.requests.get")
    def test_queue_success_transition(self, mock_get, mock_post):
        token_resp = type("R", (), {})()
        token_resp.ok = True
        token_resp.status_code = 200
        token_resp.json = lambda: {"access_token": "abc", "expires_in": 300}
        token_resp.raise_for_status = lambda: None
        mock_get.return_value = token_resp

        business_resp = type("R", (), {})()
        business_resp.ok = True
        business_resp.status_code = 200
        business_resp.json = lambda: {"ok": True}
        business_resp.raise_for_status = lambda: None
        mock_post.return_value = business_resp

        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ke_etims_oscu_integration.etims_client_id", "cid")
        icp.set_param("ke_etims_oscu_integration.etims_client_secret", "secret")

        queue = self.env["etims.outbound.queue"].create(
            {
                "name": "Q1",
                "model_name": "res.partner",
                "res_id": self.env.user.partner_id.id,
                "endpoint": "/saveItem",
                "payload_json": json.dumps({"a": 1}),
                "state": "pending",
            }
        )
        queue._process_one()
        self.assertEqual(queue.state, "sent")
