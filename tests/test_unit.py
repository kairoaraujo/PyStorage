import os
import subprocess
import sys
import unittest
from unittest import mock

import pystorage
from pystorage import Result
from pystorage import calc
from pystorage import runsub

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'fixtures')
REFUSED = Result(1, '', 'refused')


def sample(name):
    """Sample output of a vendor command, taken from the README."""

    with open(os.path.join(FIXTURES, name + '.txt')) as text:
        return text.read()


def answers(*results):
    """Stand in for runsub.cmd and keep the commands it was given."""

    return mock.patch.object(runsub, 'cmd', side_effect=list(results))


def sent(cmd):
    """The command lines a stand-in for runsub.cmd was given."""

    return [call[0][0] for call in cmd.call_args_list]


class TestResult(unittest.TestCase):

    def test_shape(self):
        self.assertEqual(Result(0), (0, '', ''))
        self.assertTrue(Result(0, 'out').ok)
        self.assertFalse(Result(2, 'out', 'err').ok)
        code, output, error = Result(2, 'out', 'err')
        self.assertEqual((code, output, error), (2, 'out', 'err'))
        self.assertIs(pystorage.Result, runsub.Result)


class TestCalc(unittest.TestCase):

    def test_sizes(self):
        # Computed with the release before the function was rewritten.
        expected = {1: 1093, 5: 5465, 9: 9837, 10: 10924, 11: 12017,
                    15: 16389, 19: 20761, 20: 21848, 23: 25127, 49: 53533,
                    50: 54620, 51: 55713, 53: 57899, 59: 64457, 60: 65544,
                    75: 81933, 99: 108153, 100: 109240, 110: 120164,
                    123: 134367, 150: 163860, 200: 218480}
        for size, cylinders in expected.items():
            self.assertEqual(calc.gb2cyl(size), cylinders, size)
        self.assertEqual(calc.gb2cyl(0), 0)


class TestRunsub(unittest.TestCase):

    def test_success_and_failure(self):
        # -S keeps a warning from the interpreter's own site packages out
        # of the error output.
        self.assertEqual(
            runsub.cmd([sys.executable, '-S', '-c', 'print("out")']),
            (0, 'out\n', ''))

        failed = runsub.cmd([
            sys.executable, '-S', '-c',
            'import sys; print("out"); sys.stderr.write("err"); sys.exit(3)'])
        self.assertEqual(failed, (3, 'out\n', 'err'))
        self.assertIsInstance(failed, Result)

    def test_an_argument_is_never_read_by_a_shell(self):
        out = runsub.cmd([sys.executable, '-c',
                          'import sys; print(sys.argv[1:])',
                          'a b; echo $HOME `id`'])
        self.assertEqual(out.output, "['a b; echo $HOME `id`']\n")

    def test_a_command_that_never_answers_is_an_error(self):
        with mock.patch.object(runsub, 'TIMEOUT', 0.2):
            out = runsub.cmd([sys.executable, '-c',
                              'import time; time.sleep(30)'])
        self.assertEqual(out, (
            124, '', 'No answer after 0.2 seconds: ' + sys.executable))

    def test_the_default_wait(self):
        self.assertEqual(runsub.TIMEOUT, 600)
        with mock.patch.object(subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=0, stdout='o', stderr='e')
            self.assertEqual(runsub.cmd(['cli']), (0, 'o', 'e'))
        run.assert_called_once_with(['cli'], text=True, capture_output=True,
                                    timeout=600)


