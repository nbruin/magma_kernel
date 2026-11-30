import { IEditorLanguageRegistry } from '@jupyterlab/codemirror';
import { handbook } from './handbook.js';
import { magma } from './language.js';

const language = {
  id: 'jupyterlab-magma:language',
  autoStart: true,
  requires: [IEditorLanguageRegistry],
  activate: (_app, languages) => {
    languages.addLanguage({
      name: 'Magma',
      mime: 'text/x-magma',
      extensions: ['magma', 'm'],
      support: magma()
    });
  }
};

export default [language, handbook];
