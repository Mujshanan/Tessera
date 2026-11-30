"""Print the normalized inspection contract as JSON."""

from __future__ import annotations

import json

from tessera_etabs.mock import MockEtabsInspection


if __name__ == "__main__":
    adapter = MockEtabsInspection()
    result = adapter.inspect_active_model()
    print(json.dumps(result.to_dict(), indent=2))
