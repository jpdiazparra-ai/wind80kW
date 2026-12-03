import unittest
from project_purchases_view import build_purchases_html

class PurchaseSensitivityExportTests(unittest.TestCase):
    def test_standalone_report_includes_engine_views_and_snapshot_controls(self):
        content=build_purchases_html({'rows':[],'issues':[],'source':'https://example.com','fetched':'test'})
        for fragment in ['id="cost-sensitivity-map"','id="delivery-sensitivity-map"','id="purchase-tornado"','function evaluate(rows,raw)','function purchaseState()','risk:sensitivityState()','state:purchaseState()','id="purchase-state"']:
            self.assertTrue(fragment in content,fragment)
        self.assertFalse('__PURCHASE_SENSITIVITY__' in content)
        self.assertFalse('<script src=' in content)
    def test_source_labels_cannot_break_out_of_embedded_json(self):
        content=build_purchases_html({'rows':[{'id':'D-01','label':'</script><script>alert(1)</script>'}],'issues':[]})
        self.assertFalse('</script><script>alert(1)</script>' in content)

if __name__=='__main__':unittest.main()
