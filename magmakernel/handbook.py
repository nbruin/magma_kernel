"""Serve the installed HTML handbook alongside JupyterLab."""

import os
from pathlib import Path
from shutil import which

from jupyter_server.auth.decorator import authorized
from jupyter_server.base.handlers import JupyterHandler
from jupyter_server.utils import url_path_join
from tornado import web


class HandbookHandler(JupyterHandler, web.StaticFileHandler):
    @web.authenticated
    @authorized(action="read", resource="contents")
    async def get(self, path, include_body=True):
        await web.StaticFileHandler.get(self, path, include_body)

    @web.authenticated
    async def head(self, path):
        await self.get(path, include_body=False)

    def validate_absolute_path(self, root, absolute_path):
        if not Path(absolute_path).resolve().is_relative_to(Path(root).resolve()):
            raise web.HTTPError(404)
        return super().validate_absolute_path(root, absolute_path)


def _jupyter_server_extension_points():
    return [{"module": __name__}]


def _load_jupyter_server_extension(serverapp):
    configured = os.environ.get("MAGMA_HTML_DIR")
    executable = which(os.environ.get("MAGMA_EXECUTABLE", "magma"))
    if configured:
        root = Path(configured).resolve()
    elif executable:
        root = Path(executable).resolve().parent / "doc" / "html"
    else:
        return
    if not all((root / name).is_file() for name in ("index.html", "search.html")):
        return

    app = serverapp.web_app
    base = url_path_join(app.settings["base_url"], "magma-handbook/")
    app.add_handlers(".*$", [(base + "(.*)", HandbookHandler,
                             {"path": str(root), "default_filename": "index.html"})])
    # Local kernels inherit the route, including any JupyterHub base prefix.
    os.environ["MAGMA_JUPYTER_HANDBOOK_URL"] = base
