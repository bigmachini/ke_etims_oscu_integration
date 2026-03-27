from odoo import _, fields, models
from odoo.exceptions import UserError


class ResConfigSettings(models.TransientModel):
    _inherit = "res.config.settings"

    etims_base_url = fields.Char(
        string="eTIMS Base URL",
        config_parameter="ke_etims_oscu_integration.etims_base_url",
        default="https://sbx.kra.go.ke/etims-oscu/api/v1",
    )
    etims_token_url = fields.Char(
        string="Token URL", config_parameter="ke_etims_oscu_integration.etims_token_url"
    )
    etims_tin = fields.Char(string="TIN", config_parameter="ke_etims_oscu_integration.etims_tin")
    etims_bhf_id = fields.Char(
        string="Branch ID", config_parameter="ke_etims_oscu_integration.etims_bhf_id"
    )
    etims_cmc_key = fields.Char(
        string="CMC Key", config_parameter="ke_etims_oscu_integration.etims_cmc_key"
    )
    etims_apigee_app_id = fields.Char(
        string="Apigee App ID",
        config_parameter="ke_etims_oscu_integration.etims_apigee_app_id",
    )
    etims_client_id = fields.Char(
        string="Client ID", config_parameter="ke_etims_oscu_integration.etims_client_id"
    )
    etims_client_secret = fields.Char(
        string="Client Secret",
        config_parameter="ke_etims_oscu_integration.etims_client_secret",
        password=True,
    )
    etims_dvc_srl_no = fields.Char(
        string="Device Serial Number",
        config_parameter="ke_etims_oscu_integration.etims_dvc_srl_no",
    )

    def _ensure_admin_group(self):
        if not self.env.user.has_group("ke_etims_oscu_integration.group_etims_admin"):
            raise UserError(_("Only eTIMS Admin users can run this action."))

    def action_test_token(self):
        self._ensure_admin_group()
        token = self.env["etims.api.client"]._get_token(force=True)
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Token OK"),
                "message": _("Token fetched successfully (%s chars).") % len(token),
                "type": "success",
            },
        }

    def action_initialize_oscu(self):
        self._ensure_admin_group()
        self.env["etims.api.client"].initialize_oscu()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {"title": _("OSCU Initialized"), "message": _("Initialization sent.")},
        }

    def action_sync_master_data(self):
        self._ensure_admin_group()
        stats = self.env["etims.api.client"].sync_master_data()
        return {
            "type": "ir.actions.client",
            "tag": "display_notification",
            "params": {
                "title": _("Sync Complete"),
                "message": _("Codes: %(c)s, Classes: %(i)s")
                % {"c": stats["codes"], "i": stats["classes"]},
                "type": "success",
            },
        }
