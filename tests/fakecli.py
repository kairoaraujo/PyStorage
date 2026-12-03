"""Stand-ins for DSCLI, SYMCLI and NAVISECCLI.

No array is available to the tests, so these programs answer the commands
PyStorage sends with the sample output of the README, refuse what the real
programs would refuse, and remember what was created. The directory named by
FAKECLI_STATE holds that memory and a log of every command line received.
"""
import json
import os
import re
import sys

FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                        'fixtures')
STATE_DIR = os.environ['FAKECLI_STATE']
STATE_FILE = os.path.join(STATE_DIR, 'state.json')

KNOWN_WWPN = '10234567890ABCDE'
DSCLI_HEADER = ('Date/Time: January 21, 2016 10:36:55 AM BRST IBM DSCLI '
                'Version: 7.7.5.61 DS: IBM.2107-82BWXYZ\n')


def fixture(name):
    with open(os.path.join(FIXTURES, name + '.txt')) as sample:
        return sample.read()


def load():
    if os.path.exists(STATE_FILE):
        with open(STATE_FILE) as saved:
            return json.load(saved)
    return {
        'security': [],
        'symdevs': 0,
        'pools': {'P1SAS600K15': [806, 677, 198, 896, 479, 768, 620, 708,
                                  923, 920, 925, 922, 1040, 1041, 1042]},
        'groups': {
            'SG_MYSERVER01': [[0, 923], [1, 920], [2, 925], [3, 922],
                              [4, 1040], [5, 1041], [6, 1042]],
            'SG_MYSERVER02': [],
        },
    }


def save(state):
    with open(STATE_FILE, 'w') as saved:
        json.dump(state, saved)


def fail(message, code=1):
    sys.stderr.write(message + '\n')
    sys.exit(code)


def option(args, name):
    return args[args.index(name) + 1] if name in args else None


def dscli(args, state):
    if args[:1] != ['-cfg'] or not os.path.exists(args[1]):
        fail('CMUN00019E dscli: The profile could not be read.', 2)
    command, rest = args[2], args[3:]

    if command == 'lsextpool':
        sys.stdout.write(fixture('lsextpool'))
    elif command == 'lshostconnect':
        wwpn = option(rest, '-wwpn')
        if wwpn is None or wwpn.upper() == KNOWN_WWPN:
            sys.stdout.write(fixture('lshostconnect'))
        else:
            sys.stdout.write(DSCLI_HEADER + 'CMUC00234I lshostconnect: No '
                             'Host Connect found.\n')
    elif command == 'lsfbvol':
        sys.stdout.write(fixture('lsfbvol'))
    elif command == 'mkfbvol':
        addresses = rest[rest.index('-volgrp') + 2:]
        if not addresses or not option(rest, '-name').endswith('_#h'):
            fail('CMUN02282E mkfbvol: a volume ID is required.', 2)
        sys.stdout.write(DSCLI_HEADER)
        for address in addresses:
            print('CMUC00025I mkfbvol: FB volume {0} successfully '
                  'created.'.format(address))
    elif command == 'chvolgrp':
        print(DSCLI_HEADER + 'CMUC00031I chvolgrp: Volume group {0} '
              'successfully modified.'.format(rest[-1]))
    else:
        fail('CMUN00002E dscli: Unknown command.', 2)


def symmetrix(args):
    sid = option(args, '-sid')
    if not '000000000108'.endswith(sid):
        fail('The specified Symmetrix array was not found.')


def symcfg(args, state):
    if args == ['list']:
        sys.stdout.write(fixture('symcfg_list'))
        return
    symmetrix(args)
    sys.stdout.write(fixture('symcfg_pools'))
    print('\nLegend:\n  (P)ool Type:\n    S = Snap, T = Thin')


def symaccess(args, state):
    symmetrix(args)
    if '-wwn' in args:
        if option(args, '-wwn').replace(':', '').upper() != KNOWN_WWPN:
            fail('The specified initiator was not found.')
        sys.stdout.write(fixture('symaccess_ign'))
    elif args[-2] == 'show' and args[-1] == 'IG_LNXDBSRV001':
        sys.stdout.write(fixture('symaccess_init'))
    elif args[-3:-1] == ['show', 'view'] and args[-1] == 'MV_LNXDBSRV001':
        sys.stdout.write(fixture('symaccess_view'))
    else:
        fail('The specified group or view was not found.')


