"""In-memory manifest registry; production persistence is a separate concern."""
from __future__ import annotations

from dataclasses import dataclass, field

from .models import NodeManifest


@dataclass
class ManifestRegistry:
    _manifests: dict[tuple[str, str], NodeManifest] = field(default_factory=dict)

    def register(self, manifest: NodeManifest) -> None:
        key = (manifest.type_id, manifest.version)
        if key in self._manifests:
            raise ValueError(f"manifest already registered: {manifest.type_id}@{manifest.version}")
        self._manifests[key] = manifest

    def resolve(self, type_id: str, version: str) -> NodeManifest | None:
        return self._manifests.get((type_id, version))

    def __contains__(self, key: tuple[str, str]) -> bool:
        return key in self._manifests
