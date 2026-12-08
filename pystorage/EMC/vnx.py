import re

from pystorage import runsub
from pystorage.runsub import Result


class VNX:
    """Class EMC.VNX() works with EMC VNX

    Every command returns a pystorage.Result: (code, output, error).

    A command that only reads is asked of the second storage processor when
    the first one fails. A command that changes the array is sent once: a
    change that failed part of the way must not be sent again.
    """

    def __init__(self, naviseccli_path, fst_address, sec_address='',
                 user=None, password=None, scope='0') -> None:
        """:param naviseccli_path: Path installation of NAVISECCLI
        :param fst_address: address of the first storage processor
        :param sec_address: address of the second storage processor
        :param user: user to store in the NAVISECCLI security file. Leave
                     it out when the security file already exists.
        :param password: password of the user. NAVISECCLI takes it as an
                         argument, so it is visible in the process list
                         while the security file is written.
        :param scope: scope of the user (0 global, 1 local, 2 LDAP)
        """

        self.naviseccli_path = naviseccli_path
        self.fst_address = fst_address
        self.sec_address = sec_address
        self.user = user
        self.password = password
        self.scope = scope
        self._secured = set()

    def __repr__(self) -> str:
        """:return: representation (<VNX>)."""

        return '<pystorage.EMC.VNX>'

    def _init_vnx(self, address) -> Result:
        """Write the security file entry of one storage processor.

        Without credentials the security file the operator already created
        is used as it is. The entry is written once for each address, and a
        refusal is returned so the command it was needed for does not run.
        """

        if (self.user is None or self.password is None
                or address in self._secured):
            return Result(0)

        secured = runsub.cmd([self.naviseccli_path, '-h', address,
                              '-addusersecurity', '-user', self.user,
                              '-password', self.password,
                              '-scope', str(self.scope)])
        if secured.ok:
            self._secured.add(address)

        return secured

    def _run(self, *args, address=None, reads=False) -> Result:
        addresses = [address or self.fst_address]
        if reads and self.sec_address:
            addresses.append(self.sec_address)

        for address in addresses:
            out = self._init_vnx(address)
            if out.ok:
                out = runsub.cmd([self.naviseccli_path, '-h', address] +
                                 [str(arg) for arg in args])
            if out.ok:
                break

        return out

    def _validate_wwn(self, wwn) -> Result:
        """Validate and format the WWN.

        :param wwn: the wwn information

        :return: Result with the WWN as XX:XX:XX:XX:XX:XX:XX:XX
        """

        wwn = str(wwn).replace(':', '').upper()

        if not re.match(r'^[0-9A-F]{16}$', wwn):
            return Result(1, '', f'Invalid WWN: {wwn}')

        return Result(0, ':'.join(wwn[i:i + 2] for i in range(0, 16, 2)))

    def _host_field(self, wwn, label) -> Result:
        check_wwn = self._validate_wwn(wwn)
        if not check_wwn.ok:
            return check_wwn
        wwn = check_wwn.output

        port_list_out = self.port_list_all()
        if not port_list_out.ok:
            return port_list_out

        blocks = port_list_out.output.split('Information about each HBA:')
        for block in blocks[1:]:
            fields = {}
            for line in block.split('\n'):
                name, _, value = line.partition(':')
                # Each port of the HBA repeats the label; the first is kept.
                fields.setdefault(name.strip(), value.strip())

            # The UID is the node name followed by the port name, eight
            # bytes each. A WWN has to be one of the two, whole: found
            # anywhere in the line it could be the end of one and the start
            # of the other, on another host.
            uid = fields.get('HBA UID', '')
            if wwn in (uid[:23], uid[24:]) and fields.get(label):
                return Result(0, fields[label])

        return Result(1, '', f'WWN {wwn} not found.')

    def pools(self) -> Result:
        """List all storage pools from VNX

        :return: Result with the output of storagepool -list
        """

        return self._run('storagepool', '-list', reads=True)

    def pool_list(self) -> Result:
        """List the pool list names in one array.

        :return: Result with the list of pool names
        """

        pools_out = self.pools()

        if not pools_out.ok:
            return pools_out

        return Result(0, [line.split(':', 1)[1].strip()
                          for line in pools_out.output.split('\n')
                          if line.startswith('Pool Name:')])

    def port_list_all(self) -> Result:
        """List all port (servers/hosts) from VNX configured.

        :return: Result with the output of port -list
        """

        return self._run('port', '-list', reads=True)

    def get_luns(self, pool_name) -> Result:
        """Get all LUNs IDs used by pool sorted.

        :param pool_name: the pool name see pool_list()
        :return: Result with the sorted list of LUN IDs
        """

        list_luns_out = self._run('storagepool', '-list', '-name', pool_name,
                                  reads=True)

        if not list_luns_out.ok:
            return list_luns_out

        luns_ids = [
            lun_id.strip()
            for line in list_luns_out.output.split('\n')
            if line.startswith('LUNs:')
            for lun_id in line.removeprefix('LUNs:').split(',')
            if lun_id.strip().isdigit()]

        if not luns_ids:
            return Result(
                1, list_luns_out.output,
                f"No LUNs found in Storage Pool '{pool_name}'")

        return Result(0, sorted(luns_ids, key=int))

    def show_lun(self, lun_id) -> Result:
        """Get information about specific LUN ID.

        :param lun_id: LUN ID (string)
        :return: Result with the output of lun -list
        """

        return self._run('lun', '-list', '-l', lun_id, reads=True)

    def get_hostname(self, wwn) -> Result:
        """Get the Hostname on storage by host WWN address.

        :param wwn: WWN Address
        :return: Result with the hostname
        """

        return self._host_field(wwn, 'Server Name')

    def get_stggroup(self, wwn) -> Result:
        """Get the Storage Group Name on storage used by host WWN address.

        :param wwn: WWN address
        :return: Result with the Storage Group Name
        """

        return self._host_field(wwn, 'StorageGroup Name')

    def show_stggroup(self, stggroup_name) -> Result:
        """Get all informations about the specific storage group name.

        :param stggroup_name: Storage Group Name
        :return: Result with the output of storagegroup -list
        """

        return self._run('storagegroup', '-list', '-gname', stggroup_name,
                         reads=True)

    def get_hlu_stggroup(self, stggroup_name) -> Result:
        """Get all the HLU IDs in use on the Storage Group Name

        :param stggroup_name: Storage Group Name
        :return: Result with the list of HLU IDs. The list is empty when
                 the group has no LUN.
        """

        show_stggroup = self.show_stggroup(stggroup_name)

        if not show_stggroup.ok:
            return show_stggroup

        # The pairs are the lines of two numbers under the table heading;
        # the table ends at the first line that is anything else.
        hlu_list = []
        in_table = False
        for line in show_stggroup.output.split('\n'):
            if re.match(r'^\s*HLU Number\s+ALU Number\s*$', line):
                in_table = True
            elif in_table and re.match(r'^\s*\d+\s+\d+\s*$', line):
                hlu_list.append(line.split()[0])
            elif in_table and not re.match(r'^[\s-]*$', line):
                break

        return Result(0, hlu_list)

    def create_dev(self, address, lun_size, pool_name, lu, lun_name,
                   lun_type="NonThin") -> Result:
        """Create LUN on specific pool

        :param address: address of storage. None is the first address.
        :param lun_size:  size of lun in GB (ex: 50)
        :param pool_name: pool name
        :param lu: LUN ID on pool
        :param lun_name: Name of LUN
        :param lun_type: Type of LUN (Default: NonThin)
        :return: Result with the output of lun -create
        """

        return self._run('lun', '-create', '-type', lun_type,
                         '-capacity', lun_size, '-sq', 'gb',
                         '-poolName', pool_name, '-aa', '1',
                         '-l', lu, '-name', lun_name, address=address)

    def mapping_dev(self, stggroup, hlu, alu) -> Result:
        """Add (Mapping) of LUN to Storage Group Name

        :param stggroup: Storage Group Name
        :param hlu: HLU to be used on Storage Group Name
        :param alu: LUN ID (lu)
        :return: Result with the output of storagegroup -addhlu
        """

        return self._run('storagegroup', '-addhlu', '-gname', stggroup,
                         '-hlu', hlu, '-alu', alu)
