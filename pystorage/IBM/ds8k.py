import re
import shlex

from pystorage import runsub
from pystorage.runsub import Result


def _table(text):
    """Read a DSCLI table into one dictionary for each row.

    DSCLI pads every column to a fixed width, and a value can hold spaces
    (the profile 'Intel - Linux RHEL'), so a value is cut out at the place
    its heading starts, not counted off as the n-th word.
    """

    lines = text.split('\n')

    for number, line in enumerate(lines):
        if number > 0 and line and set(line) == {'='}:
            header = lines[number - 1]
            names = header.split()
            starts = [found.start() for found in re.finditer(r'\S+', header)]
            ends = starts[1:] + [None]

            rows = []
            for row in lines[number + 1:]:
                if not row.strip():
                    break
                rows.append({name: row[start:end].strip() for name, start, end
                             in zip(names, starts, ends, strict=True)})
            return rows

    return []


class DS8K:
    """Class IBM.DS8K() works with IBM DS8000 System Storage family.

    Is necessary a DSCLI installed and configured using profile files by
    storage.

    The profile files is usual stored on /opt/ibm/dscli/profile/
    The usual name is dscli.profile_[storage name]

    For more informations check:
    'http://www-01.ibm.com/support/knowledgecenter/#!/STUVMB/
    com.ibm.storage.ssic.help.doc/f2c_cliprofile_1yecd2.html'

    Every command returns a pystorage.Result: (code, output, error).
    """

    def __init__(self, dscli_bin, dscli_profile) -> None:
        """Required values:

        :param dscli_bin: Path of DSCLI binary
        :param dscli_profile: dscli.profile of storage
        """

        self.dscli_bin = dscli_bin
        self.dscli_profile = dscli_profile
        self.base_cmd = [self.dscli_bin, '-cfg', self.dscli_profile]

    def __repr__(self) -> str:
        """Representation

        :return: representation (<DS8K>).
        """

        return '<pystorage.IBM.DS8K>'

    def _run(self, *args) -> Result:
        return runsub.cmd(self.base_cmd + [str(arg) for arg in args])

    def _host_field(self, wwpn, column) -> Result:
        found = self.lshostconnect(wwpn)

        if not found.ok:
            return found

        if 'CMUC00234I' in found.output:
            return Result(3, found.output,
                          f'No host connection has the WWPN {wwpn}.')

        # DSCLI can list more than one connection, so the row is chosen by
        # its WWPN and not by its place.
        for row in _table(found.output):
            if (row.get('WWPN', '').upper() == str(wwpn).upper()
                    and row.get(column)):
                return Result(0, row[column])

        return Result(1, found.output, 'Unexpected lshostconnect output')

    def lsextpool(self, args='') -> Result:
        """Get the available pools on DS.

        :param args: use to pass some arguments such as -l .

        :return: Result with the output of lsextpool.
        """

        return self._run('lsextpool', *shlex.split(args))

    def lshostconnect(self, wwpn=None) -> Result:
        """Get the list of hosts.

        If used with WWPN return informations from specified WWPN host.

        :param wwpn: optional.

        :return: Result with the output of lshostconnect.
        """

        if wwpn is None:
            return self._run('lshostconnect')

        return self._run('lshostconnect', '-wwpn', wwpn)

    def get_hostname(self, wwpn) -> Result:
        """Get the hostname from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the name.

        :return: Result with the hostname.
        """

        return self._host_field(wwpn, 'Name')

    def get_id(self, wwpn) -> Result:
        """Get the ID from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the ID.

        :return: Result with the ID.
        """

        return self._host_field(wwpn, 'ID')

    def get_volgrpid(self, wwpn) -> Result:
        """Get the Volume Group ID from host by the WWPN.

        :param wwpn: The WWPN from the host that you want to get the Vol Group
        ID.

        :return: Result with the Volume Group ID.
        """

        return self._host_field(wwpn, 'volgrpID')

    def lsfbvol(self, args='') -> Result:
        """List all fixed block volumes in a storage.

        Arguments can be used IBM.DS8K.lsfbvol('args')

        Suggestions:

        - To get all volumes for a specific Volume Group use:
            IBM.DS8K.lsfbvol('-volgrp VOL_GROUP_ID')

        - To get all  volumes with IDs that contain the specified logical
        subsystem ID use:
            IBM.DS8K.lsfbvol('-lss LSS_ID')

        :param args: optional parameters could be passed here

        :return: Result with the output of lsfbvol.
        """

        return self._run('lsfbvol', *shlex.split(args))

    def mkfbvol(self, pool, size, prefix, vol_group, address) -> Result:
        """Create the fbvol(s) and allocate to the Volume Group.

        :param pool: the extpool option
        :param size: the size in GB (without GB)
        :param prefix: the prefix used for LUN
        :param vol_group: the volume group to be allocated
        :param address: the address for the LUNS (LSS). Several addresses
                        are separated by spaces.

        :return: Result with the output of mkfbvol.
        """

        return self._run('mkfbvol', '-extpool', pool, '-cap', size,
                         '-name', f'{prefix}_#h', '-eam',
                         'rotateexts', '-sam', 'ese', '-volgrp', vol_group,
                         *shlex.split(str(address)))

    def chvolgrp(self, vol_address, vol_group) -> Result:
        """Add a volume in another volume group.

        :param vol_address: volume addres from the LUN
        :param vol_group: volume group ID

        :return: Result with the output of chvolgrp.
        """

        return self._run('chvolgrp', '-action', 'add', '-volume',
                         vol_address, vol_group)