class TestDS8K(unittest.TestCase):

    def setUp(self):
        self.ds8k = pystorage.DS8K('dscli', '/profile wxyz')
        self.base = ['dscli', '-cfg', '/profile wxyz']
        self.hosts = Result(0, sample('lshostconnect'))

    def test_attributes(self):
        self.assertEqual(repr(self.ds8k), '<pystorage.IBM.DS8K>')
        self.assertEqual(self.ds8k.dscli_bin, 'dscli')
        self.assertEqual(self.ds8k.dscli_profile, '/profile wxyz')
        self.assertEqual(self.ds8k.base_cmd, self.base)

    def test_host_fields(self):
        with answers(self.hosts, self.hosts, self.hosts) as cmd:
            self.assertEqual(self.ds8k.get_hostname('10234567890abcde'),
                             (0, 'LNXDBSRV001_TESTS', ''))
            self.assertEqual(self.ds8k.get_id('10234567890abcde'),
                             (0, '03DB', ''))
            self.assertEqual(self.ds8k.get_volgrpid('10234567890ABCDE'),
                             (0, 'V334', ''))
        self.assertEqual(sent(cmd)[0], self.base + [
            'lshostconnect', '-wwpn', '10234567890abcde'])

    def test_the_row_is_chosen_by_its_wwpn(self):
        lines = sample('lshostconnect').split('\n')
        other = lines[3].replace('LNXDBSRV001_TESTS', 'OTHER_HOST       ') \
            .replace('10234567890ABCDE', 'FFFFFFFFFFFFFFFF') \
            .replace('V334', 'V999')
        table = '\n'.join(lines[:3] + [other, lines[3], ''])
        with answers(Result(0, table), Result(0, table)):
            self.assertEqual(self.ds8k.get_volgrpid('10234567890abcde'),
                             (0, 'V334', ''))
            self.assertEqual(self.ds8k.get_hostname('ffffffffffffffff'),
                             (0, 'OTHER_HOST', ''))

    def test_a_value_with_spaces_does_not_shift_the_columns(self):
        self.assertEqual(
            pystorage.IBM.ds8k._table(sample('lshostconnect')),
            [{'Name': 'LNXDBSRV001_TESTS', 'ID': '03DB',
              'WWPN': '10234567890ABCDE', 'HostType': 'LinuxRHEL',
              'Profile': 'Intel - Linux RHEL', 'portgrp': '0',
              'volgrpID': 'V334', 'ESSIOport': 'all'}])
        self.assertEqual(pystorage.IBM.ds8k._table('====\nrow\n'), [])
        self.assertEqual(
            pystorage.IBM.ds8k._table('ID   Name\n=========\n01   A B'),
            [{'ID': '01', 'Name': 'A B'}])
        self.assertEqual(pystorage.IBM.ds8k._table('no table'), [])

    def test_no_host_and_unreadable_output(self):
        no_host = 'Date/Time: now\nCMUC00234I lshostconnect: No host.\n'
        with answers(Result(0, no_host)):
            self.assertEqual(self.ds8k.get_hostname('00'), (
                3, no_host, 'No host connection has the WWPN 00.'))
        with answers(Result(0, 'Date/Time: now\n')):
            self.assertEqual(self.ds8k.get_hostname('00'), (
                1, 'Date/Time: now\n', 'Unexpected lshostconnect output'))
        # A table without the column asked for is not read by position.
        headless = sample('lshostconnect').replace('volgrpID', 'other   ')
        with answers(Result(0, headless)):
            self.assertEqual(self.ds8k.get_volgrpid('10234567890abcde').code,
                             1)
        with answers(Result(0, 'ID   Name\n=========\n01   A\n')):
            self.assertEqual(self.ds8k.get_hostname('01').code, 1)
        with answers(Result(2, '', 'dscli: not connected')):
            self.assertEqual(self.ds8k.get_hostname('00'),
                             (2, '', 'dscli: not connected'))

    def test_listings(self):
        with answers(*[Result(0)] * 6) as cmd:
            self.ds8k.lsextpool()
            self.ds8k.lsextpool('-l -fmt default')
            self.ds8k.lsfbvol()
            self.ds8k.lsfbvol('-volgrp V334')
            self.ds8k.lshostconnect()
            self.ds8k.lshostconnect(1234)
        self.assertEqual(sent(cmd), [
            self.base + ['lsextpool'],
            self.base + ['lsextpool', '-l', '-fmt', 'default'],
            self.base + ['lsfbvol'],
            self.base + ['lsfbvol', '-volgrp', 'V334'],
            self.base + ['lshostconnect'],
            self.base + ['lshostconnect', '-wwpn', '1234']])

    def test_mkfbvol_and_chvolgrp(self):
        with answers(Result(0), Result(0), Result(0, 'done')) as cmd:
            self.ds8k.mkfbvol('P1', 50, 'DB', 'V334', '0101-0103')
            self.ds8k.mkfbvol('P1', 50, 'DB', 'V334', '0100 0101')
            self.assertEqual(self.ds8k.chvolgrp('0101-0103', 'V335'),
                             (0, 'done', ''))
        self.assertEqual(sent(cmd), [
            self.base + [
                'mkfbvol', '-extpool', 'P1', '-cap', '50', '-name', 'DB_#h',
                '-eam', 'rotateexts', '-sam', 'ese', '-volgrp', 'V334',
                '0101-0103'],
            self.base + [
                'mkfbvol', '-extpool', 'P1', '-cap', '50', '-name', 'DB_#h',
                '-eam', 'rotateexts', '-sam', 'ese', '-volgrp', 'V334',
                '0100', '0101'],
            self.base + ['chvolgrp', '-action', 'add', '-volume',
                         '0101-0103', 'V335']])

    def test_required_arguments(self):
        for call in (self.ds8k.get_hostname, self.ds8k.get_id,
                     self.ds8k.get_volgrpid, self.ds8k.mkfbvol,
                     self.ds8k.chvolgrp):
            with self.assertRaises(TypeError):
                call()


