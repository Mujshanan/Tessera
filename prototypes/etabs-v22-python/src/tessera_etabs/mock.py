"""Deterministic mock implementation for tests and workflow contract demos."""

from .contracts import ModelInspection, StoryRecord


class MockEtabsInspection:
    def inspect_active_model(self) -> ModelInspection:
        return ModelInspection(
            contract_version="tessera.etabs.inspection.v1",
            application="ETABS",
            application_version="22.0.0-mock",
            model_path="C:/Tessera/examples/mock-building.edb",
            present_units="kN-m-C (mock)",
            stories=(
                StoryRecord(name="Base", elevation=0.0, height=0.0),
                StoryRecord(name="Story1", elevation=0.0, height=3.0, is_master=True),
                StoryRecord(name="Story2", elevation=3.0, height=3.0, is_master=True),
                StoryRecord(name="Story3", elevation=6.0, height=3.0, is_master=True),
            ),
        )
