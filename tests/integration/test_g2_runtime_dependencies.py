"""The canonical deployed MCP flow does not require offline G2 plotting/GIS packages."""
import os
from pathlib import Path
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]


class RuntimeDependencyTests(unittest.TestCase):
    def test_canonical_mcp_coverage_without_offline_libraries(self):
        script = r'''
import asyncio, importlib.abc, sys
from pathlib import Path
class OfflinePackagesBlocked(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split('.')[0] in {'shapely', 'matplotlib'}:
            raise ImportError('Offline package must not be imported by the deployed MCP flow: '+fullname)
sys.meta_path.insert(0, OfflinePackagesBlocked())
from mcp import Client
from emergency_health_access.runtime.mcp_server import create_server
async def check():
    async with Client(create_server(Path.cwd())) as client:
        result = await client.call_tool('get_coverage_baseline', {'threshold_min': 20})
        assert not result.is_error, result.content
        data = result.structured_content
        data = data.get('result', data)['data']
        assert sum(row['Coverage']=='Within threshold' for row in data['rows']) == 613
asyncio.run(check())
'''
        environment = {**os.environ, "PYTHONPATH": os.pathsep.join((str(ROOT / "src"), str(ROOT))),
                       "PYTHONDONTWRITEBYTECODE": "1", "PYTHONUTF8": "1"}
        result = subprocess.run([sys.executable, "-B", "-c", script], cwd=ROOT,
                                env=environment, capture_output=True, text=True, timeout=90)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
