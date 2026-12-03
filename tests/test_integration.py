"""Each class against the vendor programs as real processes."""
import os

import pystorage
from tests.arrays import ArrayTestCase


class TestDS8K(ArrayTestCase):

    def setUp(self):
        super().setUp()
        self.ds8k = pystorage.DS8K(os.path.join(self.bin, 'dscli'),
                                   self.profile)

    def test_listings(self):
        code, pools, _ = self.ds8k.lsextpool()
        self.assertEqual(code, 0)
        self.assertIn('P3   P3 fb', pools)

        code, volumes, _ = self.ds8k.lsfbvol('-lss 01')
        self.assertEqual(code, 0)
        self.assertIn('LUN_0102', volumes)
        self.assertEqual(self.commands()[-1][3:], ['lsfbvol', '-lss', '01'])

        self.assertIn('LNXDBSRV001_TESTS', self.ds8k.lshostconnect()[1])

    def test_host_by_wwpn(self):
        self.assertEqual(self.ds8k.get_hostname('10234567890abcde'),
                         (0, 'LNXDBSRV001_TESTS', ''))
        self.assertEqual(self.ds8k.get_id('10234567890abcde'),
                         (0, '03DB', ''))
        self.assertEqual(self.ds8k.get_volgrpid('10234567890abcde'),
                         (0, 'V334', ''))

    def test_unknown_wwpn(self):
        out = self.ds8k.get_hostname('ffffffffffffffff')
        self.assertEqual(out.code, 3)
        self.assertIn('CMUC00234I', out.output)
        self.assertIn('ffffffffffffffff', out.error)

    def test_missing_profile(self):
        ds8k = pystorage.DS8K(os.path.join(self.bin, 'dscli'),
                              os.path.join(self.home, 'no such profile'))
        out = ds8k.get_volgrpid('10234567890abcde')
        self.assertEqual(out.code, 2)
        self.assertIn('CMUN00019E', out.error)

    def test_volumes(self):
        code, created, _ = self.ds8k.mkfbvol('P1', 50, 'LUN', 'V334',
                                          '0100 0101 0102 0103')
        self.assertEqual(code, 0)
        self.assertEqual(created.count('successfully created'), 4)
        self.assertIn('FB volume 0103', created)

        code, moved, _ = self.ds8k.chvolgrp('0101-0103', 'V335')
        self.assertEqual(code, 0)
        self.assertIn('Volume group V335 successfully modified', moved)


class TestVMAX(ArrayTestCase):

    def setUp(self):
        super().setUp()
        self.vmax = pystorage.VMAX(self.bin)

    def test_listings(self):
        code, arrays, _ = self.vmax.list()
        self.assertEqual(code, 0)
        self.assertIn('000000000108 Remote', arrays)

        code, pools, _ = self.vmax.lspools(108, '-thin')
        self.assertEqual(code, 0)
        self.assertIn('MYPOOLSATA01', pools)
        self.assertNotIn('Legend', pools)
        self.assertEqual(self.commands()[-1],
                         ['symcfg', '-sid', '108', 'list', '-pool', '-thin'])

    def test_unknown_array(self):
        out = self.vmax.lspools('999')
        self.assertEqual(out.code, 1)
        self.assertIn('was not found', out.error)

    def test_from_wwn_to_storage_group(self):
        wwn = '10:23:45:67:89:0A:BC:DE'
        self.assertIn('Initiator Group Name', self.vmax.ign('108', wwn)[1])
        self.assertEqual(self.vmax.get_ign('108', wwn),
                         (0, 'IG_LNXDBSRV001', ''))
        self.assertIn('Masking View Names',
                      self.vmax.mvn('108', 'IG_LNXDBSRV001')[1])
        self.assertEqual(self.vmax.get_mvn('108', 'IG_LNXDBSRV001'),
                         (0, ['MV_LNXDBSRV001'], ''))
        self.assertIn('Port Group Name',
                      self.vmax.sgn('108', 'MV_LNXDBSRV001')[1])
        self.assertEqual(self.vmax.get_sgn('108', 'MV_LNXDBSRV001'),
                         (0, 'SG_LNXDBSRV001', ''))

    def test_unknown_names(self):
        self.assertEqual(self.vmax.get_ign('108', '00:00')[0], 1)
        self.assertEqual(self.vmax.get_mvn('108', 'IG_NONE')[0], 1)
        self.assertEqual(self.vmax.get_sgn('108', 'MV_NONE')[0], 1)

    def test_create_regular_devices(self):
        code, prepared, _ = self.vmax.create_dev(
            '108', 2, '50', '0', 'regular', 'MYPOOLSAS02', 'SG_LNXDBSRV001')
        self.assertEqual(code, 0)
        self.assertIn('create dev count=2, size=54620 CYL', prepared)
        self.assertIn('PREPARE', prepared)
        self.assertEqual(self.state()['symdevs'], 0)

        code, committed, _ = self.vmax.create_dev(
            '108', 2, '50', '0', 'regular', 'MYPOOLSAS02', 'SG_LNXDBSRV001',
            'commit')
        self.assertEqual(code, 0)
        self.assertIn('COMMIT', committed)
        self.assertEqual(self.state()['symdevs'], 2)

    def test_create_meta_devices(self):
        code, committed, _ = self.vmax.create_dev(
            '108', 1, 100, 25, 'meta', 'MYPOOLSAS02', 'SG_LNXDBSRV001',
            'commit')
        self.assertEqual(code, 0)
        self.assertIn('size=109240 CYL', committed)
        self.assertIn('meta_member_size=27313 CYL', committed)
        self.assertEqual(self.state()['symdevs'], 1)


