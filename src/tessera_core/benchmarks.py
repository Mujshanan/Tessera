"""Small, deterministic structural fixtures used by Tessera tests."""
from .structural_model import (
    NodalLoad2D,
    Node2D,
    Support2D,
    TrussMaterial,
    TrussMember,
    TrussModel2D,
    TrussSection,
)


def three_member_truss(load_n: float = 100_000.0) -> TrussModel2D:
    """Return the existing 4 m × 3 m synthetic three-member benchmark.

    Node 1 is pinned, node 2 is a vertical roller, and node 3 carries a
    downward point load. The model is a numerical verification fixture only.
    """
    return TrussModel2D(
        model_id="TESSERA-TRUSS-3BAR-001",
        nodes=(
            Node2D(1, 0.0, 0.0),
            Node2D(2, 4.0, 0.0),
            Node2D(3, 2.0, 3.0),
        ),
        members=(
            TrussMember(1, 1, 2, "STEEL-200GPA", "AREA-1000MM2"),
            TrussMember(2, 1, 3, "STEEL-200GPA", "AREA-1000MM2"),
            TrussMember(3, 2, 3, "STEEL-200GPA", "AREA-1000MM2"),
        ),
        materials=(TrussMaterial("STEEL-200GPA", 200e9),),
        sections=(TrussSection("AREA-1000MM2", 0.001),),
        supports=(
            Support2D(1, True, True),
            Support2D(2, False, True),
        ),
        loads=(NodalLoad2D(3, 0.0, -float(load_n)),),
    )
