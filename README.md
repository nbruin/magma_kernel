# Magma kernel for Jupyter

This kernel runs a persistent Magma computer algebra session in Jupyter.
It requires a working Magma installation and a Unix PTY. It has been
tested on Linux with Magma V2.30-1 and ipykernel 7.4.0.

## Install

In the Python environment you want to use for the kernel, run the following
from this checkout.

```sh
python -m pip install .
magmakernel-install --sys-prefix
```

Start JupyterLab from that environment and select **Magma**. For a Jupyter
server in a different environment, run `magmakernel-install` without
`--sys-prefix` to register the kernel for your user. The installer records
the interpreter where the package was installed. The kernelspec identifier
is `magmakernel`. Set `MAGMA_EXECUTABLE` in the server environment if Magma
is installed outside its executable search path.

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

To build and install the extension for your user, run the following from
the checkout with Node.js, npm and `jupyter-builder` available.

```sh
cd labextension
npm ci
npm test
npm run build
extension_dir="$(jupyter --data-dir)/labextensions/jupyterlab-magma"
mkdir -p "$extension_dir"
cp -R dist/. "$extension_dir/"
```

Restart JupyterLab and refresh the browser. Reinstall the Python kernel and
restart its session if upgrading from a version that advertised plain text.
The editor distinguishes tuple brackets, generator declarations, and
constructor brackets. It also highlights constructor separators, map arrows,
and word comparisons such as `lt` and `gt`.

## Integration tests

With the kernel registered and Magma available, run this from the checkout.

```sh
python -m unittest discover -s tests -v
```
