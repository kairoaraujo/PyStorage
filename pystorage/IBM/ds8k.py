#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#
import shlex

from pystorage import runsub


class DS8K(object):
    """Class IBM.DS8K() works with IBM DS8000 System Storage family.

    Is necessary a DSCLI installed and configured using profile files by
    storage.

    The profile files is usual stored on /opt/ibm/dscli/profile/
    The usual name is dscli.profile_[storage name]

    For more informations check:
    'http://www-01.ibm.com/support/knowledgecenter/#!/STUVMB/
    com.ibm.storage.ssic.help.doc/f2c_cliprofile_1yecd2.html'

    The default return for any command is an array:
    If command is OK:
    [return code, output]
    If command is not OK:
    [return code, error, output]
    """

    def __init__(self, dscli_bin, dscli_profile):
        """Required values:

        :param dscli_bin: Path of DSCLI binary
        :param dscli_profile: dscli.profile of storage
        """

        self.dscli_bin = dscli_bin
        self.dscli_profile = dscli_profile
        self.base_cmd = [self.dscli_bin, '-cfg', self.dscli_profile]

    def __repr__(self):
        """Representation

        :return: representation (<DS8K>).
        """

        representation = '<pystorage.IBM.DS8K>'
        return representation

    def _check_internal_rc(self, return_internal):
        lines = return_internal[1].split('\n')
        if len(lines) > 1 and "CMUC00234I" in lines[1]:
            return [3, return_internal[1]]

        else:
            return return_internal

    def _host_field(self, wwpn, column):
        host_out = self._check_internal_rc(self.lshostconnect(wwpn))

        if host_out[0] != 0:
            return host_out

        # The host is the first line under the two header lines and the
        # rule. Output in any other shape is reported, not guessed at.
        try:
            return host_out[0], host_out[1].split('\n')[3].split()[column]
        except IndexError:
            return [1, 'Unexpected lshostconnect output', host_out[1]]

    def lsextpool(self, args=''):
        """Get the available pools on DS.

        :param args: use to pass some arguments such as -l .

        :return: array as [return code, output].
        """

        lsextpool_cmd = self.base_cmd + ['lsextpool'] + shlex.split(args)
        lsextpool_out = runsub.cmd(lsextpool_cmd)

        return lsextpool_out

    def lshostconnect(self, wwpn=None):
        """Get the list of hosts.

        If used with WWPN return informations from specified WWPN host.

        :param wwpn: optional.

        :return: array as [return code, output].
        """

        if wwpn is None:
            lshostconnect_cmd = self.base_cmd + ['lshostconnect']

        else:
            lshostconnect_cmd = self.base_cmd + ['lshostconnect', '-wwpn',
                                                 str(wwpn)]

        lshostconnect_out = runsub.cmd(lshostconnect_cmd)

        return lshostconnect_out

    def get_hostname(self, wwpn=''):
        """Get the hostname from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the name.

        :return: array as [return code, output].
        """

        return self._host_field(wwpn, 0)

    def get_id(self, wwpn=''):
        """Get the hostname from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the name.

        :return: array as [return code, output].
        """

        return self._host_field(wwpn, 1)

    def get_volgrpid(self, wwpn=''):
        """Get the Volume Group ID from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the Vol Group
        ID.

        :return: array as [return code, output].
        """

        return self._host_field(wwpn, -2)

    def lsfbvol(self, args=''):
        """List all fixed block volumes in a storage.

        Arguments can be used IBM.DS8K.lsfbvol('args')

        Suggestions:

        - To get all volumes for a specificl Volume Group use:
            IBM.DS8K.lsfbvol('-volgrp VOL_GROUP_ID')

        - To get all  volumes with IDs that contain the specified logical
        subsystem ID use:
            IBM.DS8K.lsfbvol('-lss LSS_ID'

        :param args: optional parameters could be passed here

        :return: array as [return code, output].
        """

        lsfbvol_cmd = self.base_cmd + ['lsfbvol'] + shlex.split(args)
        lsfbvol_out = runsub.cmd(lsfbvol_cmd)

        return lsfbvol_out

    def mkfbvol(self, pool=None, size=None, prefix=None, vol_group=None,
                address=None):
        """Create the fbvol(s) and allocate to the Volume Group.

        :param pool: the extpool option
        :param size: the size in GB (without GB)
        :param prefix: the prefix used for LUN
        :param vol_group: the volume group to be allocated
        :param address: the address for the LUNS (LSS)

        :return: array as [return code, output].
        """

        mkfbvol_cmd = self.base_cmd + [
            'mkfbvol', '-extpool', str(pool), '-cap', str(size),
            '-name', '{0}_#h'.format(prefix), '-eam', 'rotateexts',
            '-sam', 'ese', '-volgrp', str(vol_group)]
        # Several volume addresses arrive as one string.
        mkfbvol_cmd += shlex.split(str(address))

        mkfbvol_out = runsub.cmd(mkfbvol_cmd)

        return mkfbvol_out

    def chvolgrp(self, vol_address, vol_group):
        """Add a volume in another volume group.

        :param vol_address: volume addres from the LUN
        :param vol_group: volume group ID

        :return: array as [return code, output].
        """

        chvolgrp_cmd = self.base_cmd + ['chvolgrp', '-action', 'add',
                                        '-volume', str(vol_address),
                                        str(vol_group)]

        chvolgrp_out = runsub.cmd(chvolgrp_cmd)

        return chvolgrp_out
