"""In-memory Project Engineering Graph prototype.

The graph provides typed object identity, provenance-aware fingerprints and
basic descendant invalidation. It is not yet a persistent project store.
"""
from dataclasses import dataclass
from hashlib import sha256
import json
import networkx as nx

ALLOWED_RELATIONS = {
    "CONTAINS", "LOCATED_ON", "CONNECTS_TO", "DERIVED_FROM",
    "REPRESENTS", "REFERENCES", "PARAMETERIZED_BY", "CONSTRAINED_BY",
    "GOVERNED_BY", "CONSUMES", "PRODUCES", "DEPENDS_ON",
    "EXECUTED_BY", "EXECUTED_WITH", "VERIFIED_BY",
    "SUPPORTED_BY_EVIDENCE", "DOCUMENTS", "SCHEDULES", "MEASURES",
    "SUPERSEDES", "INVALIDATES", "REVALIDATES", "REVIEWED_BY",
    "APPROVED_BY",
}


def stable_fingerprint(payload):
    encoded = json.dumps(
        payload, sort_keys=True, separators=(",", ":"), default=str,
        allow_nan=False,
    ).encode("utf-8")
    return sha256(encoded).hexdigest()


@dataclass
class PEGObject:
    object_id: str
    object_type: str
    project_id: str
    revision_id: str
    schema_version: str
    payload: dict
    status: str = "CURRENT"

    @property
    def fingerprint(self):
        return stable_fingerprint({
            "object_id": self.object_id,
            "object_type": self.object_type,
            "project_id": self.project_id,
            "revision_id": self.revision_id,
            "schema_version": self.schema_version,
            "payload": self.payload,
        })


class ProjectEngineeringGraph:
    def __init__(self):
        self.graph = nx.DiGraph()
        self.objects = {}

    def add_object(self, obj):
        if obj.object_id in self.objects:
            raise ValueError(f"Duplicate object ID: {obj.object_id}")
        required = (
            obj.object_id, obj.object_type, obj.project_id,
            obj.revision_id, obj.schema_version,
        )
        if not all(required):
            raise ValueError("Required identity/version fields missing")
        self.objects[obj.object_id] = obj
        self.graph.add_node(
            obj.object_id, object_type=obj.object_type,
            status=obj.status, fingerprint=obj.fingerprint,
        )

    def link(self, source_id, target_id, relation):
        if relation not in ALLOWED_RELATIONS:
            raise ValueError(f"Unsupported relationship type: {relation}")
        if source_id not in self.objects or target_id not in self.objects:
            raise KeyError("Both relationship endpoints must exist")
        self.graph.add_edge(source_id, target_id, relation=relation)
        if not nx.is_directed_acyclic_graph(self.graph):
            self.graph.remove_edge(source_id, target_id)
            raise ValueError("PEG dependency cycle detected")

    def invalidate_descendants(self, changed_object_id):
        if changed_object_id not in self.objects:
            raise KeyError(changed_object_id)
        affected = sorted(nx.descendants(self.graph, changed_object_id))
        for object_id in affected:
            self.objects[object_id].status = "STALE"
            self.graph.nodes[object_id]["status"] = "STALE"
        return affected

    def typed_edges(self):
        return sorted(
            (source, target, data["relation"])
            for source, target, data in self.graph.edges(data=True)
        )
