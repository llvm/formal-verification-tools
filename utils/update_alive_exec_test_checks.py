#!/usr/bin/env python3
"""A test case update script.

This script is a utility to update 'alive-exec' based test cases with new
FileCheck patterns.
"""

from sys import stderr
from traceback import print_exc
import argparse
import os
import subprocess
import sys


def _add_llvm_utils_to_path():
    pre_parser = argparse.ArgumentParser(add_help=False)
    pre_parser.add_argument("--llvm-utils-dir", default=None)
    known, remaining = pre_parser.parse_known_args(sys.argv[1:])
    # Strip --llvm-utils-dir from sys.argv so UpdateTestChecks doesn't record
    # a machine-specific path in UTC_ARGS.
    sys.argv[1:] = remaining

    if not known.llvm_utils_dir:
        sys.exit(
            "Error: --llvm-utils-dir is required "
            "(path to LLVM's llvm/utils directory containing UpdateTestChecks)."
        )

    if not os.path.isdir(os.path.join(known.llvm_utils_dir, "UpdateTestChecks")):
        sys.exit(
            f"Error: Could not find UpdateTestChecks in --llvm-utils-dir: "
            f"{known.llvm_utils_dir}"
        )

    if known.llvm_utils_dir not in sys.path:
        sys.path.insert(0, known.llvm_utils_dir)


_add_llvm_utils_to_path()
from UpdateTestChecks import common


IR_SEPARATOR = "----------------------------------------"


def _strip_blank_edges(lines):
    result = list(lines)
    while result and result[0].strip() == "":
        result.pop(0)
    while result and result[-1].strip() == "":
        result.pop()
    return result


def extract_execution_sections(lines):
    """Drop reprinted IR headers and return lists of execution output lines.

    Each function executed by alive-exec prints:
      ----------------------------------------
      <reprinted IR>
      Executing %<entry>
      <execution output...>

    Returns a list of non-empty sections (one per executed function). If no
    'Executing ' marker is found, returns the trimmed output as a single
    section so error/non-execution output is preserved.
    """
    sections = []
    current = None
    in_ir_header = True

    for line in lines:
        if line == IR_SEPARATOR:
            if current is not None:
                sections.append(current)
                current = None
            in_ir_header = True
            continue
        if in_ir_header:
            if line.startswith("Executing "):
                in_ir_header = False
                current = [line]
            continue
        current.append(line)

    if current is not None:
        sections.append(current)

    if not sections:
        trimmed = _strip_blank_edges(lines)
        return [trimmed] if trimmed else []

    cleaned = []
    for section in sections:
        trimmed = _strip_blank_edges(section)
        if trimmed:
            cleaned.append(trimmed)
    return cleaned


def invoke_tool(exe, cmd_args, ir, check_rc):
    abs_ir = os.path.abspath(ir)
    ir_dir = os.path.dirname(abs_ir)
    substitutions = common.getSubstitutions(abs_ir)
    cmd = exe
    if cmd_args:
        cmd += " " + common.applySubstitutions(cmd_args, substitutions)
    with open(abs_ir) as ir_file:
        stdout = subprocess.run(
            cmd,
            shell=True,
            cwd=ir_dir,
            stdin=ir_file,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            check=check_rc,
        ).stdout.decode()
    # Fix line endings to unix LF style.
    return stdout.replace("\r\n", "\n")


def update_test(ti: common.TestInfo):
    if len(ti.run_lines) == 0:
        common.warn("No RUN lines found in test: " + ti.path)
        return
    if len(ti.run_lines) > 1:
        common.warn("Multiple RUN lines found in test: " + ti.path)
        common.warn("Only the first RUN line will be processed.")

    l = ti.run_lines[0]
    if "|" not in l:
        common.warn("Skipping unparsable RUN line: " + l)
        return

    commands = [cmd.strip() for cmd in l.split("|")]
    assert len(commands) == 2
    tool_cmd = commands[-2]
    filecheck_cmd = commands[-1]
    args = tool_cmd.split()
    tool_name = args[0]
    check_rc = True
    if len(args) > 1 and args[0] == "not":
        tool_name = args[1]
        check_rc = False

    common.verify_filecheck_prefixes(filecheck_cmd)

    allowed_tools = {"alive-exec", "%alive-exec"}
    if ti.args.tool:
        allowed_tools.add(ti.args.tool)
    if tool_name not in allowed_tools:
        common.warn("Skipping non-alive-exec RUN line: " + l)
        return

    if not filecheck_cmd.startswith("FileCheck "):
        common.warn("Skipping non-FileChecked RUN line: " + l)
        return

    tool_args = tool_cmd[tool_cmd.index(tool_name) + len(tool_name) :].strip()
    prefixes = common.get_check_prefixes(filecheck_cmd)

    common.debug("Extracted alive-exec cmd:", tool_name, tool_args)
    common.debug("Extracted FileCheck prefixes:", str(prefixes))
    prefix_set = set(prefixes)
    check_prefix = prefixes[0]

    default_exe = "alive-exec" if tool_name == "%alive-exec" else tool_name
    exe = ti.args.tool_binary or default_exe
    raw_tool_output = invoke_tool(
        exe,
        tool_args,
        ti.path,
        check_rc=check_rc,
    )
    if ti.args.tool_binary:
        raw_tool_output = raw_tool_output.replace(ti.args.tool_binary, default_exe)

    output_lines = []
    common.dump_input_lines(output_lines, ti, prefix_set, ";")

    sections = extract_execution_sections(raw_tool_output.splitlines())
    if len(sections) == 0:
        common.warn("No output from alive-exec.")
    else:
        for section in sections:
            output_lines.append(f"; {check_prefix}: {section[0]}")
            for line in section[1:]:
                if line.strip() == "":
                    output_lines.append(f"; {check_prefix}-EMPTY:")
                else:
                    output_lines.append(f"; {check_prefix}-NEXT: {line}")

    common.debug("Writing %d lines to %s..." % (len(output_lines), ti.path))
    with open(ti.path, "wb") as f:
        f.writelines(["{}\n".format(line).encode("utf-8") for line in output_lines])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--alive-exec-binary",
        dest="tool_binary",
        default=None,
        help='The "alive-exec" binary to use to generate the test case',
    )
    parser.add_argument(
        "--tool",
        default=None,
        help="Treat the given tool name as an alive-exec-like tool for which check lines should be generated",
    )
    parser.add_argument(
        "--llvm-utils-dir",
        default=None,
        help="Path to LLVM's llvm/utils directory containing UpdateTestChecks",
    )
    parser.add_argument("tests", nargs="+")
    initial_args = common.parse_commandline_args(parser)

    script_name = os.path.basename(__file__)

    returncode = 0
    for ti in common.itertests(
        initial_args.tests, parser, script_name="utils/" + script_name
    ):
        try:
            update_test(ti)
        except Exception:
            stderr.write(f"Error: Failed to update test {ti.path}\n")
            print_exc()
            returncode = 1
    return returncode


if __name__ == "__main__":
    sys.exit(main())

