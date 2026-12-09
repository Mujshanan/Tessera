"""In-memory manifest registry; production persistence is a separate concern."""
from __future__ import annotations

from dataclasses import dataclass, field

from .manifests import manifest_digest, validate_manifest
from .models import NodeManifest


@dataclass
class ManifestRegistry:
    _manifests: dict[tuple[str, str], NodeManifest] = field(default_factory=dict)

    def register(self, manifest: NodeManifest) -> None:
        errors = validate_manifest(manifest)
        if errors:
            raise ValueError("invalid manifest: " + "; ".join(errors))
        key = (manifest.type_id, manifest.version)
        if key in self._manifests:
            raise ValueError(f"manifest already registered: {manifest.type_id}@{manifest.version}")
        self._manifests[key] = manifest

    def resolve(self, type_id: str, version: str) -> NodeManifest | None:
        return self._manifests.get((type_id, version))

    def fingerprint(self, type_id: str, version: str) -> str | None:
        manifest = self.resolve(type_id, version)
        return manifest_digest(manifest) if manifest is not None else None

    def __contains__(self, key: tuple[str, str]) -> bool:
        return key in self._manifests
