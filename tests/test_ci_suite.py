"""Exercise the real collector in an isolated child with disposable tests."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

pytestmark = pytest.mark.component
SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"


@pytest.mark.parametrize(
    "example,expected",
    [
        ("@pytest.mark.unit", True),
        ("", False),
        ("@pytest.mark.unknown", False),
        ("@pytest.mark.unit\n@pytest.mark.component", False),
        ("@pytest.mark.component", False),
        ("@pytest.mark.unit\n@pytest.mark.skip", False),
        ("import missing_test_module", False),
        ("@pytest.mark.unit\n@pytest.mark.parametrize('x', [])", False),
    ],
)
def test_collection_contract(tmp_path, example, expected):
    (tmp_path / "pytest.ini").write_text(
        "[pytest]\nmarkers =\n    unit\n    component\n", encoding="utf8"
    )
    (tmp_path / "test_dynamic.py").write_text(
        "import pytest\n@pytest.mark.component\ndef test_module(): pass\n"
        + example
        + "\ndef test_new(): pass\n",
        encoding="utf8",
    )
    result = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            "import sys,pytest;sys.path.insert(0,sys.argv[1]);from ci_suite import Suite;"
            "s=Suite('dev');r=pytest.main(['--strict-markers','-q'],plugins=[s]);"
            "print(s.summary(),s.errors);sys.exit(r)",
            str(SCRIPTS),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        timeout=30,
        env={**os.environ, "PYTEST_ADDOPTS": "", "PYTEST_DISABLE_PLUGIN_AUTOLOAD": "1"},
    )
    assert (result.returncode == 0) == expected, result.stdout
    assert "INTERNALERROR" not in result.stdout
    if expected:
        assert result.stdout.count("'executed': 1") == 2
