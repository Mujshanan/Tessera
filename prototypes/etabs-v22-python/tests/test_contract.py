from tessera_etabs.mock import MockEtabsInspection


def test_mock_inspection_has_versioned_contract():
    result = MockEtabsInspection().inspect_active_model()
    payload = result.to_dict()

    assert payload["contract_version"] == "tessera.etabs.inspection.v1"
    assert payload["application"] == "ETABS"
    assert payload["application_version"].startswith("22.")
    assert payload["model_path"].endswith(".edb")
    assert [story["name"] for story in payload["stories"]] == [
        "Base", "Story1", "Story2", "Story3"
    ]