def symconfigure(args, state):
    symmetrix(args)
    text, action = option(args, '-cmd'), args[-3]
    statement = re.match(
        r'^create dev count=(\d+), size=\d+ CYL, emulation=FBA ?, '
        r'config=TDEV ?, (meta_member_size=\d+ CYL, meta_config=striped, )?'
        r'binding to pool=[\w.-]+, sg=[\w.-]+ ;$', text)
    if statement is None or args[-2:] != ['-v', '-nop']:
        fail('A syntax error was found in the command file.')
    print('Processing symmetrix 000000000108\n{\n  ' + text + '\n}')
    if action == 'commit':
        state['symdevs'] += int(statement.group(1))
        print('Local:  COMMIT...............Done.')
    else:
        print('Local:  PREPARE..............Done.')


def naviseccli(args, state):
    address, command, rest = args[1], args[2], args[3:]

    if address == os.environ.get('FAKECLI_DOWN'):
        fail('Could not connect to the specified host.')

    if command == '-addusersecurity':
        if option(rest, '-password') != os.environ.get('FAKECLI_PASSWORD'):
            fail('Invalid username, password and/or scope.')
        state['security'].append(address)
        return
    if 'FAKECLI_PASSWORD' in os.environ and \
            address not in state['security']:
        fail('Security file not found. Already removed or check -secfilepath '
             'option.')

    if command == 'storagepool':
        sys.stdout.write(fixture('storagepool_list'))
        name = option(rest, '-name')
        if name is not None and name not in state['pools']:
            fail('The specified storage pool does not exist.')
        if name is not None:
            print('LUNs:  ' + ', '.join(str(i) for i in state['pools'][name]))
    elif command == 'port':
        sys.stdout.write(fixture('port_list'))
    elif command == 'lun' and rest[0] == '-list':
        sys.stdout.write(fixture('lun_list').replace(
            'NUMBER 3', 'NUMBER ' + option(rest, '-l')))
    elif command == 'lun' and rest[0] == '-create':
        pool, lun = option(rest, '-poolName'), int(option(rest, '-l'))
        if pool not in state['pools']:
            fail('The specified storage pool does not exist.')
        if any(lun in luns for luns in state['pools'].values()):
            fail('LUN number is already in use.')
        state['pools'][pool].append(lun)
    elif command == 'storagegroup' and rest[0] == '-list':
        pairs = state['groups'].get(option(rest, '-gname'))
        if pairs is None:
            fail('The group name or UID does not match any storage groups.')
        head = fixture('storagegroup_list').split('  HLU Number')[0]
        print(head.replace('SG_SERVER_DB2', option(rest, '-gname')) +
              '  HLU Number     ALU Number\n  ----------     ----------')
        for hlu, alu in pairs:
            print('    {0}               {1}'.format(hlu, alu))
        print('Shareable:             YES')
    elif command == 'storagegroup' and rest[0] == '-addhlu':
        pairs = state['groups'].get(option(rest, '-gname'))
        hlu, alu = int(option(rest, '-hlu')), int(option(rest, '-alu'))
        if pairs is None:
            fail('The group name or UID does not match any storage groups.')
        if any(hlu == used for used, _ in pairs):
            fail('Requested Host LUN number already in use.')
        if not any(alu in luns for luns in state['pools'].values()):
            fail('The specified LUN does not exist.')
        pairs.append([hlu, alu])
    else:
        fail('Invalid command line parameters.')


def main(name):
    with open(os.path.join(STATE_DIR, 'commands.log'), 'a') as log:
        log.write(json.dumps([name] + sys.argv[1:]) + '\n')

    state = load()
    {'dscli': dscli, 'symcfg': symcfg, 'symaccess': symaccess,
     'symconfigure': symconfigure, 'naviseccli': naviseccli}[name](
         sys.argv[1:], state)
    save(state)

