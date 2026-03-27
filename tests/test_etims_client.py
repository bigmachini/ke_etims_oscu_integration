from unittest.mock import Mock, patch

from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEtimsClient(TransactionCase):
    def setUp(self):
        super().setUp()
        icp = self.env["ir.config_parameter"].sudo()
        icp.set_param("ke_etims_oscu_integration.etims_client_id", "cid")
        icp.set_param("ke_etims_oscu_integration.etims_client_secret", "secret")
        icp.set_param("ke_etims_oscu_integration.etims_tin", "123")
        icp.set_param("ke_etims_oscu_integration.etims_bhf_id", "00")
        icp.set_param("ke_etims_oscu_integration.etims_cmc_key", "cmc")
        icp.set_param("ke_etims_oscu_integration.etims_apigee_app_id", "appid")
        self.client = self.env["etims.api.client"]

    @patch("odoo.addons.ke_etims_oscu_integration.models.etims_api_client.requests.get")
    def test_token_fetch(self, mock_get):
        resp = Mock()
        resp.ok = True
        resp.status_code = 200
        resp.json.return_value = {"access_token": "abc", "expires_in": 300}
        resp.raise_for_status.return_value = None
        mock_get.return_value = resp
        token = self.client._get_token(force=True)
        self.assertEqual(token, "abc")

    @patch("odoo.addons.ke_etims_oscu_integration.models.etims_api_client.requests.post")
    @patch("odoo.addons.ke_etims_oscu_integration.models.etims_api_client.requests.get")
    def test_post_uses_token(self, mock_get, mock_post):
        token_resp = Mock()
        token_resp.ok = True
        token_resp.status_code = 200
        token_resp.json.return_value = {"access_token": "abc", "expires_in": 300}
        token_resp.raise_for_status.return_value = None
        mock_get.return_value = token_resp

        business_resp = Mock()
        business_resp.ok = True
        business_resp.status_code = 200
        business_resp.json.return_value = {"resultCd": "000"}
        business_resp.raise_for_status.return_value = None
        mock_post.return_value = business_resp

        data = self.client._post("/selectCodeList", {})
        self.assertEqual(data.get("resultCd"), "000")
