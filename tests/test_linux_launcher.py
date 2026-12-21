"""Check the real launcher without opening a desktop window during unit tests."""
import os
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


class LinuxLauncherTests(unittest.TestCase):
    def test_isolated_fullscreen_for_new_and_older_konsole(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, body in (
                ('uname', 'echo Linux'),
                ('konsole', 'if [ "$1" = --help ]; then echo "$HELP_TEXT"; else printf "%s\\n" "$@"; fi'),
            ):
                path = Path(tmp) / name
                path.write_text('#!/bin/sh\n' + body + '\n')
                path.chmod(0o755)
            for help_text in ('--hide-toolbars', '--hide-tabbar'):
                env = dict(os.environ, PATH=tmp + os.pathsep + os.environ['PATH'], HELP_TEXT=help_text)
                args = subprocess.check_output(['sh', ROOT / 'scripts/open-terminal-setup'], env=env, text=True)
                expected = ['--separate', '--profile', 'TerminalSetup', '--fullscreen',
                            '--hide-menubar', '--hide-tabbar']
                if help_text == '--hide-toolbars':
                    expected.append('--hide-toolbars')
                self.assertEqual(args.splitlines(), expected)
