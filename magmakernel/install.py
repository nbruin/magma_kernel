import argparse
import json
import sys
from importlib.resources import files
from pathlib import Path
from tempfile import TemporaryDirectory

from jupyter_client.kernelspec import KernelSpecManager


def main():
    parser = argparse.ArgumentParser(description="Register the Magma Jupyter kernel")
    location = parser.add_mutually_exclusive_group()
    location.add_argument("--sys-prefix", action="store_true")
    location.add_argument("--prefix")
    args = parser.parse_args()
    prefix = sys.prefix if args.sys_prefix else args.prefix
    resources = files("magmakernel")
    spec_text = resources.joinpath("kernel.json").read_text(encoding="utf-8")
    spec = json.loads(spec_text)
    spec["argv"][0] = sys.executable
    with TemporaryDirectory() as directory:
        Path(directory, "kernel.json").write_text(json.dumps(spec), encoding="utf-8")
        Path(directory, "logo-svg.svg").write_bytes(resources.joinpath("logo-svg.svg").read_bytes())
        path = KernelSpecManager().install_kernel_spec(
            directory, "magmakernel", user=prefix is None, prefix=prefix
        )
    print(path)
