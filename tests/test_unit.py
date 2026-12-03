#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#
import subprocess
import sys
import unittest
from unittest import mock

import pystorage
from pystorage import calc
from pystorage import runsub

# Sample output of the vendor commands. The DSCLI and SYMCLI samples are
# the README's; the storage group follows the layout get_hlu_stggroup reads.
LSHOSTCONNECT = (
    'Date/Time: January 21, 2016 10:36:55 AM BRST IBM DSCLI Version: '
    '7.7.5.61 DS: IBM.2107-82BWXYZ\n'
    'Name                 ID   WWPN             HostType  Profile'
    '            portgrp volgrpID ESSIOport\n'
    '=========================================================='
    '========================================\n'
    'LNXDBSRV001_TESTS    03DB 10234567890ABCDE LinuxRHEL Intel - Linux '
    'RHEL       0 V334     all\n')

SYMACCESS_IGN = (
    'Symmetrix ID          : 000000000108\n'
    'Initiator Group Name\n'
    '--------------------\n'
    'IG_LNXDBSRV001\n'
    '\n')

STORAGEGROUP = (
    'Storage Group Name:    SG_SERVER_DB2\n'
    'HLU/ALU Pairs:\n'
    '\n'
    '  HLU Number     ALU Number\n'
    '  ----------     ----------\n'
    '    0               100\n'
    '    1               101\n'
    '\n'
    'Shareable:             YES\n')


def answers(*results):
    """Stand in for runsub.cmd and keep the commands it was given."""

    return mock.patch.object(runsub, 'cmd', side_effect=list(results))


class TestCalc(unittest.TestCase):

    def test_sizes_from_the_documented_samples(self):
        self.assertEqual(calc.gb2cyl(5), 5 * 1093)
        self.assertEqual(calc.gb2cyl(10), 10924)
        self.assertEqual(calc.gb2cyl(15), 10924 + 5 * 1093)
        self.assertEqual(calc.gb2cyl(23), 2 * 10924 + 3 * 1093)
        self.assertEqual(calc.gb2cyl(50), 54620)
        self.assertEqual(calc.gb2cyl(53), 54620 + 3 * 1093)
        self.assertEqual(calc.gb2cyl(75), 54620 + 2 * 10924 + 5 * 1093)

    def test_cylinders_are_whole_numbers(self):
        for size in range(1, 200):
            self.assertIsInstance(calc.gb2cyl(size), int)


class TestRunsub(unittest.TestCase):

    def test_success_and_failure_shapes(self):
        ok = runsub.cmd([sys.executable, '-c', 'print("out")'])
        self.assertEqual(ok, (0, 'out\n'))

        # -S keeps a warning from the interpreter's own site packages out
        # of the error output.
        failed = runsub.cmd([
            sys.executable, '-S', '-c',
            'import sys; print("out"); sys.stderr.write("err"); sys.exit(3)'])
        self.assertEqual(failed, (3, 'err', 'out\n'))

    def test_an_argument_is_never_read_by_a_shell(self):
        out = runsub.cmd([sys.executable, '-c',
                          'import sys; print(sys.argv[1:])',
                          'a b; echo $HOME `id`'])
        self.assertEqual(out, (0, "['a b; echo $HOME `id`']\n"))

    def test_a_string_is_split_with_quoting(self):
        with mock.patch.object(subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=0, stdout='', stderr='')
            runsub.cmd("cli -name 'Pool 1'")
        self.assertEqual(run.call_args[0][0], ['cli', '-name', 'Pool 1'])

    def test_a_command_that_never_answers_is_an_error(self):
        with mock.patch.object(runsub, 'TIMEOUT', 0.2):
            out = runsub.cmd([sys.executable, '-c',
                              'import time; time.sleep(30)'])
        self.assertEqual(out[0], 124)
        self.assertEqual(len(out), 3)


