import subprocess
from collections.abc import Sequence
from typing import Any, NamedTuple

# A vendor CLI waits forever on an array it cannot reach. Raise this before
# a change that is expected to run longer.
TIMEOUT = 600


class Result(NamedTuple):
    """What a command or a lookup came back with.

    The shape is the same whether it worked or not, so ``output`` is never
    an error message.

    :param code: 0 when it worked. Otherwise the return code of the vendor
                 program, or 1 when PyStorage refused or could not read
                 the answer.
    :param output: what was asked for: the text the program printed, or the
                   name or list a get_* method read from it.
    :param error: why it failed.
    """

    code: int
    output: Any = ''
    error: str = ''

    @property
    def ok(self) -> bool:
        return self.code == 0


def cmd(command_line: Sequence[str]) -> Result:
    """Execute the command using subprocess.

    The command is never given to a shell, so an argument is passed to the
    program exactly as it is, whatever characters it holds.

    :param command_line: the command as a list of arguments.
    :return: Result with the return code, the output and the error output.
    """

    try:
        # Running the vendor program the caller names is this module's job;
        # it gets an argument list and no shell.
        c = subprocess.run(command_line,  # noqa: S603
                           text=True,
                           capture_output=True,
                           timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        return Result(
            124, '',
            f'No answer after {TIMEOUT} seconds: {command_line[0]}')

    return Result(c.returncode, c.stdout, c.stderr)
