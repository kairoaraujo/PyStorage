#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#
import json
import os
import shutil
import stat
import sys
import tempfile
import unittest

TESTS = os.path.dirname(os.path.abspath(__file__))
PROGRAMS = ('dscli', 'symcfg', 'symaccess', 'symconfigure', 'naviseccli')


class ArrayTestCase(unittest.TestCase):
    """Gives a test the vendor programs as real executables.

    The directory has a space in its name on purpose: an install path with
    one must reach the program as a single argument.
    """

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix='pystorage ')
        self.addCleanup(shutil.rmtree, self.home)
        self.bin = os.path.join(self.home, 'bin')
        os.mkdir(self.bin)

        for program in PROGRAMS:
            path = os.path.join(self.bin, program)
            with open(path, 'w') as script:
                script.write('#!{0}\nimport sys\nsys.path.insert(0, {1!r})\n'
                             'import fakecli\nfakecli.main({2!r})\n'.format(
                                 sys.executable, TESTS, program))
            os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR)

        self.profile = os.path.join(self.home, 'dscli.profile_wxyz')
        open(self.profile, 'w').close()

        saved = dict(os.environ)
        self.addCleanup(lambda: (os.environ.clear(), os.environ.update(saved)))
        os.environ['FAKECLI_STATE'] = self.home
        os.environ.pop('FAKECLI_PASSWORD', None)

    def commands(self):
        """Every command line the vendor programs received, oldest first."""

        log = os.path.join(self.home, 'commands.log')
        if not os.path.exists(log):
            return []
        with open(log) as lines:
            return [json.loads(line) for line in lines]

    def state(self):
        """What the arrays hold, or None while nothing has changed them."""

        path = os.path.join(self.home, 'state.json')
        if not os.path.exists(path):
            return None
        with open(path) as saved:
            return json.load(saved)
