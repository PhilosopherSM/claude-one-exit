import hashlib
import json
from pathlib import Path
import subprocess
import sys
import unittest


GUI = Path(__file__).resolve().parents[1] / 'gnome-wslg'


class BetterWestonIntegration(unittest.TestCase):
    def test_runtime_pin(self):
        runtime = (GUI / 'better_weston.py').read_bytes()
        self.assertEqual(hashlib.sha256(runtime).hexdigest(),
                         'd3661fa5fbd71ae92f540bde2b60e104aefc8a45aa2543b841ef236632b2cecb')

    @unittest.skipUnless(sys.platform == 'linux', 'One Exit runs inside WSL')
    def test_display_status_without_gtk_or_dashboard(self):
        result = subprocess.run([sys.executable, '-I', '-S', str(GUI / 'one-exit-app.py'), '--display-status'],
                                env={'PATH': ''}, capture_output=True, check=True, timeout=5)
        status = json.loads(result.stdout)
        self.assertEqual(status['version'], '0.1.0')
        self.assertIn(status['transport'], ('shared-memory', 'copy', 'unknown'))
        self.assertIn('refresh_hz', status)
