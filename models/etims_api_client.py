import json
import logging
import time
from datetime import datetime

import requests

from odoo import _, models
from odoo.exceptions import UserError, ValidationError

_logger = logging.getLogger(__name__)


class EtimsApiClient(models.AbstractModel):
    _name = "etims.api.client"
    _description = "eTIMS API Client"

    TOKEN_KEY = "ke_etims_oscu_integration.token"
    TOKEN_EXPIRY_KEY = "ke_etims_oscu_integration.token_expiry"
    CODE_LAST_REQ_KEY = "ke_etims_oscu_integration.code_last_req_dt"
    ITEM_CLASS_LAST_REQ_KEY = "ke_etims_oscu_integration.item_class_last_req_dt"

    def _get_param(self, key, default=False):
        return self.env["ir.config_parameter"].sudo().get_param(key, default)

    def _set_param(self, key, value):
        self.env["ir.config_parameter"].sudo().set_param(key, value)

    def _mask(self, payload):
        if not isinstance(payload, dict):
            return payload
        hidden_keys = {"password", "secret", "token", "authorization", "cmcKey"}
        output = {}
        for key, value in payload.items():
            if key in hidden_keys:
                output[key] = "***"
            elif isinstance(value, dict):
                output[key] = self._mask(value)
            else:
                output[key] = value
        return output

    def _token_url(self):
        custom = self._get_param("ke_etims_oscu_integration.etims_token_url")
        if custom:
            return custom
        base = self._get_param(
            "ke_etims_oscu_integration.etims_base_url",
            "https://sbx.kra.go.ke/etims-oscu/api/v1",
        )
        return base.replace("/etims-oscu/api/v1", "/v1/token/generate")

    def _get_token(self, force=False):
        token = self._get_param(self.TOKEN_KEY)
        expiry = float(self._get_param(self.TOKEN_EXPIRY_KEY, "0") or "0")
        now = time.time()
        if token and not force and expiry > now + 60:
            return token

        client_id = self._get_param("ke_etims_oscu_integration.etims_client_id")
        client_secret = self._get_param("ke_etims_oscu_integration.etims_client_secret")
        if not client_id or not client_secret:
            raise ValidationError(_("Set eTIMS client credentials in Settings first."))

        url = self._token_url()
        started = time.time()
        log = self.env["etims.api.log"].sudo().create(
            {
                "name": "Token Request",
                "endpoint": url,
                "method": "GET",
            }
        )
        try:
            resp = requests.get(
                url,
                params={"grant_type": "client_credentials"},
                auth=(client_id, client_secret),
                timeout=30,
            )
            elapsed = int((time.time() - started) * 1000)
            data = {}
            try:
                data = resp.json()
            except Exception:
                data = {"raw": resp.text}
            status = "success" if resp.ok else "error"
            log.write({"status": status, "http_status": resp.status_code, "duration_ms": elapsed})
            log.set_payloads({"grant_type": "client_credentials"}, self._mask(data))
            resp.raise_for_status()
            token = data.get("access_token") or data.get("token")
            expires_in = int(data.get("expires_in", 3600))
            if not token:
                raise UserError(_("eTIMS token response did not include access_token."))
            self._set_param(self.TOKEN_KEY, token)
            self._set_param(self.TOKEN_EXPIRY_KEY, str(now + expires_in))
            return token
        except requests.RequestException as err:
            log.write({"status": "error", "error_message": str(err)})
            raise UserError(_("Unable to get eTIMS token: %s") % err) from err

    def _headers(self):
        return {
            "Content-Type": "application/json",
            "Authorization": f"Bearer {self._get_token()}",
            "tin": self._get_param("ke_etims_oscu_integration.etims_tin", ""),
            "bhfId": self._get_param("ke_etims_oscu_integration.etims_bhf_id", ""),
            "cmcKey": self._get_param("ke_etims_oscu_integration.etims_cmc_key", ""),
            "apigee_app_id": self._get_param(
                "ke_etims_oscu_integration.etims_apigee_app_id", ""
            ),
        }

    def _post(self, endpoint, payload, timeout=60):
        base_url = self._get_param(
            "ke_etims_oscu_integration.etims_base_url",
            "https://sbx.kra.go.ke/etims-oscu/api/v1",
        ).rstrip("/")
        url = f"{base_url}/{endpoint.lstrip('/')}"
        started = time.time()
        log = self.env["etims.api.log"].sudo().create(
            {"name": f"POST {endpoint}", "endpoint": url, "method": "POST"}
        )
        masked_request = self._mask(payload)
        try:
            response = requests.post(
                url,
                data=json.dumps(payload),
                headers=self._headers(),
                timeout=timeout,
            )
            elapsed = int((time.time() - started) * 1000)
            try:
                response_data = response.json()
            except Exception:
                response_data = {"raw": response.text}
            log.write(
                {
                    "status": "success" if response.ok else "error",
                    "http_status": response.status_code,
                    "duration_ms": elapsed,
                }
            )
            log.set_payloads(masked_request, self._mask(response_data))
            response.raise_for_status()
            return response_data
        except requests.Timeout as err:
            log.write({"status": "error", "error_message": f"timeout: {err}"})
            raise UserError(_("eTIMS request timeout at %s") % endpoint) from err
        except requests.RequestException as err:
            log.write({"status": "error", "error_message": str(err)})
            raise UserError(_("eTIMS request failed at %s: %s") % (endpoint, err)) from err

    def initialize_oscu(self):
        payload = {
            "tin": self._get_param("ke_etims_oscu_integration.etims_tin", ""),
            "bhfId": self._get_param("ke_etims_oscu_integration.etims_bhf_id", ""),
            "dvcSrlNo": self._get_param("ke_etims_oscu_integration.etims_dvc_srl_no", ""),
        }
        if not payload["dvcSrlNo"]:
            raise ValidationError(_("Device serial number is required for initialization."))
        return self._post("/initialize", payload)

    def _parse_response_list(self, response_data):
        if isinstance(response_data, list):
            return response_data
        if not isinstance(response_data, dict):
            return []
        for key in ("data", "items", "list", "codeList", "itemClsList"):
            if isinstance(response_data.get(key), list):
                return response_data[key]
        return []

    def sync_code_list(self):
        last_req_dt = self._get_param(self.CODE_LAST_REQ_KEY, "")
        payload = {"lastReqDt": last_req_dt} if last_req_dt else {}
        result = self._post("/selectCodeList", payload)
        rows = self._parse_response_list(result)
        code_model = self.env["etims.code"].sudo()
        for row in rows:
            code_type = row.get("cdCls") or row.get("codeType") or "GEN"
            code = row.get("cd") or row.get("code")
            name = row.get("cdNm") or row.get("name") or code
            if not code:
                continue
            rec = code_model.search([("code_type", "=", code_type), ("code", "=", code)], limit=1)
            vals = {
                "code_type": code_type,
                "code": code,
                "name": name,
                "raw_payload": json.dumps(row, ensure_ascii=True, default=str),
            }
            if rec:
                rec.write(vals)
            else:
                code_model.create(vals)
        self._set_param(self.CODE_LAST_REQ_KEY, datetime.utcnow().strftime("%Y%m%d%H%M%S"))
        return len(rows)

    def sync_item_class(self):
        last_req_dt = self._get_param(self.ITEM_CLASS_LAST_REQ_KEY, "")
        payload = {"lastReqDt": last_req_dt} if last_req_dt else {}
        result = self._post("/selectItemClass", payload)
        rows = self._parse_response_list(result)
        cls_model = self.env["etims.item.class"].sudo()
        for row in rows:
            cls_code = row.get("itemClsCd") or row.get("itemClassCode")
            cls_name = row.get("itemClsNm") or row.get("itemClassName") or cls_code
            if not cls_code:
                continue
            rec = cls_model.search([("item_cls_cd", "=", cls_code)], limit=1)
            vals = {
                "item_cls_cd": cls_code,
                "item_cls_nm": cls_name,
                "level": row.get("level"),
                "tax_ty_cd": row.get("taxTyCd"),
                "raw_payload": json.dumps(row, ensure_ascii=True, default=str),
            }
            if rec:
                rec.write(vals)
            else:
                cls_model.create(vals)
        self._set_param(
            self.ITEM_CLASS_LAST_REQ_KEY, datetime.utcnow().strftime("%Y%m%d%H%M%S")
        )
        return len(rows)

    def sync_master_data(self):
        code_count = self.sync_code_list()
        class_count = self.sync_item_class()
        _logger.info("eTIMS master sync done: %s codes, %s classes", code_count, class_count)
        return {"codes": code_count, "classes": class_count}
