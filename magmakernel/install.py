import argparse
import json
import sys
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
    spec = {
        "argv": [sys.executable, "-m", "magmakernel", "-f", "{connection_file}"],
        "display_name": "Magma",
        "language": "magma",
        "interrupt_mode": "message",
    }
    with TemporaryDirectory() as directory:
        Path(directory, "kernel.json").write_text(json.dumps(spec), encoding="utf-8")
        path = KernelSpecManager().install_kernel_spec(
            directory, "magmakernel", user=prefix is None, prefix=prefix
        )
    print(path)
