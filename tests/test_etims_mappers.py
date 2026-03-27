from odoo.tests.common import TransactionCase, tagged


@tagged("post_install", "-at_install")
class TestEtimsMappers(TransactionCase):
    def test_product_mapper_payload(self):
        product = self.env["product.template"].create(
            {
                "name": "Test eTIMS Product",
                "default_code": "SKU-001",
                "list_price": 100.0,
                "etims_item_cls_cd": "1001",
            }
        )
        payload = product._etims_prepare_item_payload()
        self.assertEqual(payload["itemCd"], "SKU-001")
        self.assertEqual(payload["itemClsCd"], "1001")

    def test_invoice_mapper_payload(self):
        partner = self.env["res.partner"].create({"name": "John Doe"})
        account = self.env["account.account"].search(
            [("account_type", "=", "income"), ("deprecated", "=", False)], limit=1
        )
        product = self.env["product.product"].create({"name": "P1", "list_price": 10, "default_code": "P1"})
        inv = self.env["account.move"].create(
            {
                "move_type": "out_invoice",
                "partner_id": partner.id,
                "invoice_date": "2026-01-01",
                "invoice_line_ids": [
                    (
                        0,
                        0,
                        {
                            "product_id": product.id,
                            "name": "Line",
                            "quantity": 1.0,
                            "price_unit": 10.0,
                            "account_id": account.id,
                        },
                    )
                ],
            }
        )
        payload = inv._etims_prepare_sales_payload()
        self.assertEqual(payload["totItemCnt"], 1)
