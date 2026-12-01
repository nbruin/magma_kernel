import { IEditorLanguageRegistry } from '@jupyterlab/codemirror';
import { ISettingRegistry } from '@jupyterlab/settingregistry';
import { handbook } from './handbook.js';
import { debuggerSidebar } from './debugger.js';
import { magma } from './language.js';

const language = {
  id: 'jupyterlab-magma:language',
  autoStart: true,
  requires: [IEditorLanguageRegistry],
  optional: [ISettingRegistry],
  activate: async (_app, languages, settingsRegistry) => {
    const settings = settingsRegistry
      ? await settingsRegistry.load(language.id).catch(error => {
        console.warn('Could not load Magma editor settings.', error);
      })
      : undefined;
    languages.addLanguage({
      name: 'Magma',
      mime: 'text/x-magma',
      extensions: ['magma', 'm'],
      filename: settings?.get('preferMagmaForMFiles').composite === true ? /\.m$/i : undefined,
      support: magma()
    });
  }
};

export default [language, handbook, debuggerSidebar];
