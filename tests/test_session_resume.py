"""Portable session restore checks with synthetic processes and temporary layouts."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SESSION = "12345678-9abc-4def-abcd-0123456789ab"


class SessionResumeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        home = Path(tmp.name)
        code = (ROOT / 'scripts/byobu-agent-resume').read_text().replace('@INSTALL_HOME_PYTHON@', repr(str(home)))
        self.module = {'__name__': 'resume'}
        exec(compile(code, 'byobu-agent-resume', 'exec'), self.module)
        self.state = self.module['STATE']
        self.layout = self.state / 'resurrect/tmux_resurrect_1.txt'
        self.layout.parent.mkdir(parents=True)
        self.layout.write_text('pane\n')
        (self.layout.parent / 'last').symlink_to(self.layout.name)

    def test_exact_session_follows_layout_without_copying_other_arguments(self):
        for command, args in [('codex', ['codex', 'resume']), ('claude', ['claude', '--resume'])]:
            def fake_run(*argv):
                if argv[0] == 'tmux':
                    return '%3\t0:2.0\t30\t/project\n%3\tgroup:2.0\t30\t/project'
                if '-ww' in argv:
                    return ' '.join(args + [SESSION, 'private text'])
                return '30 1 zsh\n31 30 child\n32 31 ' + command
            self.module['run'] = fake_run
            self.module['main']('save')
            saved = Path(str(self.layout) + '.agents.json')
            self.assertEqual(saved.stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads(saved.read_text()), [
                {'pane': '0:2.0', 'cwd': '/project', 'command': args + [SESSION]}])
            (self.state / 'agents.json').write_text('[]')
            with patch('builtins.print') as output:
                self.module['main']('dry-run')
                output.assert_called_once_with('0:2.0', 'cd -- /project && ' + ' '.join(args + [SESSION]))

    def test_agent_resume_does_not_send_keys_to_busy_panes(self):
        (self.state / 'agents.json').write_text(json.dumps([
            {'pane': '0:0.0', 'cwd': '/test', 'command': ['codex', 'resume', '--last']}]))
        self.module['run'] = lambda *args: 'vim'
        with patch('subprocess.run') as send:
            self.module['main']('restore')
            send.assert_not_called()

    def test_missing_sidecar_does_not_restore_a_different_layout(self):
        (self.state / 'agents.json').write_text(json.dumps([
            {'pane': '0:0.0', 'cwd': '/test', 'command': ['codex', 'resume', '--last']}]))
        with patch('builtins.print') as output:
            self.module['main']('dry-run')
            output.assert_called_once_with('0:0.0', 'cd -- /test && codex resume --last')
        (self.layout.parent / 'tmux_resurrect_2.txt.agents.json').write_text('[]')
        with patch('builtins.print') as output:
            self.module['main']('dry-run')
            output.assert_not_called()

    def test_claude_session_file_and_explicit_resume_flag(self):
        session = self.module['HOME'] / '.claude/sessions/87.json'
        session.parent.mkdir(parents=True)
        session.write_text(json.dumps({'sessionId': SESSION}))
        self.module['run'] = lambda *args: 'claude --resume=' + SESSION
        expected = ['claude', '--resume', SESSION]
        self.assertEqual(self.module['resume_command']('87', 'node'), expected)
        self.assertEqual(self.module['resume_command']('88', 'claude'), expected)
