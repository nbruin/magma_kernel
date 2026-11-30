# Magma kernel for Jupyter

This kernel runs a persistent Magma computer algebra session in Jupyter.
It requires a working Magma installation and a Unix PTY. It has been
tested on Linux with Magma V2.30-1 and ipykernel 7.4.0.

## Install

Install the wheel in the Python environment that runs JupyterLab 4.

```sh
python -m pip install ./magmakernel-0.1.0-py3-none-any.whl
```

Restart JupyterLab and select **Magma**. The wheel installs both the kernelspec
and the prebuilt highlighting extension. Set `MAGMA_EXECUTABLE` in the server
environment if Magma is installed outside its executable search path.

For a kernel running in a separate Python environment, install the wheel in
both environments. From the kernel environment, run
`magmakernel-install --prefix /path/to/jupyterlab/env`. This replaces the
server environment's bundled spec with one that points at the kernel
environment's interpreter. Run it again after upgrading the wheel in the
server environment. The kernelspec identifier is `magmakernel`.

## Notebook behavior

- Cells run through temporary files in the same Magma session. Assignments
  persist across cells. The kernel appends a semicolon when the last
  non-whitespace character is something else. Write the semicolon explicitly
  before a trailing comment.
- Output streams while Magma runs. Recognized runtime and syntax diagnostics
  produce a structured Jupyter error and allow the client to stop queued
  execution.
- Tab completion uses Magma's completion intrinsic. Use `?Factorization`
  in a cell or request inspection at the cursor for a handbook search link.
- Jupyter's interrupt command interrupts the active Magma computation.
  If the process exits or fails to respond to an interrupt, the kernel reports
  the loss of session state and starts a fresh Magma process on the next cell.

Magma writes diagnostics and ordinary output to the same stream. Error
detection matches diagnostic prefixes at the start of lines. User output
with those prefixes can be treated as an error, and diagnostics with other
formats may be missed. Frontend stdin, `user_expressions`, and the Jupyter
debugger are unsupported. Multiline completeness requests return `unknown`.

## Syntax highlighting in JupyterLab

The prebuilt extension highlights Magma notebook cells and `.magma` files.
For a `.m` file, click the current language in the editor status bar and
choose **Magma**. JupyterLab also associates `.m` with other languages.

The editor distinguishes tuple brackets, generator declarations, and
constructor brackets. It also highlights constructor separators, map arrows,
and word comparisons such as `lt` and `gt`.

## Build the wheel

From the checkout, with Node.js, npm and `jupyter-builder` available:

```sh
(cd labextension && npm ci && npm test && npm run build)
python -m pip wheel --no-deps --wheel-dir dist .
```

The wheel in `dist/` contains the Python kernel, kernelspec, and all prebuilt
frontend assets. The target JupyterLab environment does not need Node.js.

## GitHub Actions builds and releases

Each branch push runs [the wheel workflow](.github/workflows/release-wheel.yml).
It tests and builds the frontend, packages the wheel, and verifies installation
in a fresh JupyterLab environment. On a successful run, download the
`magmakernel-wheel` artifact from the Actions run and unzip it before
installing the wheel.

A version tag matching `pyproject.toml`, such as `v0.1.0`, runs those same
checks and attaches the wheel to a GitHub Release. The hosted smoke test
checks discovery and launch configuration. The Magma integration tests below
require a machine with Magma installed.

## Integration tests

With the kernel registered and Magma available, run this from the checkout.

```sh
python -m unittest discover -s tests -v
```
