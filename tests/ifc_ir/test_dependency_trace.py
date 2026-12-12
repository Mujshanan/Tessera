from tessera_core.dependency_trace import TrackedState, audit_dependency_trace


def test_runtime_read_omitted_from_extracted_contract_blocks_completeness():
    state = TrackedState({"load": 100.0, "material_E": 200e9})
    assert state.read("load") == 100.0
    assert state.read("material_E") == 200e9
    audit = audit_dependency_trace({"material_E"}, state.reads)
    assert audit.complete_for_execution is False
    assert audit.missing_from_extracted == frozenset({"load"})


def test_static_superset_of_runtime_reads_is_accepted_for_execution():
    state = TrackedState({"load": 100.0, "material_E": 200e9})
    state.read("load")
    audit = audit_dependency_trace({"load", "material_E"}, state.reads)
    assert audit.complete_for_execution is True
    assert audit.extracted_not_read == frozenset({"material_E"})
