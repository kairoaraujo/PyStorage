import re
import shlex

from pystorage import calc
from pystorage import runsub
from pystorage.runsub import Result


class VMAX:
    """Class EMC.VMAX() works with EMC VMAX Storage 1 and 2.

    Is necessary a SYMCLI installed and working well with your environment.
    For more information consult the EMC documentation.

    Every command returns a pystorage.Result: (code, output, error).
    """

    def __init__(self, symcli_path):
        """:param symcli_path: Path installation of SYMCLI"""

        self.symcli_path = symcli_path

    def __repr__(self):
        """:return: representation (<VMAX>)."""

        return '<pystorage.EMC.VMAX>'

    def _run(self, program, *args):
        return runsub.cmd(['{0}/{1}'.format(self.symcli_path, program)] +
                          [str(arg) for arg in args])

    def list(self):
        """Get informations about all available Storages

        :return: Result with the list of storages
        """

        return self._run('symcfg', 'list')

    def lspools(self, sid, args=''):
        """List all available pools on VMAX.

        :param sid: Identification of VMAX (SID)
        :param args: is optional. You can use parameters such as -thin

        :return: Result with the pools without legend.
        """

        lspools_out = self._run('symcfg', '-sid', sid, 'list', '-pool',
                                *shlex.split(args))

        if not lspools_out.ok:
            return lspools_out

        return Result(0, lspools_out.output.split('Legend:')[0],
                      lspools_out.error)

    def ign(self, sid, wwn):
        """Get Initial Group Name (IGN) full output by the WWN.

        :param sid: Identification of VMAX (SID).
        :param wwn: wwn client.

        :return: Result with the full output of IGN.
        """

        return self._run('symaccess', '-sid', sid, '-type', 'init', 'list',
                         '-wwn', wwn)

    def get_ign(self, sid, wwn):
        """Get the Initiator Group Name by the WWN.

        :param sid: Identification of VMAX (SID).
        :param wwn: wwn client.

        :return: Result with only the Initiator Group Name.
        """

        ign_out = self.ign(sid, wwn)

        if not ign_out.ok:
            return ign_out

        # The name is the first line under the rule of its own heading.
        name = re.search(r'^Initiator Group Name\s*\n-+\s*\n\s*(\S+)',
                         ign_out.output, re.MULTILINE)
        if name is None:
            return Result(1, ign_out.output, 'Unexpected symaccess output')

        return Result(0, name.group(1))

    def mvn(self, sid, ign):
        """Get the Mask View Names informations by the Initiator Group Name.

        :param sid: Identification of VMAX (SID).
        :param ign: Initiator Group Name. check get_ign() or ign().

        :return: Result with the full Mask View Name informations.
        """

        return self._run('symaccess', '-sid', sid, '-type', 'init', 'show',
                         ign)

    def get_mvn(self, sid, ign):
        """Get the Mask View Names by Initiator Group Name.

        :param sid: Identification of VMAX (SID).
        :param ign: Initiator Group Name. check ign() or get_ign().

        :return: Result with the list of Mask View Names. The list is empty
                 when the group is in no view.
        """

        mvn_out = self.mvn(sid, ign)

        if not mvn_out.ok:
            return mvn_out

        views = re.search(r'Masking View Names\s*\{([^}]*)\}', mvn_out.output)
        if views is None:
            return Result(1, mvn_out.output, 'Unexpected symaccess output')

        names = [line.split()[0] for line in views.group(1).split('\n')
                 if line.strip()]

        # SYMCLI writes None in an empty list.
        return Result(0, [name for name in names if name != 'None'])

    def sgn(self, sid, mvn):
        """Get the Storage Group Name by the Mask View Name.

        :param sid: Identification of VMAX (SID).
        :param mvn: Mask View Name check mvn() or get_mvn().

        :return: Result with the full output of the view.
        """

        return self._run('symaccess', '-sid', sid, 'show', 'view', mvn)

    def get_sgn(self, sid, mvn):
        """Get the Storage Group Name by the Mask View Name.

        :param sid: Identification of VMAX (SID).
        :param mvn: Mask View Name check sgn() or get_sgn().

        :return: Result with only the Storage Group Name.
        """

        sgn_out = self.sgn(sid, mvn)

        if not sgn_out.ok:
            return sgn_out

        name = re.search(r'^Storage Group Name\s*:\s*(\S+)', sgn_out.output,
                         re.MULTILINE)
        if name is None:
            return Result(1, sgn_out.output, 'Unexpected symaccess output')

        return Result(0, name.group(1))

    def create_dev(self, sid, count, lun_size, member_size, lun_type, pool,
                   sgn, action='prepare'):
        """Create device(s) for Storage Group Name.

        :param sid: Identification of VMAX (SID)
        :param count: number of devices
        :param lun_size: the size of LUN (GB) Ex: 100
        :param member_size: Member size (only for lun_type=meta)
        :param lun_type: meta or regular
        :param pool: the pool for allocation (use lspools() to check)
        :param sgn: Storage Group Name
        :param action: strings 'prepare'(default) or 'commit'

        :return: Result with the output of allocation
        """

        if (action != 'prepare') and (action != 'commit'):
            return Result(
                1, '', 'The parameter action need to be prepare or commit.')

        # The pool and the storage group are written into the symconfigure
        # command text, where a ; or a , would start another statement or
        # clause.
        for name in (pool, sgn):
            if not re.match(r'^[\w.-]+$', str(name)):
                return Result(1, '',
                              'The name {0!r} is not valid.'.format(name))

        # convert size GB to CYL
        lun_size = calc.gb2cyl(int(lun_size))
        member_size = calc.gb2cyl(int(member_size))
        count = int(count)

        if lun_type == 'meta':
            create_dev_text = 'create dev count={0}, size={1} CYL, ' \
                              'emulation=FBA, config=TDEV, ' \
                              'meta_member_size={2} CYL, ' \
                              'meta_config=striped, binding to pool={3}, ' \
                              'sg={4} ;'.format(count, lun_size, member_size,
                                                pool, sgn)

        elif lun_type == 'regular':
            create_dev_text = 'create dev count={0}, size={1} CYL, ' \
                              'emulation=FBA , config=TDEV , ' \
                              'binding to pool={2}, sg={3} ;'.format(
                                  count, lun_size, pool, sgn)

        else:
            return Result(
                1, '', 'argument dev_type is not valid. use: meta or regular')

        return self._run('symconfigure', '-sid', sid, '-cmd',
                         create_dev_text, action, '-v', '-nop')