class TestDS8K(unittest.TestCase):

    def setUp(self):
        self.ds8k = pystorage.DS8K('/opt/ibm/dscli/dscli', '/profile wxyz')

    def test_host_fields(self):
        with answers((0, LSHOSTCONNECT), (0, LSHOSTCONNECT),
                     (0, LSHOSTCONNECT)) as cmd:
            self.assertEqual(self.ds8k.get_hostname('10234567890abcde'),
                             (0, 'LNXDBSRV001_TESTS'))
            self.assertEqual(self.ds8k.get_id('10234567890abcde'),
                             (0, '03DB'))
            self.assertEqual(self.ds8k.get_volgrpid('10234567890abcde'),
                             (0, 'V334'))
        self.assertEqual(cmd.call_args[0][0], [
            '/opt/ibm/dscli/dscli', '-cfg', '/profile wxyz',
            'lshostconnect', '-wwpn', '10234567890abcde'])

    def test_no_host_and_short_output(self):
        with answers((0, 'Date/Time: now\nCMUC00234I lshostconnect: No '
                         'host connection found.\n')):
            self.assertEqual(self.ds8k.get_hostname('00')[0], 3)
        with answers((0, 'Date/Time: now\n')):
            self.assertEqual(self.ds8k.get_hostname('00')[0], 1)
        with answers((2, 'dscli: not connected', '')):
            self.assertEqual(self.ds8k.get_hostname('00'),
                             (2, 'dscli: not connected', ''))

    def test_mkfbvol_and_chvolgrp(self):
        with answers((0, ''), (0, '')) as cmd:
            self.ds8k.mkfbvol('P1', 50, 'DB', 'V334', '0101-0103')
            self.ds8k.chvolgrp('0101-0103', 'V335')
        self.assertEqual(cmd.call_args_list[0][0][0][3:], [
            'mkfbvol', '-extpool', 'P1', '-cap', '50', '-name', 'DB_#h',
            '-eam', 'rotateexts', '-sam', 'ese', '-volgrp', 'V334',
            '0101-0103'])
        self.assertEqual(cmd.call_args_list[1][0][0][3:], [
            'chvolgrp', '-action', 'add', '-volume', '0101-0103', 'V335'])

    def test_optional_arguments(self):
        with answers((0, '')) as cmd:
            self.ds8k.lsfbvol('-volgrp V334')
        self.assertEqual(cmd.call_args[0][0][3:],
                         ['lsfbvol', '-volgrp', 'V334'])

    def test_representation(self):
        self.assertEqual(repr(self.ds8k), '<pystorage.IBM.DS8K>')