class TestVNX(ArrayTestCase):

    def setUp(self):
        super().setUp()
        self.vnx = pystorage.VNX(os.path.join(self.bin, 'naviseccli'),
                                 '10.0.0.1')

    def test_pools_and_luns(self):
        self.assertIn('Raid Type:  r_5', self.vnx.pools()[1])
        self.assertEqual(self.vnx.pool_list(), (0, ['P1SAS600K15'], ''))

        code, luns, _ = self.vnx.get_luns('P1SAS600K15')
        self.assertEqual(code, 0)
        self.assertEqual(luns[:3], ['198', '479', '620'])
        self.assertEqual(luns[-1], '1042')

        out = self.vnx.get_luns('No Such Pool')
        self.assertEqual(out.code, 1)
        self.assertIn('does not exist', out.error)
        self.assertEqual(self.commands()[-1][-1], 'No Such Pool')

        self.assertIn('LOGICAL UNIT NUMBER 923', self.vnx.show_lun(923)[1])

    def test_host_by_wwn(self):
        self.assertIn('MYSERVER02', self.vnx.port_list_all()[1])
        self.assertEqual(self.vnx.get_hostname('c0507605:17aa002c'),
                         (0, 'MYSERVER01', ''))
        self.assertEqual(self.vnx.get_stggroup('C0:50:76:05:17:AA:00:2C'),
                         (0, 'SG_MYSERVER01', ''))
        self.assertEqual(self.vnx.get_hostname('C0:50:76:05:17:AA:00:2E'),
                         (0, 'MYSERVER02', ''))
        self.assertEqual(self.vnx.get_stggroup('C0:50:76:05:17:AA:00:2E'),
                         (0, 'SG_MYSERVER02', ''))
        self.assertEqual(self.vnx.get_hostname('C0:50:76:05:17:AA:00:FF'),
                         (1, '', 'WWN C0:50:76:05:17:AA:00:FF not found.'))
        self.assertEqual(self.vnx.get_stggroup('C0:50:76:05:17:AA:00:FF'),
                         (1, '', 'WWN C0:50:76:05:17:AA:00:FF not found.'))

    def test_storage_groups(self):
        self.assertIn('HBA/SP Pairs',
                      self.vnx.show_stggroup('SG_MYSERVER01')[1])
        self.assertEqual(self.vnx.get_hlu_stggroup('SG_MYSERVER01'),
                         (0, ['0', '1', '2', '3', '4', '5', '6'], ''))
        self.assertEqual(self.vnx.get_hlu_stggroup('SG_MYSERVER02'),
                         (0, [], ''))
        out = self.vnx.get_hlu_stggroup('SG_NONE')
        self.assertEqual(out.code, 1)
        self.assertIn('does not match', out.error)

    def test_the_array_refuses_a_duplicate(self):
        out = self.vnx.create_dev(None, 50, 'P1SAS600K15', 923, 'AGAIN')
        self.assertEqual(out.code, 1)
        self.assertIn('already in use', out.error)

        out = self.vnx.mapping_dev('SG_MYSERVER01', 3, 923)
        self.assertEqual(out.code, 1)
        self.assertIn('already in use', out.error)

    def test_without_a_security_file_the_array_refuses(self):
        os.environ['FAKECLI_PASSWORD'] = 'from-the-vault'
        out = self.vnx.pools()
        self.assertEqual(out.code, 1)
        self.assertIn('Security file not found', out.error)
