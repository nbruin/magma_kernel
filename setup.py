import json
from pathlib import Path

from setuptools import setup


extension = Path("labextension/dist")
manifest = extension / "package.json"
if not manifest.is_file():
    raise SystemExit("Build the prebuilt extension first: cd labextension && npm ci && npm run build")

metadata = json.loads(manifest.read_text(encoding="utf-8"))
entry = metadata.get("jupyterlab", {}).get("_build", {}).get("load")
if not entry or not (extension / entry).is_file():
    raise SystemExit("The prebuilt JupyterLab extension is incomplete. Rerun npm run build.")

target = Path("share/jupyter/labextensions/jupyterlab-magma")
files_by_directory = {
    Path("etc/jupyter/jupyter_server_config.d"): ["jupyter-config/magmakernel.json"],
    target: [str(manifest), "labextension/install.json"],
    Path("share/jupyter/kernels/magmakernel"): [
        "magmakernel/kernel.json",
        "magmakernel/logo-svg.svg",
    ],
}
for directory in ("static", "schemas"):
    for asset in sorted((extension / directory).rglob("*")):
        if not asset.is_file():
            continue
        destination = target / asset.parent.relative_to(extension)
        files_by_directory.setdefault(destination, []).append(str(asset))

setup(data_files=[(str(directory), files) for directory, files in files_by_directory.items()])
