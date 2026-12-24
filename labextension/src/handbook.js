import { ILabShell } from '@jupyterlab/application';
import { IFrame, MainAreaWidget, ToolbarButton } from '@jupyterlab/apputils';
import { PageConfig, URLExt } from '@jupyterlab/coreutils';
import { IMainMenu } from '@jupyterlab/mainmenu';
import { INotebookTracker } from '@jupyterlab/notebook';

export const handbook = {
  id: 'jupyterlab-magma:handbook',
  autoStart: true,
  requires: [INotebookTracker],
  optional: [ILabShell, IMainMenu],
  activate: (app, notebooks, shell, mainMenu) => {
    if (!shell) {
      return;
    }

    const base = URLExt.join(PageConfig.getBaseUrl(), 'magma-handbook');
    const searchUrl = new URL(URLExt.join(base, 'search.html'), window.location.href);
    const homeUrl = new URL('index.html', searchUrl);
    const handbookPath = new URL(base + '/', searchUrl).pathname;
    let pane;
    let frame;

    const openExternalLink = event => {
      if (event.type === 'auxclick' && event.button !== 1) {
        return;
      }
      const link = event.target.closest?.('a[href]');
      if (!link) {
        return;
      }
      const url = new URL(link.getAttribute('href'), link.ownerDocument.baseURI);
      if ((url.protocol !== 'https:' && url.protocol !== 'http:') ||
          (url.origin === searchUrl.origin && url.pathname.startsWith(handbookPath))) {
        return;
      }
      event.preventDefault();
      window.open(url.href, '_blank', 'noopener');
    };

    const open = (url, notebook) => {
      if (!pane || pane.isDisposed) {
        frame = new IFrame({ sandbox: ['allow-forms', 'allow-scripts', 'allow-same-origin'] });
        const element = frame.node.querySelector('iframe');
        element.title = 'Magma Handbook';
        pane = new MainAreaWidget({ content: frame });
        pane.id = 'magma-handbook';
        pane.title.label = 'Magma Handbook';
        pane.title.closable = true;
        const visited = [];
        const back = new ToolbarButton({
          label: 'Back',
          tooltip: 'Go back in the Magma Handbook',
          enabled: false,
          onClick: () => {
            if (visited.length > 1) {
              visited.pop();
              back.enabled = visited.length > 1;
              element.contentWindow.location.replace(visited.at(-1));
            }
          }
        });
        pane.toolbar.addItem('back', back);
        const remember = () => {
          let location;
          try {
            location = element.contentWindow.location.href;
          } catch {
            // A handbook link may lead to another origin.
            location = null;
          }
          if (location === 'about:blank' || (visited.length && visited.at(-1) === location)) {
            return;
          }
          if (location && visited.at(-1) === null) {
            visited.pop();
          }
          if (location || visited.length) {
            visited.push(location);
            back.enabled = visited.length > 1;
          }
        };
        element.addEventListener('load', () => {
          remember();
          try {
            const source = element.contentWindow;
            source.document.addEventListener('click', openExternalLink, true);
            source.document.addEventListener('auxclick', openExternalLink, true);
            if (source.navigation) {
              source.navigation.addEventListener('currententrychange', remember);
            } else {
              source.addEventListener('hashchange', remember);
            }
          } catch {
            // The Back button can still return from a cross-origin page.
          }
        });
        shell.add(pane, 'main', { mode: 'split-right', ref: notebook.id });
      }
      frame.url = url;
      shell.activateById(pane.id);
    };

    if (mainMenu) {
      const { commands } = app;
      const menu = mainMenu.helpMenu;
      const kernelHelp = 'help-menu-magmakernel:Magma Handbook';
      const paneHelp = 'jupyterlab-magma:open-handbook';
      commands.addCommand(paneHelp, {
        label: () => commands.label(kernelHelp),
        isVisible: () => commands.isVisible(kernelHelp),
        isEnabled: () => commands.isEnabled(kernelHelp),
        execute: async () => {
          const notebook = shell.currentWidget;
          if (notebook && notebooks.has(notebook)) {
            const info = await notebook.sessionContext.session?.kernel?.info;
            const link = info?.help_links?.find(link => link.text === 'Magma Handbook');
            if (link && new URL(link.url, window.location.href).href === homeUrl.href &&
                !notebook.isDisposed) {
              open(homeUrl.href, notebook);
              return;
            }
          }
          return commands.execute(kernelHelp);
        }
      });

      const replaceHelpItem = () => {
        const index = menu.items.findIndex(item => item.command === kernelHelp);
        if (index >= 0) {
          const rank = menu.getRankAt(index);
          menu.removeItemAt(index);
          menu.insertItem(index, { command: paneHelp, rank });
        }
      };
      replaceHelpItem();
      commands.commandChanged.connect((_commands, change) => {
        if (change.id === kernelHelp) {
          if (change.type === 'added') {
            // JupyterLab adds the menu item immediately after registering its command.
            queueMicrotask(replaceHelpItem);
          }
          commands.notifyCommandChanged(paneHelp);
        }
      });
    }

    // Only intercept the marked inspection link. The href also works in a browser tab.
    document.addEventListener('click', event => {
      if (event.button !== 0 || event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) {
        return;
      }
      const anchor = event.target.closest?.('a[href$="#magma-handbook-pane"]');
      const notebook = notebooks.currentWidget;
      if (!anchor || !notebook) {
        return;
      }
      const url = new URL(anchor.href);
      if (url.origin !== searchUrl.origin || url.pathname !== searchUrl.pathname) {
        return;
      }
      event.preventDefault();
      url.hash = '';
      open(url.href, notebook);
    }, true);

    const watch = notebook => {
      notebook.sessionContext.iopubMessage.connect((context, message) => {
        if (message.header.msg_type !== 'display_data' ||
            message.parent_header.session !== context.session?.kernel?.clientId) {
          return;
        }
        const query = message.content.metadata?.magma_handbook_query;
        if (typeof query !== 'string') {
          return;
        }
        const url = query
          ? searchUrl.href + '?' + new URLSearchParams({ q: query })
          : homeUrl.href;
        open(url, notebook);
      });
    };
    notebooks.forEach(watch);
    notebooks.widgetAdded.connect((_tracker, notebook) => watch(notebook));
  }
};