class TestVMAX(unittest.TestCase):

    def setUp(self):
        self.vmax = pystorage.VMAX('/symcli')

    def test_attributes(self):
        self.assertEqual(repr(self.vmax), '<pystorage.EMC.VMAX>')
        self.assertEqual(self.vmax.symcli_path, '/symcli')
        with self.assertRaises(TypeError):
            pystorage.VMAX()

    def test_commands(self):
        with answers(*[REFUSED] * 9) as cmd:
            self.vmax.list()
            self.vmax.lspools(108)
            self.vmax.lspools(108, '-thin -gb')
            self.vmax.ign(108, 1023)
            self.vmax.get_ign(108, 1023)
            self.vmax.mvn(108, 'IG')
            self.vmax.get_mvn(108, 'IG')
            self.vmax.sgn(108, 'MV')
            self.assertEqual(self.vmax.get_sgn(108, 'MV'), REFUSED)
        self.assertEqual(sent(cmd), [
            ['/symcli/symcfg', 'list'],
            ['/symcli/symcfg', '-sid', '108', 'list', '-pool'],
            ['/symcli/symcfg', '-sid', '108', 'list', '-pool', '-thin',
             '-gb'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'list',
             '-wwn', '1023'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'list',
             '-wwn', '1023'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'show',
             'IG'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'show',
             'IG'],
            ['/symcli/symaccess', '-sid', '108', 'show', 'view', 'MV'],
            ['/symcli/symaccess', '-sid', '108', 'show', 'view', 'MV']])

    def test_lspools_drops_the_legend(self):
        with answers(Result(0, 'pools\nLegend:\n  S = Snap', 'warning')):
            self.assertEqual(self.vmax.lspools(108),
                             (0, 'pools\n', 'warning'))
        with answers(REFUSED):
            self.assertEqual(self.vmax.lspools(108), REFUSED)

    def test_get_ign(self):
        with answers(Result(0, sample('symaccess_ign'))):
            self.assertEqual(self.vmax.get_ign('108', '10'),
                             (0, 'IG_LNXDBSRV001', ''))
        # Text after the name, or after the table, is not the name.
        trailing = sample('symaccess_ign').replace(
            'IG_LNXDBSRV001', '  IG_ONE extra') + '\nA note at the end.\n'
        with answers(Result(0, trailing)):
            self.assertEqual(self.vmax.get_ign('108', '10'),
                             (0, 'IG_ONE', ''))
        with answers(Result(0, 'Symmetrix ID : 108\n')):
            self.assertEqual(self.vmax.get_ign('108', '10'), (
                1, 'Symmetrix ID : 108\n', 'Unexpected symaccess output'))

    def test_get_mvn(self):
        with answers(Result(0, sample('symaccess_init'))):
            self.assertEqual(self.vmax.get_mvn('108', 'IG'),
                             (0, ['MV_LNXDBSRV001'], ''))
        views = ('   Masking View Names\n     {\n       MV_ONE extra\n\n'
                 '       MV_TWO\n     }\n   Parent Initiator Groups\n'
                 '     {\n       IG_PARENT\n     }\n')
        with answers(Result(0, views)):
            self.assertEqual(self.vmax.get_mvn('108', 'IG'),
                             (0, ['MV_ONE', 'MV_TWO'], ''))
        none = '   Masking View Names\n     {\n       None\n     }\n'
        with answers(Result(0, none)):
            self.assertEqual(self.vmax.get_mvn('108', 'IG'), (0, [], ''))
        with answers(Result(0, 'Initiator Group Name : IG\n')):
            self.assertEqual(self.vmax.get_mvn('108', 'IG'), (
                1, 'Initiator Group Name : IG\n',
                'Unexpected symaccess output'))

    def test_get_sgn(self):
        with answers(Result(0, sample('symaccess_view'))):
            self.assertEqual(self.vmax.get_sgn('108', 'MV'),
                             (0, 'SG_LNXDBSRV001', ''))
        # 'Storage Group Names' further down is another field.
        with answers(Result(0, '   Storage Group Names      : None\n')):
            self.assertEqual(self.vmax.get_sgn('108', 'MV').code, 1)
        with answers(Result(0, 'Masking View Name : MV\n')):
            self.assertEqual(self.vmax.get_sgn('108', 'MV'), (
                1, 'Masking View Name : MV\n',
                'Unexpected symaccess output'))

    def test_create_dev(self):
        with answers(Result(0), Result(0, 'done')) as cmd:
            self.vmax.create_dev('108', 2, 15, 0, 'regular', 'MYPOOLSAS01',
                                 'SG_LNXDBSRV001', 'commit')
            self.assertEqual(
                self.vmax.create_dev(108, '4', '100', '25', 'meta', 'POOL.1',
                                     'SG-1'), (0, 'done', ''))
        self.assertEqual(sent(cmd), [
            ['/symcli/symconfigure', '-sid', '108', '-cmd',
             'create dev count=2, size=16389 CYL, emulation=FBA , '
             'config=TDEV , binding to pool=MYPOOLSAS01, '
             'sg=SG_LNXDBSRV001 ;', 'commit', '-v', '-nop'],
            ['/symcli/symconfigure', '-sid', '108', '-cmd',
             'create dev count=4, size=109240 CYL, emulation=FBA, '
             'config=TDEV, meta_member_size=27313 CYL, meta_config=striped, '
             'binding to pool=POOL.1, sg=SG-1 ;', 'prepare', '-v', '-nop']])

    def test_create_dev_refuses_before_the_array_is_asked(self):
        with answers() as cmd:
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular', 'POOL',
                                     'SG', 'apply'),
                (1, '', 'The parameter action need to be prepare or commit.'))
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'thick', 'POOL', 'SG'),
                (1, '',
                 'argument dev_type is not valid. use: meta or regular'))
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular',
                                     'POOL; delete dev 0A1', 'SG'),
                (1, '', "The name 'POOL; delete dev 0A1' is not valid."))
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular', 'POOL',
                                     'SG, sg=OTHER').code, 1)
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular', '',
                                     'SG').code, 1)
            with self.assertRaises(TypeError):
                self.vmax.create_dev('108', 1, 10)
        cmd.assert_not_called()


