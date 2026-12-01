import { ILabShell } from '@jupyterlab/application';
import { ISettingRegistry } from '@jupyterlab/settingregistry';
import { Widget } from '@lumino/widgets';

function stackFrames(output, sourceCounts = {}) {
  const headers = [...output.matchAll(/^#(\d+)[ \t]+(\*?)([^\r\n(]+?)(?=[ \t]+at |\(|\r?$)/gm)];
  return headers.map((header, index) => {
    const [, number, active, name] = header;
    const block = output.slice(header.index, headers[index + 1]?.index).trimEnd();
    const location = block.match(/\bat ([^\r\n]+):(\d+)$/);
    const path = location?.[1];
    const cell = path?.match(/\/jupyter-magma-[^/]+\/(?:[^/]+\/)?(?:(\d+)-)?(?:[0-9a-f]{32}|cell)\.m$/);
    let label = path?.split('/').at(-1);
    if (cell) {
      const count = sourceCounts[path];
      label = count !== undefined ? 'In [' + count + ']' : cell[1] ? 'First seen in [' + cell[1] + ']' : 'Cell';
    }
    return { number, active: Boolean(active), name: name.trim(), path, label, line: location?.[2] };
  });
}

export const debuggerSidebar = {
  id: 'jupyterlab-magma:debugger',
  autoStart: true,
  optional: [ILabShell, ISettingRegistry],
  activate: async (app, shell, settingsRegistry) => {
    if (!shell) {
      return;
    }
    const settings = await settingsRegistry?.load('jupyterlab-magma:language').catch(error => {
      console.warn('Could not load Magma debugger settings.', error);
    });
    const pane = new Widget();
    pane.id = 'magma-debugger';
    pane.title.label = 'Magma Debugger';
    Object.assign(pane.node.style, { padding: '12px', overflow: 'auto' });

    function add(tag, text, parent = pane.node) {
      const node = document.createElement(tag);
      node.textContent = text;
      parent.append(node);
      return node;
    }

    const mode = add('p', '');
    mode.setAttribute('role', 'status');
    const status = add('p', '');
    status.setAttribute('role', 'status');
    const instructions = add('p', 'Run ');
    add('code', 'SetDebugOnError(true);', instructions);
    instructions.append(' to enable stops. Then run the code you want to inspect.');
    const arm = add('button', 'Use Sidebar');
    const exit = add('button', 'Exit Debugger');
    const inspection = add('div', '');
    add('h3', 'Call Stack', inspection);
    const frames = add('ol', '', inspection);
    frames.setAttribute('aria-label', 'Call Stack');
    Object.assign(frames.style, { listStyle: 'none', margin: '0 0 8px', padding: '0' });
    const stackFallback = add('pre', '', inspection);
    stackFallback.hidden = true;
    add('h3', 'Source', inspection);
    const source = add('pre', '', inspection);
    const sourceMore = add('button', 'Show More Below', inspection);
    sourceMore.hidden = true;
    add('h3', 'Local Identifiers', inspection);
    const locals = add('pre', '', inspection);
    const form = add('form', '', inspection);
    const expression = add('input', '', form);
    expression.placeholder = 'Magma expression';
    expression.setAttribute('aria-label', 'Magma expression');
    const evaluate = add('button', 'Evaluate', form);
    const result = add('pre', '', inspection);
    for (const output of [stackFallback, locals, source, result]) {
      output.style.whiteSpace = 'pre-wrap';
    }

    let kernel;
    let context;
    let sequence = 0;
    let state = {};
    let connectionError = '';
    let sourceLines = 10;
    let selectedFrame;
    let sidebarEnabled = false;
    const knownKernels = new Set();

    async function request(command, args, target = kernel) {
      const future = target.requestDebug({
        type: 'request', command, seq: ++sequence, arguments: args
      });
      const reply = (await future.done).content;
      if (!reply.success) {
        throw new Error(reply.message);
      }
      return target === kernel ? reply.body : null;
    }

    function render() {
      const modeKnown = typeof state.armed === 'boolean';
      mode.hidden = !modeKnown;
      mode.textContent = state.armed ? 'Debugger mode: Sidebar' : 'Debugger mode: Text prompt';
      status.textContent = connectionError || state.error || (!kernel ? 'Select a Magma notebook or console.' : '');
      status.hidden = !status.textContent;
      instructions.hidden = !modeKnown || Boolean(state.error);
      arm.textContent = state.armed ? 'Switch to Text Prompt' : 'Switch to Sidebar';
      arm.hidden = !modeKnown;
      arm.disabled = Boolean(state.error);
      exit.hidden = inspection.hidden = !state.error;
      for (const control of [exit, sourceMore, expression, evaluate]) {
        control.disabled = !state.ready;
      }
      for (const row of frames.querySelectorAll('button')) {
        const selected = row.dataset.frame === selectedFrame;
        row.setAttribute('aria-pressed', String(selected));
        row.setAttribute('aria-disabled', String(!state.ready));
        row.style.background = selected ? 'var(--jp-layout-color2)' : 'var(--jp-layout-color1)';
        row.style.borderInlineStartColor = selected ? 'var(--jp-brand-color1)' : 'transparent';
      }
    }

    function showFrames(output, sourceCounts) {
      const entries = stackFrames(output, sourceCounts);
      selectedFrame = entries.find(frame => frame.active)?.number ?? entries[0]?.number;
      frames.replaceChildren();
      stackFallback.hidden = entries.length > 0;
      stackFallback.textContent = entries.length ? '' : output;
      for (const frame of entries) {
        const item = add('li', '', frames);
        const row = add('button', '', item);
        row.dataset.frame = frame.number;
        Object.assign(row.style, {
          width: '100%', textAlign: 'start', color: 'var(--jp-ui-font-color1)',
          padding: '6px 8px', border: '0', borderInlineStart: '3px solid transparent',
          overflowWrap: 'anywhere'
        });
        add('strong', '#' + frame.number + '  ' + frame.name, row);
        if (frame.label) {
          const location = add('small', frame.label + ' · line ' + frame.line, row);
          location.title = frame.path + ':' + frame.line;
          Object.assign(location.style, { display: 'block', color: 'var(--jp-ui-font-color2)' });
        }
        row.onclick = () => {
          if (selectedFrame !== frame.number) {
            void send('frame ' + frame.number);
          }
        };
      }
    }

    async function send(line) {
      if (!state.ready) {
        return;
      }
      const target = kernel;
      state.ready = false;
      connectionError = '';
      render();
      try {
        await request('magmaSidebarCommand', { line });
      } catch (error) {
        if (target === kernel) {
          connectionError = error.message;
          state.ready = true;
          render();
        }
      }
    }

    function update(next) {
      const freshStop = next.error && !state.error;
      state = next;
      if (freshStop) {
        frames.replaceChildren();
        stackFallback.hidden = true;
        sourceMore.hidden = true;
        for (const output of [stackFallback, locals, source, result]) {
          output.textContent = '';
        }
        shell.activateById(pane.id);
      }
      render();
      if (!state.ready) {
        return;
      }
      const { command, output, sourceCounts } = state;
      if (freshStop || command === 'bt') {
        if (command !== 'bt') {
          void send('bt');
          return;
        }
        showFrames(output, sourceCounts);
        render();
        void send('id');
      } else if (command?.startsWith('frame ')) {
        selectedFrame = command.slice('frame '.length);
        locals.textContent = source.textContent = result.textContent = '';
        sourceMore.hidden = true;
        void send('id');
      } else if (command === 'id') {
        locals.textContent = output.trim() || 'No local identifiers.';
        void send('list');
      } else if (command === 'list' || command?.startsWith('list ')) {
        sourceLines = Number(command.split(' ')[1] ?? 10);
        source.textContent = output.trimEnd() || 'Source unavailable.';
        // Magma lists from the frame's first line. A larger count extends
        // the end of that same window.
        const listedLines = output.match(/^\d+\s/gm)?.length ?? 0;
        sourceMore.hidden = listedLines < sourceLines || output.includes('\n[Output truncated]');
      } else if (command?.startsWith('print ')) {
        result.textContent = output;
      }
    }

    const onMessage = (_sender, message) => {
      if (sidebarEnabled && message.header.msg_type === 'debug_event'
          && message.content.event === 'magmaSidebarState') {
        update(message.content.body);
      }
    };

    async function syncMode(target) {
      const enabled = sidebarEnabled;
      try {
        const next = enabled
          ? await request('magmaSidebarState', undefined, target)
          : await request('magmaSidebarArm', { enabled: false }, target);
        if (next && enabled && sidebarEnabled && target === kernel) {
          update(next);
        }
      } catch (error) {
        if (enabled && sidebarEnabled && target === kernel) {
          connectionError = error.message;
          render();
        }
      }
    }

    async function connect() {
      const candidate = context?.session?.kernel;
      const target = candidate?.name === 'magmakernel' ? candidate : null;
      if (target === kernel) {
        return;
      }
      kernel?.iopubMessage.disconnect(onMessage);
      kernel = target;
      state = {};
      connectionError = '';
      render();
      if (target) {
        target.iopubMessage.connect(onMessage);
        if (!knownKernels.has(target)) {
          knownKernels.add(target);
          target.disposed.connect(() => knownKernels.delete(target));
        }
        await syncMode(target);
      }
    }

    function applySettings() {
      const enabled = settings?.get('showSidebar').composite !== false;
      if (enabled === sidebarEnabled) {
        return;
      }
      sidebarEnabled = enabled;
      state = {};
      connectionError = '';
      render();
      if (enabled) {
        shell.add(pane, 'right', { rank: 650 });
        if (kernel) {
          void syncMode(kernel);
        }
      } else {
        pane.close();
        for (const target of knownKernels) {
          void syncMode(target);
        }
      }
    }

    function onWidgetChanged() {
      context?.kernelChanged.disconnect(connect);
      context = shell.currentWidget?.sessionContext;
      context?.kernelChanged.connect(connect);
      void connect();
    }

    arm.onclick = async () => {
      arm.disabled = true;
      try {
        const next = await request('magmaSidebarArm', { enabled: !state.armed });
        if (next && sidebarEnabled) {
          connectionError = '';
          update(next);
        }
      } catch (error) {
        connectionError = error.message;
        render();
      }
    };
    exit.onclick = () => void send('quit');
    sourceMore.onclick = () => void send('list ' + (sourceLines + 20));
    form.onsubmit = event => {
      event.preventDefault();
      if (expression.value.trim()) {
        void send('print ' + expression.value.trim());
      }
    };

    applySettings();
    settings?.changed.connect(applySettings);
    shell.currentChanged.connect(onWidgetChanged);
    app.restored.then(onWidgetChanged);
    render();
  }
};
