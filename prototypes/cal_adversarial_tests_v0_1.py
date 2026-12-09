import unittest

# Integrity verification for evidence records: recompute the hash over the record body.
def verify_evidence_record(record):
    body = {k:v for k,v in record.items() if k != "integrity_hash"}
    return digest(body) == record.get("integrity_hash")

class CALRegressionTests(unittest.TestCase):
    def test_revision_totals_and_delta(self):
        self.assertEqual(total_A, Decimal("4.980000"))
        self.assertEqual(total_B, Decimal("5.160000"))
        self.assertEqual(total_B-total_A, Decimal("0.180000"))

    def test_only_column_changed(self):
        self.assertEqual(comparison["C001"]["status"], "MODIFIED")
        self.assertEqual(comparison["B001"]["status"], "UNCHANGED")
        self.assertEqual(comparison["S001"]["status"], "UNCHANGED")

    def test_benchmarks_pass(self):
        self.assertTrue(all(x["status"] == "PASS" for x in checks_A.values()))
        self.assertTrue(all(x["status"] == "PASS" for x in checks_B.values()))

    def test_changed_geometry_invalidates_old_evidence(self):
        self.assertEqual(reassessment["C001"]["status"], "UNKNOWN")
        self.assertEqual(reassessment["B001"]["status"], "VALID")

    def test_evidence_integrity_and_tamper_detection(self):
        self.assertTrue(all(verify_evidence_record(x) for x in old_evidence.values()))
        altered = deepcopy(old_evidence["C001"])
        altered["result_m3"] = Decimal("999")
        self.assertFalse(verify_evidence_record(altered))

    def test_unsupported_element_fails_closed(self):
        bad = deepcopy(REV_A)
        bad["elements"][0]["type"] = "mystery_member"
        with self.assertRaises(ValueError): calculate(bad)

    def test_duplicate_element_id_fails_closed(self):
        bad = deepcopy(REV_A)
        bad["elements"].append(deepcopy(bad["elements"][0]))
        with self.assertRaises(ValueError): calculate(bad)

    def test_nonpositive_dimension_fails_closed(self):
        bad = deepcopy(REV_A)
        bad["elements"][0]["height"] = "0"
        with self.assertRaises(ValueError): calculate(bad)

    def test_mm_to_m_conversion(self):
        mm_model = {"project_id":PROJECT_ID,"model_id":MODEL_ID,"revision":"MM","units":"mm",
                    "elements":[{"id":"TEST1","type":"column","width":"600","depth":"600","height":"3000","material_ref":"C30","source":"fixture:mm"}]}
        rows, total = calculate(mm_model)
        self.assertEqual(total, Decimal("1.080000"))

    def test_audit_chain_tamper_detection(self):
        self.assertTrue(verify_audit_chain(events))
        altered = deepcopy(events)
        altered[2]["event"] = "FORGED_EVENT"
        self.assertFalse(verify_audit_chain(altered))

    def test_audit_chain_reordering_detection(self):
        altered = deepcopy(events)
        altered[0], altered[1] = altered[1], altered[0]
        self.assertFalse(verify_audit_chain(altered))

suite = unittest.defaultTestLoader.loadTestsFromTestCase(CALRegressionTests)
result = unittest.TextTestRunner(verbosity=2).run(suite)
if not result.wasSuccessful():
    raise AssertionError("CAL regression suite failed")
print(f"\nREGRESSION RESULT: {result.testsRun} tests passed; 0 failures; 0 errors.")
