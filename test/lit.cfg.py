import os
import shutil
import lit.formats

config.name = "llubi"
config.test_format = lit.formats.ShTest()

config.suffixes = [".test"]
config.excludes = ["Inputs"]

config.test_source_root = os.path.dirname(__file__)
config.test_exec_root = config.test_source_root

for subst, tool in (
    ("%llubi", "llubi"),
    ("FileCheck", "FileCheck"),
    ("%alive-exec", "alive-exec"),
):
    tool_path = shutil.which(tool)
    if not tool_path:
        lit_config.fatal(f"Could not find required tool '{tool}' in PATH")
    config.substitutions.append((subst, tool_path))
