import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "edge"))        # gate tests import the edge modules directly

# Point the server at a throw-away database before anything imports it
_tmp = tempfile.mkdtemp(prefix="ppegate-test-")
os.environ["PPEGATE_DATA_DIR"] = _tmp
os.environ["PPEGATE_ADMIN_PASSWORD"] = "admin-password-for-tests"
os.environ["PPEGATE_WEB_DIST"] = os.path.join(_tmp, "no-dist")
