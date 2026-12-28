"""Validate the public defaults without starting a service or a model."""
from contextlib import redirect_stderr
import io
import sys
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from start import parse_args, service_unit
from observe import Discovery


class LauncherTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.project = Path(tmp.name).resolve()
        self.second = self.project / 'second project'
        self.second.mkdir()

    def test_passive_defaults(self):
        for action in ('run', 'start'):
            with self.subTest(action=action):
                name, cfg = parse_args([action, '--project', str(self.project)])
                self.assertEqual(name, action)
                self.assertEqual(cfg['harness'], 'none')
                self.assertFalse(cfg['auto'] or cfg['tailscale'] or cfg['request_project'])
                self.assertEqual(cfg['port'], 4173)
        self.assertFalse(Discovery(self.project).request_inboxes)

    def test_project_scope(self):
        _, cfg = parse_args(['run', '--project', str(self.project), '--project', str(self.second),
                             '--project', str(self.project), '--request-project', str(self.second)])
        self.assertEqual(cfg['projects'], [str(self.project), str(self.second)])
        self.assertEqual(cfg['request_project'], str(self.second))
        for options in [[], ['--project',str(self.second),'--request-project',str(self.project)],
                        ['--project',str(self.project),'--port','80']]:
            with self.subTest(options=options), redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
                parse_args(['run', *options])

    @patch('start.shutil.which', return_value='/opt/node/bin/cli')
    def test_harness_and_service(self, _which):
        _, cfg = parse_args(['start','--project',str(self.project),'--harness','claude','--tailscale'])
        self.assertTrue(cfg['auto'] and cfg['tailscale'])
        self.assertEqual((cfg['model'],cfg['effort']),('haiku','medium'))
        with patch.dict(os.environ, {'CODEX_HOME': str(self.second),'FAKE_TEST_KEY':'example-env-value'}):
            text = service_unit(cfg)
        if sys.platform!='win32':self.assertIn('/opt/node/bin', text)
        self.assertIn('CODEX_HOME='+str(self.second), text.replace(chr(92)*2,chr(92)))
        self.assertNotIn('example-env-value', text)
        _, cfg = parse_args(['run','--harness','codex','--project',str(self.project),'--manual-only'])
        self.assertFalse(cfg['auto'] or cfg['tailscale'])
        self.assertEqual(cfg['model'], 'default')