class TestVNX(unittest.TestCase):

    def setUp(self):
        self.vnx = pystorage.VNX('navi', '10.0.0.1')
        self.base = ['navi', '-h', '10.0.0.1']
        self.ports = Result(0, sample('port_list'))

    def test_attributes(self):
        self.assertEqual(repr(self.vnx), '<pystorage.EMC.VNX>')
        self.assertEqual(
            (self.vnx.naviseccli_path, self.vnx.fst_address,
             self.vnx.sec_address, self.vnx.user, self.vnx.password,
             self.vnx.scope), ('navi', '10.0.0.1', '', None, None, '0'))
        vnx = pystorage.VNX('navi', 'a', 'b', 'u', 'p', 2)
        self.assertEqual((vnx.sec_address, vnx.user, vnx.password, vnx.scope),
                         ('b', 'u', 'p', 2))
        with self.assertRaises(TypeError):
            pystorage.VNX('navi')

    def test_wwn(self):
        self.assertEqual(self.vnx._validate_wwn('10234567890abcde'),
                         (0, '10:23:45:67:89:0A:BC:DE', ''))
        self.assertEqual(self.vnx._validate_wwn('10:23:45:67:89:0a:bc:de'),
                         (0, '10:23:45:67:89:0A:BC:DE', ''))
        self.assertEqual(self.vnx._validate_wwn('1023'),
                         (1, '', 'Invalid WWN: 1023'))
        self.assertEqual(self.vnx._validate_wwn('zz234567890abcde').code, 1)
        self.assertEqual(self.vnx._validate_wwn('10234567890abcde00').code, 1)
        self.assertEqual(self.vnx._validate_wwn(None).code, 1)

    def test_commands(self):
        with answers(*[Result(0)] * 7) as cmd:
            self.vnx.pools()
            self.vnx.port_list_all()
            self.vnx.show_lun(3)
            self.vnx.show_stggroup('SG 1')
            self.vnx.create_dev(None, 50, 'Pool 1', 103, 'DB2 LUN')
            self.vnx.create_dev('10.0.0.9', 50, 'P1', 103, 'DB2', 'Thin')
            self.vnx.mapping_dev('SG 1', 7, 103)
        self.assertEqual(sent(cmd), [
            self.base + ['storagepool', '-list'],
            self.base + ['port', '-list'],
            self.base + ['lun', '-list', '-l', '3'],
            self.base + ['storagegroup', '-list', '-gname', 'SG 1'],
            self.base + ['lun', '-create', '-type', 'NonThin', '-capacity',
                         '50', '-sq', 'gb', '-poolName', 'Pool 1', '-aa',
                         '1', '-l', '103', '-name', 'DB2 LUN'],
            ['navi', '-h', '10.0.0.9', 'lun', '-create', '-type', 'Thin',
             '-capacity', '50', '-sq', 'gb', '-poolName', 'P1', '-aa', '1',
             '-l', '103', '-name', 'DB2'],
            self.base + ['storagegroup', '-addhlu', '-gname', 'SG 1',
                         '-hlu', '7', '-alu', '103']])

    def test_required_arguments(self):
        for call in (self.vnx.get_luns, self.vnx.show_lun,
                     self.vnx.get_hostname, self.vnx.get_stggroup,
                     self.vnx.show_stggroup, self.vnx.get_hlu_stggroup,
                     self.vnx.create_dev, self.vnx.mapping_dev):
            with self.assertRaises(TypeError):
                call()

    def test_pool_list(self):
        with answers(Result(0, 'Pool Name:  P1: SAS\nPool ID:  0\n'
                               'Pool Name:  P2\n')):
            self.assertEqual(self.vnx.pool_list(), (0, ['P1: SAS', 'P2'], ''))
        with answers(REFUSED):
            self.assertEqual(self.vnx.pool_list(), REFUSED)

    def test_get_luns(self):
        with answers(Result(0, 'Pool Name:  P1\nLUNs:  103, 7, 21\n')) as cmd:
            self.assertEqual(self.vnx.get_luns('P 1'),
                             (0, ['7', '21', '103'], ''))
        self.assertEqual(sent(cmd), [self.base + [
            'storagepool', '-list', '-name', 'P 1']])
        with answers(Result(0, 'Pool Name:  P1\nLUNs:  \n')):
            self.assertEqual(self.vnx.get_luns('P1'), (
                1, 'Pool Name:  P1\nLUNs:  \n',
                "No LUNs found in Storage Pool 'P1'"))
        with answers(Result(0, 'Pool Name:  P1\n')):
            self.assertEqual(self.vnx.get_luns('P1').code, 1)
        with answers(REFUSED):
            self.assertEqual(self.vnx.get_luns('P1'), REFUSED)

    def test_host_by_wwn(self):
        with answers(*[self.ports] * 4):
            self.assertEqual(self.vnx.get_hostname('c0507605:17aa002c'),
                             (0, 'MYSERVER01', ''))
            self.assertEqual(self.vnx.get_stggroup('C0:50:76:05:17:AA:00:2C'),
                             (0, 'SG_MYSERVER01', ''))
            self.assertEqual(self.vnx.get_hostname('C0:50:76:05:17:AA:00:2E'),
                             (0, 'MYSERVER02', ''))
            self.assertEqual(self.vnx.get_stggroup('C0:50:76:05:17:AA:00:2E'),
                             (0, 'SG_MYSERVER02', ''))

    def test_a_wwn_is_the_node_name_or_the_port_name_whole(self):
        ports = ('Information about each HBA:\n'
                 'HBA UID:  20:00:00:24:FF:40:1B:3F:21:00:00:24:FF:40:1B:3F\n'
                 'Server Name:             FIRST\n'
                 '    StorageGroup Name:     SG_FIRST\n'
                 '    StorageGroup Name:     SG_FIRST_SP_B\n'
                 'Information about each HBA:\n'
                 'HBA UID:  20:00:00:24:FF:40:35:C1:21:00:00:24:FF:40:35:C1\n'
                 'Server Name:             SECOND\n'
                 '    StorageGroup Name:     SG_SECOND\n')
        with answers(*[Result(0, ports)] * 5):
            self.assertEqual(self.vnx.get_hostname('20000024ff401b3f').output,
                             'FIRST')
            self.assertEqual(self.vnx.get_stggroup('21000024ff401b3f').output,
                             'SG_FIRST')
            self.assertEqual(self.vnx.get_stggroup('21000024ff4035c1').output,
                             'SG_SECOND')
            # The end of the node name and the start of the port name.
            self.assertEqual(
                self.vnx.get_hostname('FF:40:1B:3F:21:00:00:24'),
                (1, '', 'WWN FF:40:1B:3F:21:00:00:24 not found.'))
            self.assertEqual(self.vnx.get_stggroup('0000000000000000').code,
                             1)

    def test_a_host_without_the_field_is_not_found(self):
        ports = ('Server Name:             STRAY\n'
                 'Information about each HBA:\n'
                 'Server Name:             NO_UID\n'
                 'Information about each HBA:\n'
                 'HBA UID:  20:00:00:24:FF:40:1B:3F:21:00:00:24:FF:40:1B:3F\n'
                 'Server Name:             FIRST\n')
        with answers(Result(0, ports), Result(0, ports)):
            self.assertEqual(self.vnx.get_stggroup('20000024ff401b3f').code,
                             1)
            self.assertEqual(self.vnx.get_hostname('2000002400000000').code,
                             1)

    def test_host_lookup_failures(self):
        with answers() as cmd:
            self.assertEqual(self.vnx.get_hostname('1023'),
                             (1, '', 'Invalid WWN: 1023'))
            self.assertEqual(self.vnx.get_stggroup('1023'),
                             (1, '', 'Invalid WWN: 1023'))
        cmd.assert_not_called()
        with answers(REFUSED, REFUSED):
            self.assertEqual(self.vnx.get_hostname('10234567890abcde'),
                             REFUSED)
            self.assertEqual(self.vnx.get_stggroup('10234567890abcde'),
                             REFUSED)

    def test_get_hlu_stggroup(self):
        group = sample('storagegroup_list')
        with answers(Result(0, group)):
            self.assertEqual(self.vnx.get_hlu_stggroup('SG'),
                             (0, ['0', '1', '2', '3', '4', '5', '6'], ''))
        # The table can be the last thing in the output, and numbers after
        # it are not pairs.
        with answers(Result(0, group.split('Shareable')[0].rstrip())):
            self.assertEqual(len(self.vnx.get_hlu_stggroup('SG').output), 7)
        with answers(Result(0, group + '    99               99\n')):
            self.assertEqual(len(self.vnx.get_hlu_stggroup('SG').output), 7)
        with answers(Result(0, '    9               9\n' + group)):
            self.assertEqual(len(self.vnx.get_hlu_stggroup('SG').output), 7)
        with answers(Result(0, 'Storage Group Name:    SG_EMPTY\n')):
            self.assertEqual(self.vnx.get_hlu_stggroup('SG_EMPTY'),
                             (0, [], ''))
        with answers(REFUSED):
            self.assertEqual(self.vnx.get_hlu_stggroup('NONE'), REFUSED)


