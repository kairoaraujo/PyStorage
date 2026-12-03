#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#
"""Whole provisioning jobs, start to finish.

No array is reachable from a test run, so the far end is the stand-in
programs of tests/fakecli.py. Everything on this side of them is real: the
classes, the processes they start and the output they read back.
"""
import os

import pystorage
from tests.arrays import ArrayTestCase


class TestProvisioning(ArrayTestCase):

    def test_vnx_new_lun_for_a_host(self):
        os.environ['FAKECLI_PASSWORD'] = 'from-the-vault'
        vnx = pystorage.VNX(os.path.join(self.bin, 'naviseccli'),
                            '10.0.0.1', '10.0.0.2',
                            user='operator', password='from-the-vault')
        wwn = 'C0:50:76:05:17:AA:00:2C'

        pool = vnx.pool_list()[1][0]
        code, group = vnx.get_stggroup(wwn)
        self.assertEqual((code, group), (0, 'SG_MYSERVER01'))

        next_hlu = max(int(i) for i in vnx.get_hlu_stggroup(group)[1]) + 1
        next_lun = max(int(i) for i in vnx.get_luns(pool)[1]) + 1
        self.assertEqual((next_hlu, next_lun), (7, 1043))

        self.assertEqual(vnx.create_dev(lun_size=50, pool_name=pool,
                                        lu=next_lun, lun_name='DB2 LUN')[0],
                         0)
        self.assertEqual(vnx.mapping_dev(group, next_hlu, next_lun)[0], 0)

        self.assertEqual(vnx.get_hlu_stggroup(group)[1][-1], '7')
        self.assertIn('1043', vnx.get_luns(pool)[1])
        self.assertEqual(self.state()['groups'][group][-1], [7, 1043])

        # The password reached the array only while the security file was
        # written, once for each storage processor.
        with_password = [c for c in self.commands() if 'from-the-vault' in c]
        self.assertTrue(with_password)
        self.assertTrue(all('-addusersecurity' in c for c in with_password))
        self.assertEqual({c[2] for c in with_password},
                         {'10.0.0.1', '10.0.0.2'})
        created = [c for c in self.commands() if '-create' in c][0]
        self.assertEqual(created[created.index('-name') + 1], 'DB2 LUN')

    def test_vnx_wrong_password_stops_the_job(self):
        os.environ['FAKECLI_PASSWORD'] = 'from-the-vault'
        vnx = pystorage.VNX(os.path.join(self.bin, 'naviseccli'),
                            '10.0.0.1', user='operator', password='guess')

        self.assertEqual(vnx.pool_list()[0], 1)
        self.assertEqual(vnx.mapping_dev('SG_MYSERVER01', 7, 923)[0], 1)
        self.assertIsNone(self.state())

    def test_vmax_new_devices_for_a_host(self):
        vmax = pystorage.VMAX(self.bin)
        sid = [line.split()[0] for line in vmax.list()[1].split('\n')
               if line.strip().startswith('0000')][-1][-3:]

        group = vmax.get_ign(sid, '10:23:45:67:89:0A:BC:DE')[1]
        view = vmax.get_mvn(sid, group)[1]
        storage_group = vmax.get_sgn(sid, view)[1]
        pool = [line.split()[0] for line in vmax.lspools(sid)[1].split('\n')
                if 'RAID-5' in line][-1]
        self.assertEqual((sid, storage_group, pool),
                         ('108', 'SG_LNXDBSRV001', 'MYPOOLSAS02'))

        for action in ('prepare', 'commit'):
            code, output = vmax.create_dev(sid, 3, 75, 0, 'regular', pool,
                                           storage_group, action)
            self.assertEqual(code, 0)
            self.assertIn('size=81933 CYL', output)
        self.assertEqual(self.state()['symdevs'], 3)

    def test_ds8k_new_volumes_for_a_host(self):
        ds8k = pystorage.DS8K(os.path.join(self.bin, 'dscli'), self.profile)
        wwpn = '10234567890abcde'

        code, volume_group = ds8k.get_volgrpid(wwpn)
        self.assertEqual((code, volume_group), (0, 'V334'))
        pool = ds8k.lsextpool()[1].split('\n')[3].split()[0]

        code, created = ds8k.mkfbvol(pool, 50, ds8k.get_hostname(wwpn)[1],
                                     volume_group, '0100 0101')
        self.assertEqual(code, 0)
        self.assertEqual(created.count('successfully created'), 2)
        self.assertEqual(self.commands()[-1][3:], [
            'mkfbvol', '-extpool', 'P0', '-cap', '50', '-name',
            'LNXDBSRV001_TESTS_#h', '-eam', 'rotateexts', '-sam', 'ese',
            '-volgrp', 'V334', '0100', '0101'])
        self.assertEqual(ds8k.chvolgrp('0100-0101', 'V335')[0], 0)
