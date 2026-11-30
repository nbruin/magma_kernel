import { IEditorLanguageRegistry } from '@jupyterlab/codemirror';
import { magma } from './language.js';

export default {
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
