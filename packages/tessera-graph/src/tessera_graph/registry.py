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

    def resolve_for_execution(self, type_id: str, version: str) -> NodeManifest | None:
        """Resolve only an active, exact-version manifest for a future compiler.

        No version coercion or automatic replacement is performed.
        """
        manifest = self.resolve(type_id, version)
        if manifest is None or manifest.lifecycle_status != "active":
            return None
        return manifest

    def list_manifests(
        self, *, category: str | None = None, lifecycle_status: str | None = None
    ) -> tuple[NodeManifest, ...]:
        """Return a stable exact-version inventory, optionally filtered."""
        values = (
            manifest for manifest in self._manifests.values()
            if (category is None or manifest.category == category)
            and (lifecycle_status is None or manifest.lifecycle_status == lifecycle_status)
        )
        return tuple(sorted(values, key=lambda item: (item.type_id, item.version)))

    def fingerprint(self, type_id: str, version: str) -> str | None:
        manifest = self.resolve(type_id, version)
        return manifest_digest(manifest) if manifest is not None else None

    def __contains__(self, key: tuple[str, str]) -> bool:
        return key in self._manifests
