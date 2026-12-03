#!/usr/bin/env python
# -*- coding: utf-8 -*-
#
#
import shlex
import subprocess

# A vendor CLI waits forever on an array it cannot reach. Raise this before
# a change that is expected to run longer.
TIMEOUT = 600


def cmd(command_line):
    """Execute the command using subprocess.

    The command is never given to a shell, so an argument is passed to the
    program exactly as it is, whatever characters it holds.

    :param command_line: the command as a list of arguments. A string is
                         split into arguments with shell quoting rules.
    :return: return code and the output of command or error
             if return code is different of 0 (error) the return is, return
             code, error output and output.
    """

    if isinstance(command_line, str):
        command_line = shlex.split(command_line)

    try:
        # Running the vendor program the caller names is this module's job;
        # it gets an argument list and no shell.
        c = subprocess.run(command_line,  # noqa: S603
                           universal_newlines=True,
                           stdout=subprocess.PIPE,
                           stderr=subprocess.PIPE,
                           timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return 124, 'No answer after {0} seconds: {1}'.format(
            TIMEOUT, command_line[0]), ''

    if c.returncode == 0:
        return c.returncode, c.stdout
    else:
        return c.returncode, c.stderr, c.stdout