class TestVNXSecurity(unittest.TestCase):

    def setUp(self):
        self.vnx = pystorage.VNX('navi', '10.0.0.1', '10.0.0.2', 'operator',
                                 'secret', 2)
        self.secure_a = ['navi', '-h', '10.0.0.1', '-addusersecurity',
                         '-user', 'operator', '-password', 'secret',
                         '-scope', '2']
        self.secure_b = ['navi', '-h', '10.0.0.2'] + self.secure_a[3:]

    def test_the_entry_is_written_once_for_each_address(self):
        with answers(*[Result(0)] * 3) as cmd:
            self.vnx.pools()
            self.vnx.mapping_dev('SG', 7, 103)
        self.assertEqual(sent(cmd), [
            self.secure_a,
            ['navi', '-h', '10.0.0.1', 'storagepool', '-list'],
            ['navi', '-h', '10.0.0.1', 'storagegroup', '-addhlu', '-gname',
             'SG', '-hlu', '7', '-alu', '103']])

    def test_it_needs_a_user_and_a_password(self):
        for user, password in (('operator', None), (None, 'secret')):
            vnx = pystorage.VNX('navi', '10.0.0.1', user=user,
                                password=password)
            with answers(Result(0)) as cmd:
                vnx.pools()
            self.assertEqual(sent(cmd),
                             [['navi', '-h', '10.0.0.1', 'storagepool',
                               '-list']])

    def test_the_default_scope(self):
        vnx = pystorage.VNX('navi', '10.0.0.1', user='u', password='p')
        with answers(Result(0), Result(0)) as cmd:
            vnx.pools()
        self.assertEqual(sent(cmd)[0][-2:], ['-scope', '0'])

    def test_a_refused_entry_stops_the_command_and_is_tried_again(self):
        vnx = pystorage.VNX('navi', '10.0.0.1', user='u', password='p')
        with answers(REFUSED, Result(0), Result(0, 'mapped')) as cmd:
            self.assertEqual(vnx.mapping_dev('SG', 7, 103), REFUSED)
            self.assertEqual(vnx.mapping_dev('SG', 7, 103), (0, 'mapped', ''))
        self.assertEqual(len(sent(cmd)), 3)
        self.assertIn('-addusersecurity', sent(cmd)[1])

    def test_a_read_goes_to_the_second_processor_when_the_first_fails(self):
        with answers(Result(0), REFUSED, Result(0), Result(0, 'pools')) as cmd:
            self.assertEqual(self.vnx.pools(), (0, 'pools', ''))
        self.assertEqual(sent(cmd), [
            self.secure_a,
            ['navi', '-h', '10.0.0.1', 'storagepool', '-list'],
            self.secure_b,
            ['navi', '-h', '10.0.0.2', 'storagepool', '-list']])

        with answers(REFUSED, Result(2, '', 'also refused')):
            self.assertEqual(self.vnx.port_list_all(),
                             (2, '', 'also refused'))

    def test_every_read_can_go_to_the_second_processor(self):
        vnx = pystorage.VNX('navi', 'a', 'b')
        for read in (vnx.pools, vnx.port_list_all,
                     lambda: vnx.get_luns('P1'), lambda: vnx.show_lun(3),
                     lambda: vnx.show_stggroup('SG')):
            with answers(REFUSED, Result(0, 'LUNs: 1\n')) as cmd:
                self.assertTrue(read().ok)
            self.assertEqual([c[2] for c in sent(cmd)], ['a', 'b'])

    def test_a_change_is_sent_once(self):
        with answers(Result(0), REFUSED) as cmd:
            self.assertEqual(self.vnx.mapping_dev('SG', 7, 103), REFUSED)
        self.assertEqual(len(sent(cmd)), 2)
        with answers(REFUSED) as cmd:
            self.assertEqual(self.vnx.create_dev(None, 50, 'P1', 103, 'DB2'),
                             REFUSED)
        self.assertEqual(len(sent(cmd)), 1)

    def test_one_processor_has_nowhere_else_to_ask(self):
        vnx = pystorage.VNX('navi', '10.0.0.1')
        with answers(REFUSED) as cmd:
            self.assertEqual(vnx.pools(), REFUSED)
        self.assertEqual(len(sent(cmd)), 1)