class TestVMAX(unittest.TestCase):

    def setUp(self):
        self.vmax = pystorage.VMAX('/opt/emc/SYMCLI/bin')

    def test_the_symcli_path_is_required(self):
        with answers() as cmd:
            self.assertEqual(pystorage.VMAX().lspools('108'),
                             [1, 'The symcli path is required'])
        cmd.assert_not_called()

    def test_get_ign(self):
        with answers((0, SYMACCESS_IGN)) as cmd:
            self.assertEqual(
                self.vmax.get_ign('108', '10:23:45:67:89:0A:BC:DE'),
                (0, 'IG_LNXDBSRV001'))
        self.assertEqual(cmd.call_args[0][0], [
            '/opt/emc/SYMCLI/bin/symaccess', '-sid', '108', '-type', 'init',
            'list', '-wwn', '10:23:45:67:89:0A:BC:DE'])

    def test_create_dev(self):
        with answers((0, '')) as cmd:
            self.vmax.create_dev('108', 2, 15, 0, 'regular', 'MYPOOLSAS01',
                                 'SG_LNXDBSRV001', 'commit')
        self.assertEqual(cmd.call_args[0][0], [
            '/opt/emc/SYMCLI/bin/symconfigure', '-sid', '108', '-cmd',
            'create dev count=2, size=16389 CYL, emulation=FBA , '
            'config=TDEV , binding to pool=MYPOOLSAS01, '
            'sg=SG_LNXDBSRV001 ;', 'commit', '-v', '-nop'])

    def test_create_dev_refuses_a_name_that_adds_a_statement(self):
        with answers() as cmd:
            out = self.vmax.create_dev('108', 1, 10, 0, 'regular',
                                       'POOL; delete dev 0A1', 'SG')
        self.assertEqual(out[0], 1)
        cmd.assert_not_called()

    def test_representation(self):
        self.assertEqual(repr(self.vmax), '<pystorage.EMC.VMAX>')

    def test_every_lookup_needs_the_symcli_path(self):
        vmax = pystorage.VMAX()
        with answers() as cmd:
            for lookup in (vmax.ign, vmax.get_ign, vmax.get_mvn, vmax.sgn,
                           vmax.get_sgn):
                self.assertEqual(lookup('108', 'NAME'),
                                 [1, 'The symcli path is required'])
            self.assertEqual(
                vmax.create_dev('108', 1, 10, 0, 'regular', 'POOL', 'SG'),
                [1, 'The symcli path is required'])
        cmd.assert_not_called()

    def test_create_dev_refuses_an_unknown_action_or_type(self):
        with answers() as cmd:
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular', 'POOL',
                                     'SG', 'apply'),
                [1, 'The parameter action need to be prepare or commit.'])
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'thick', 'POOL', 'SG'),
                [1, 'argument dev_type is not valid. use: meta or regular'])
            self.assertEqual(
                self.vmax.create_dev('108', 1, 10, 0, 'regular', 'POOL',
                                     'SG, sg=OTHER')[0], 1)
        cmd.assert_not_called()

    def test_create_meta_dev(self):
        with answers((0, '')) as cmd:
            self.vmax.create_dev(108, '4', '100', '25', 'meta', 'POOL.1',
                                 'SG-1')
        self.assertEqual(cmd.call_args[0][0], [
            '/opt/emc/SYMCLI/bin/symconfigure', '-sid', '108', '-cmd',
            'create dev count=4, size=109240 CYL, emulation=FBA, '
            'config=TDEV, meta_member_size=27313 CYL, meta_config=striped, '
            'binding to pool=POOL.1, sg=SG-1 ;', 'prepare', '-v', '-nop'])


