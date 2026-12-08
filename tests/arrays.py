import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path

TESTS = Path(__file__).resolve().parent
PROGRAMS = ('dscli', 'symcfg', 'symaccess', 'symconfigure', 'naviseccli')


class ArrayTestCase(unittest.TestCase):
    """Gives a test the vendor programs as real executables.

    The directory has a space in its name on purpose: an install path with
    one must reach the program as a single argument.
    """

    def setUp(self):
        home = tempfile.TemporaryDirectory(prefix='pystorage ')
        self.addCleanup(home.cleanup)
        self.home = Path(home.name)
        bin_dir = self.home / 'bin'
        bin_dir.mkdir()
        # PyStorage is given its paths as text, as a caller would.
        self.bin = str(bin_dir)

        for program in PROGRAMS:
            path = bin_dir / program
            path.write_text(
                f'#!{sys.executable}\nimport sys\n'
                f'sys.path.insert(0, {str(TESTS)!r})\n'
                f'import fakecli\nfakecli.main({program!r})\n')
            path.chmod(path.stat().st_mode | stat.S_IXUSR)

        self.profile = str(self.home / 'dscli.profile_wxyz')
        Path(self.profile).touch()

        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ['FAKECLI_STATE'] = str(self.home)
        os.environ.pop('FAKECLI_PASSWORD', None)
        os.environ.pop('FAKECLI_DOWN', None)

    def program(self, name):
        """Path of one vendor program."""

        return str(Path(self.bin) / name)

    def commands(self):
        """Every command line the vendor programs received, oldest first."""

        log = self.home / 'commands.log'
        if not log.exists():
            return []
        return [json.loads(line) for line in log.read_text().splitlines()]

    def state(self):
        """What the arrays hold, or None while nothing has changed them."""

        path = self.home / 'state.json'
        if not path.exists():
            return None
        return json.loads(path.read_text())
