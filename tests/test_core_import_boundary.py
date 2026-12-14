import subprocess
import sys


def test_core_assurance_import_does_not_load_solver_runtime():
    completed = subprocess.run(
        [
            sys.executable,
            "-c",
            (
                "import sys; import tessera_core.assurance; "
                "assert 'openseespy.opensees' not in sys.modules; "
                "assert 'tessera_adapters.opensees_truss' not in sys.modules"
            ),
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    assert completed.returncode == 0, completed.stderr
