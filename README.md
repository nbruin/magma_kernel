# Magma kernel for Jupyter

This kernel runs a persistent Magma computer algebra session in Jupyter.
It requires a working Magma installation and a Unix PTY. It has been
tested on Linux with Magma V2.30-1 and ipykernel 7.4.0.

This kernel is a complete rewrite that incorporates improvements from
[Costa's Magma kernel](https://github.com/edgarcosta/magma_kernel).

- Tab completion uses Magma's built-in completion.
- Help via `?` or via `Shift-Tab` uses the local
  Magma handbook when available.
- JupyterLab opens local help in a pane beside the notebook.
- A custom CodeMirror mode highlights Magma syntax.
- Magma's debugging facilities are supported.

## Install

Use Python 3.11 or newer. Install the wheel in the environment that runs
JupyterLab 4 or Notebook 7.

To install from GitHub, copy the URL of the `.whl` file for your chosen
release. [GitHub releases](https://github.com/nbruin/magma_kernel/releases)

```sh
python -m pip install '<wheel-url>'
```

For example, this command installs v1.0.0.

```sh
python -m pip install 'https://github.com/nbruin/magma_kernel/releases/download/v1.0.0/magmakernel-1.0.0-py3-none-any.whl'
```

With the GitHub CLI, you can download the latest wheel and install the
downloaded file.

```sh
gh release download --repo nbruin/magma_kernel --pattern 'magmakernel-*-py3-none-any.whl'
python -m pip install '<downloaded-wheel-filename>'
```

Restart Jupyter and select **Magma**. The wheel installs both the kernelspec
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
- Cell sources are cached to help tracebacks in error reporting.
- Output streams while Magma runs. Recognized runtime and syntax diagnostics
  produce a structured Jupyter error and allow the client to stop queued
  execution.
- Tab completion uses Magma's completion intrinsic.
- Jupyter's interrupt command interrupts the active Magma computation.
  If the process exits or fails to respond to an interrupt, the kernel reports
  the loss of session state and starts a fresh Magma process on the next cell.
- Magma's debug loop is recognized and supported. It allows inspection of stack
  frames and local variables when an error has occurred.

## Magma help

Run `?Factorization` in a Magma cell to search the handbook. For help without
executing the cell, put the cursor on an intrinsic name and press **Shift-Tab**.
The tooltip offers a link to the handbook search results.

| Frontend | With a local handbook |
| --- | --- |
| JupyterLab | A `?name` cell opens or updates the handbook pane beside the notebook. Clicking the Shift-Tab link opens the same pane. Use **Back** in the pane toolbar to return to the previous handbook page or search results. Links outside the local handbook open in a browser tab. |
| Jupyter Notebook | Click the link in the cell output or Shift-Tab tooltip to open the handbook in a browser tab. |

A bare `?` opens the local handbook home page in JupyterLab and gives a link
to it in Jupyter Notebook. In an active Magma notebook in JupyterLab,
**Help → Magma Handbook** opens the same local pane. If the server cannot find
a local handbook, both frontends provide clickable links to the public Magma
handbook in a browser tab.

### Local handbook discovery

The wheel enables a Jupyter Server extension that serves the installed HTML
handbook at `/magma-handbook/` under Jupyter's base URL, on the same server and
port as the notebook. It uses Jupyter's authentication.

Set `MAGMA_HTML_DIR` in the **Jupyter server's environment** to specify the
HTML directory. Otherwise, the extension finds `MAGMA_EXECUTABLE` (default
`magma`), resolves symlinks, and looks for `doc/html` beside that executable.
The directory must contain both `index.html` and `search.html`. Restart
Jupyter after changing the directory setting.

## Magma debugger

Run `SetDebugOnError(true);` in the Magma session before running the code
you want to debug. If Magma stops on an error, Jupyter normally shows a
`debug>` input prompt under the failing cell.

In JupyterLab, the **Magma Debugger** tab in the right sidebar can inspect
the stopped session. The tab is visible by default. Turn it off under
**Settings → Settings Editor → Magma → Show debugger sidebar**.
Turning the setting off sends any active stop back to the text prompt if
the client supports stdin.

The debugger starts in **Text prompt** mode. Select a Magma notebook or
console and click **Switch to Sidebar** before running the code to inspect.
Click a frame in the call stack to see its source and local identifiers.
For cell source, a label such as `In [17] · line 6` identifies the last run
that used that cached source and the source line. Unchanged reruns update the
label while reusing the source file. **Show More Below** expands the
source listing when more lines are available. Use **Evaluate** below the
locals to inspect an expression in the selected frame. **Exit Debugger**
reports the original error and returns to the Magma session.
**Switch to Text Prompt** restores the in-cell prompt.

Typing `help` at the text prompt lists the available commands. See the
[Magma debugger documentation](https://docs.magma-maths.org/v2.30-1/MagmaLanguage/DebuggingMagmaCode/using-debugger.html).
Magma has `SetDebugOnError(false);` by default.

## Syntax highlighting in JupyterLab

The prebuilt extension highlights Magma notebook cells and `.magma` files.
For a `.m` file, click the current language in the editor status bar and
choose **Magma**. JupyterLab also associates `.m` with other languages.
To make Magma the default for all `.m` files, go to **Settings → Settings
Editor → Magma**, enable **Use Magma for .m files**, and reload JupyterLab.
The setting is off by default.

The editor distinguishes tuple brackets, generator declarations, and
constructor brackets. It also highlights constructor separators, map arrows,
and word comparisons such as `lt` and `gt`.

## Technical notes about notebook implementation

Magma writes diagnostics and ordinary output to the same stream. Error
detection matches diagnostic prefixes at the start of lines. User output
with those prefixes can be treated as an error, and diagnostics with other
formats may be missed. The Magma Debugger tab uses its own kernel requests.
`user_expressions` are unsupported. Multiline completeness requests return
`unknown`.

The bounded source cache stores up to 16 MiB and 256 source files. When a cell
is rerun with changed code, its earlier revision is evicted first under storage
pressure. The kernel uses submitted cell IDs and can’t tell which cells are currently
visible. Magma may report source as unavailable after eviction. 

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

A version tag matching `pyproject.toml`, such as `v1.0.0`, runs those same
checks and attaches the wheel to a GitHub Release. The hosted smoke test
checks discovery and launch configuration. The Magma integration tests below
require a machine with Magma installed.

## Integration tests

With the kernel registered and Magma available, run this from the checkout.

```sh
python -m unittest discover -s tests -v
```

## Use of generative AI

Versions prior to v1.0.0 are human written. The v1.0.0 rewrite and further is
entirely written by generative AI (GPT-Sol-6.2 at "Medium" effort) under human
guidance. Generated code has been reviewed but not to the line-by-line level.
It has been human-tested for basic function. The commit history provides a record
of the steps of software development: the core is quite simple and non-essential
features are developed on top of it.