class TestVNX(unittest.TestCase):

    def test_wwn(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        self.assertEqual(vnx._validate_wwn('10234567890abcde'),
                         (0, '10:23:45:67:89:0A:BC:DE'))
        self.assertEqual(vnx._validate_wwn('10:23:45:67:89:0a:bc:de'),
                         (0, '10:23:45:67:89:0A:BC:DE'))
        self.assertEqual(vnx._validate_wwn('1023')[0], 1)
        self.assertEqual(vnx._validate_wwn('zz234567890abcde')[0], 1)
        self.assertEqual(vnx._validate_wwn('10234567890abcde00')[0], 1)
        self.assertEqual(vnx._validate_wwn('1023')[1], 'Invalid WWN: 1023')

    def test_representation(self):
        self.assertEqual(repr(pystorage.VNX()), '<pystorage.EMC.VNX>')

    def test_a_bad_wwn_is_refused_before_the_array_is_asked(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers() as cmd:
            self.assertEqual(vnx.get_hostname('1023'),
                             (1, 'Invalid WWN: 1023'))
            self.assertEqual(vnx.get_stggroup('1023'),
                             (1, 'Invalid WWN: 1023'))
        cmd.assert_not_called()

    def test_a_failed_port_list_is_passed_on(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        failure = (1, 'Could not connect', '')
        with answers(failure, failure):
            self.assertEqual(vnx.get_hostname('10234567890abcde'), failure)
            self.assertEqual(vnx.get_stggroup('10234567890abcde'), failure)
        with answers(failure):
            self.assertEqual(vnx.pool_list(), failure)

    def test_a_host_is_read_from_its_own_block_only(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        ports = ('Information about each HBA:\n'
                 'HBA UID:  AA:AA:AA:AA:AA:AA:AA:AA:10:23:45:67:89:0A:BC:DE\n'
                 'Server Name:             FIRST\n'
                 '    StorageGroup Name:     SG_FIRST\n'
                 'Information about each HBA:\n'
                 'HBA UID:  BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB:BB\n'
                 'Server Name:             SECOND\n'
                 '    StorageGroup Name:     SG_SECOND\n')
        with answers((0, ports), (0, ports)):
            self.assertEqual(vnx.get_hostname('10234567890abcde'),
                             (0, 'FIRST'))
            self.assertEqual(vnx.get_stggroup('10234567890abcde'),
                             (0, 'SG_FIRST'))

    def test_no_credentials_means_no_security_command(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers((0, 'Pool Name:  P1SAS600K15\n')) as cmd:
            self.assertEqual(vnx.pool_list(), (0, ['P1SAS600K15']))
        self.assertEqual(cmd.call_count, 1)

    def test_the_password_is_only_given_to_the_security_command(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1', '10.0.0.2',
                            user='operator', password='not-a-real-one')
        with answers((0, ''), (0, ''), (0, '')) as cmd:
            vnx.mapping_dev('SG SERVER DB2', '7', '103')
        commands = [call[0][0] for call in cmd.call_args_list]
        self.assertEqual([c[2] for c in commands[:2]],
                         ['10.0.0.1', '10.0.0.2'])
        self.assertEqual(commands[2], [
            'naviseccli', '-h', '10.0.0.1', 'storagegroup', '-addhlu',
            '-gname', 'SG SERVER DB2', '-hlu', '7', '-alu', '103'])

    def test_get_luns(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers((0, 'Pool Name:  P1\nLUNs:  103, 7, 21\n')):
            self.assertEqual(vnx.get_luns('P1'), (0, ['7', '21', '103']))
        with answers((1, 'Could not connect', '')):
            self.assertEqual(vnx.get_luns('P1'),
                             (1, 'Could not connect', ''))
        with answers((0, 'Pool Name:  P1\nLUNs:  \n')):
            self.assertEqual(vnx.get_luns('P1'),
                             (1, "No LUNs founds in Storage Pool 'P1'"))
        with answers((0, 'Pool Name:  P1\n')) as cmd:
            self.assertEqual(vnx.get_luns('P 1')[0], 1)
        self.assertEqual(cmd.call_args[0][0], [
            'naviseccli', '-h', '10.0.0.1', 'storagepool', '-list', '-name',
            'P 1'])

    def test_get_hlu_stggroup(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers((0, STORAGEGROUP)):
            self.assertEqual(vnx.get_hlu_stggroup('SG_SERVER_DB2'),
                             (0, ['0', '1']))
        with answers((0, 'Storage Group Name:    SG_EMPTY\n')):
            self.assertEqual(vnx.get_hlu_stggroup('SG_EMPTY'), (0, []))
        with answers((1, 'The group name or UID does not match', '')):
            self.assertEqual(vnx.get_hlu_stggroup('NONE')[0], 1)
        # The table can be the last thing in the output.
        with answers((0, STORAGEGROUP.split('\nShareable')[0].rstrip())):
            self.assertEqual(vnx.get_hlu_stggroup('SG_SERVER_DB2'),
                             (0, ['0', '1']))

    def test_create_dev_uses_the_first_address(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers((0, '')) as cmd:
            vnx.create_dev(lun_size=50, pool_name='Pool 1', lu='103',
                           lun_name='DB2_LUN_103')
        self.assertEqual(cmd.call_args[0][0], [
            'naviseccli', '-h', '10.0.0.1', 'lun', '-create', '-type',
            'NonThin', '-capacity', '50', '-sq', 'gb', '-poolName',
            'Pool 1', '-aa', '1', '-l', '103', '-name', 'DB2_LUN_103'])
        with answers((0, '')) as cmd:
            vnx.create_dev('10.0.0.2', 50, 'P1', 103, 'DB2', lun_type='Thin')
        self.assertEqual(cmd.call_args[0][0][:7], [
            'naviseccli', '-h', '10.0.0.2', 'lun', '-create', '-type',
            'Thin'])

    def test_show_commands(self):
        vnx = pystorage.VNX('naviseccli', '10.0.0.1')
        with answers((0, 'lun'), (0, 'group'), (0, 'ports')) as cmd:
            self.assertEqual(vnx.show_lun(3), (0, 'lun'))
            self.assertEqual(vnx.show_stggroup('SG 1'), (0, 'group'))
            self.assertEqual(vnx.port_list_all(), (0, 'ports'))
        self.assertEqual([call[0][0][3:] for call in cmd.call_args_list], [
            ['lun', '-list', '-l', '3'],
            ['storagegroup', '-list', '-gname', 'SG 1'],
            ['port', '-list']])


if __name__ == '__main__':
    unittest.main()


def sent(cmd):
    """The command lines a stand-in for runsub.cmd was given."""

    return [call[0][0] for call in cmd.call_args_list]


class TestCalcTable(unittest.TestCase):

    def test_every_size_follows_the_documented_rule(self):
        for size in range(1, 201):
            fifties, rest = divmod(size, 50)
            tens, units = divmod(rest, 10)
            self.assertEqual(
                calc.gb2cyl(size),
                fifties * 54620 + tens * 10924 + units * 1093, size)


class TestRunsubTimeout(unittest.TestCase):

    def test_the_message_names_the_program_and_the_wait(self):
        with mock.patch.object(runsub, 'TIMEOUT', 0.2):
            out = runsub.cmd([sys.executable, '-c',
                              'import time; time.sleep(30)'])
        self.assertEqual(out, (
            124, 'No answer after 0.2 seconds: ' + sys.executable, ''))

    def test_the_default_wait(self):
        self.assertEqual(runsub.TIMEOUT, 600)
        with mock.patch.object(subprocess, 'run') as run:
            run.return_value = mock.Mock(returncode=0, stdout='o', stderr='')
            self.assertEqual(runsub.cmd(['cli']), (0, 'o'))
        run.assert_called_once_with(
            ['cli'], universal_newlines=True, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, timeout=600)


class TestDS8KCommands(unittest.TestCase):

    def setUp(self):
        self.ds8k = pystorage.DS8K('dscli', 'profile')
        self.base = ['dscli', '-cfg', 'profile']

    def test_attributes(self):
        self.assertEqual(self.ds8k.dscli_bin, 'dscli')
        self.assertEqual(self.ds8k.dscli_profile, 'profile')
        self.assertEqual(self.ds8k.base_cmd, self.base)

    def test_defaults(self):
        with answers(*[(0, LSHOSTCONNECT)] * 6) as cmd:
            self.ds8k.lsextpool()
            self.ds8k.lsfbvol()
            self.ds8k.lshostconnect()
            self.ds8k.get_hostname()
            self.ds8k.get_id()
            self.ds8k.get_volgrpid()
        self.assertEqual(sent(cmd), [
            self.base + ['lsextpool'],
            self.base + ['lsfbvol'],
            self.base + ['lshostconnect'],
            self.base + ['lshostconnect', '-wwpn', ''],
            self.base + ['lshostconnect', '-wwpn', ''],
            self.base + ['lshostconnect', '-wwpn', '']])

    def test_arguments(self):
        with answers((0, ''), (0, LSHOSTCONNECT)) as cmd:
            self.ds8k.lsextpool('-l -fmt default')
            self.assertEqual(self.ds8k.get_id(1234), (0, '03DB'))
        self.assertEqual(sent(cmd), [
            self.base + ['lsextpool', '-l', '-fmt', 'default'],
            self.base + ['lshostconnect', '-wwpn', '1234']])

    def test_no_host_is_told_from_other_output(self):
        no_host = 'Date/Time: now\nCMUC00234I lshostconnect: No host'
        self.assertEqual(self.ds8k._check_internal_rc((0, no_host)),
                         [3, no_host])
        self.assertEqual(self.ds8k._check_internal_rc((0, 'CMUC00234I')),
                         (0, 'CMUC00234I'))
        with answers((0, 'one line')):
            self.assertEqual(self.ds8k.get_hostname('00'), [
                1, 'Unexpected lshostconnect output', 'one line'])


class TestVMAXCommands(unittest.TestCase):

    def setUp(self):
        self.vmax = pystorage.VMAX('/symcli')

    def test_defaults(self):
        self.assertEqual(pystorage.VMAX().symcli_path, '')
        self.assertEqual(pystorage.VMAX().validate_args(),
                         'The symcli path is required')
        self.assertIsNone(self.vmax.validate_args())
        with answers(*[(1, 'refused', '')] * 8) as cmd:
            self.vmax.list()
            self.vmax.lspools()
            self.vmax.ign()
            self.vmax.get_ign()
            self.vmax.mvn()
            self.vmax.get_mvn()
            self.vmax.sgn()
            self.vmax.get_sgn()
        self.assertEqual(sent(cmd), [
            ['/symcli/symcfg', 'list'],
            ['/symcli/symcfg', '-sid', '', 'list', '-pool'],
            ['/symcli/symaccess', '-sid', '', '-type', 'init', 'list',
             '-wwn', ''],
            ['/symcli/symaccess', '-sid', '', '-type', 'init', 'list',
             '-wwn', ''],
            ['/symcli/symaccess', '-sid', '', '-type', 'init', 'show', ''],
            ['/symcli/symaccess', '-sid', '', '-type', 'init', 'show', ''],
            ['/symcli/symaccess', '-sid', '', 'show', 'view', ''],
            ['/symcli/symaccess', '-sid', '', 'show', 'view', '']])

    def test_arguments(self):
        with answers(*[(1, 'refused', '')] * 4) as cmd:
            self.vmax.lspools(108, '-thin -gb')
            self.vmax.ign(108, 1023)
            self.vmax.mvn(108, 'IG')
            self.vmax.sgn(108, 'MV')
        self.assertEqual(sent(cmd), [
            ['/symcli/symcfg', '-sid', '108', 'list', '-pool', '-thin',
             '-gb'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'list',
             '-wwn', '1023'],
            ['/symcli/symaccess', '-sid', '108', '-type', 'init', 'show',
             'IG'],
            ['/symcli/symaccess', '-sid', '108', 'show', 'view', 'MV']])

    def test_create_dev_defaults(self):
        with answers() as cmd:
            self.assertEqual(self.vmax.create_dev(),
                             [1, "The name '' is not valid."])
            self.assertEqual(
                self.vmax.create_dev(pool='P', sgn='S'),
                [1, 'argument dev_type is not valid. use: meta or regular'])
        cmd.assert_not_called()
        with answers((0, ''), (0, '')) as cmd:
            self.vmax.create_dev(pool='P', sgn='S', lun_type='regular')
            self.vmax.create_dev(pool='P', sgn='S', lun_type='meta')
        self.assertEqual(sent(cmd), [
            ['/symcli/symconfigure', '-sid', '', '-cmd',
             'create dev count=0, size=0 CYL, emulation=FBA , '
             'config=TDEV , binding to pool=P, sg=S ;', 'prepare', '-v',
             '-nop'],
            ['/symcli/symconfigure', '-sid', '', '-cmd',
             'create dev count=0, size=0 CYL, emulation=FBA, config=TDEV, '
             'meta_member_size=0 CYL, meta_config=striped, '
             'binding to pool=P, sg=S ;', 'prepare', '-v', '-nop']])

    def test_masking_views_are_read_one_to_a_line(self):
        views = ('Initiator Group Name    : IG\n'
                 '   Masking View Names\n     {\n       MV_ONE extra\n\n'
                 '       MV_TWO\n     }\n   Parent Initiator Groups\n'
                 '     {\n       None\n     }\n')
        with answers((0, views)):
            self.assertEqual(self.vmax.get_mvn('108', 'IG'),
                             [0, 'MV_ONE', 'MV_TWO'])

    def test_the_initiator_group_is_the_last_line(self):
        with answers((0, 'Symmetrix ID : 108\nGroup Name\n-----\n'
                         'IG_ONE extra words\n\n\n')):
            self.assertEqual(self.vmax.get_ign('108', '10'), (0, 'IG_ONE'))


class TestVNXCommands(unittest.TestCase):

    def setUp(self):
        self.vnx = pystorage.VNX('navi', '10.0.0.1')
        self.base = ['navi', '-h', '10.0.0.1']

    def test_attributes(self):
        vnx = pystorage.VNX()
        self.assertEqual(
            (vnx.naviseccli_path, vnx.fst_address, vnx.sec_address,
             vnx.user, vnx.password, vnx.scope), ('', '', '', None, None, '0'))
        vnx = pystorage.VNX('navi', 'a', 'b', 'u', 'p', 2)
        self.assertEqual(
            (vnx.naviseccli_path, vnx.fst_address, vnx.sec_address,
             vnx.user, vnx.password, vnx.scope),
            ('navi', 'a', 'b', 'u', 'p', 2))

    def test_the_security_file_needs_a_user_and_a_password(self):
        for user, password in (('operator', None), (None, 'secret')):
            vnx = pystorage.VNX('navi', '10.0.0.1', user=user,
                                password=password)
            with answers((0, '')) as cmd:
                vnx.pools()
            self.assertEqual(sent(cmd),
                             [self.base + ['storagepool', '-list']])

    def test_the_security_command(self):
        vnx = pystorage.VNX('navi', '10.0.0.1', user='operator',
                            password='secret')
        with answers((0, ''), (0, '')) as cmd:
            vnx.pools()
        self.assertEqual(sent(cmd), [
            self.base + ['-addusersecurity', '-user', 'operator',
                         '-password', 'secret', '-scope', '0'],
            self.base + ['storagepool', '-list']])

        vnx = pystorage.VNX('navi', '10.0.0.1', '10.0.0.2', 'operator',
                            'secret', 2)
        with answers((0, ''), (0, ''), (0, '')) as cmd:
            vnx.pools()
        self.assertEqual(sent(cmd)[1], [
            'navi', '-h', '10.0.0.2', '-addusersecurity', '-user',
            'operator', '-password', 'secret', '-scope', '2'])

    def test_defaults(self):
        with answers(*[(1, 'refused', '')] * 4) as cmd:
            self.vnx.get_luns()
            self.vnx.create_dev()
            self.vnx.mapping_dev()
            self.vnx.port_list_all()
        self.assertEqual(sent(cmd), [
            self.base + ['storagepool', '-list', '-name', 'None'],
            self.base + ['lun', '-create', '-type', 'NonThin', '-capacity',
                         'None', '-sq', 'gb', '-poolName', 'None', '-aa',
                         '1', '-l', 'None', '-name', 'None'],
            self.base + ['storagegroup', '-addhlu', '-gname', 'None',
                         '-hlu', 'None', '-alu', 'None'],
            self.base + ['port', '-list']])
        self.assertEqual(self.vnx._validate_wwn(),
                         (1, 'Invalid WWN: NONE'))
        with answers() as cmd:
            self.assertEqual(self.vnx.get_hostname(), (1, 'Invalid WWN: '))
            self.assertEqual(self.vnx.get_stggroup(), (1, 'Invalid WWN: '))
        cmd.assert_not_called()

    def test_show_commands(self):
        with answers(*[(0, '')] * 3) as cmd:
            self.vnx.show_lun('3')
            self.vnx.show_stggroup('SG')
            self.vnx.pools()
        self.assertEqual(sent(cmd), [
            self.base + ['lun', '-list', '-l', '3'],
            self.base + ['storagegroup', '-list', '-gname', 'SG'],
            self.base + ['storagepool', '-list']])

    def test_a_host_before_the_first_block_header_is_not_matched(self):
        ports = ('Server Name:             STRAY\n'
                 '    StorageGroup Name:     SG_STRAY\n'
                 'Information about each HBA:\n'
                 'HBA UID:  AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA:AA\n')
        with answers((0, ports), (0, ports)):
            self.assertEqual(self.vnx.get_hostname('10234567890abcde')[0], 1)
            self.assertEqual(self.vnx.get_stggroup('10234567890abcde')[0], 1)
