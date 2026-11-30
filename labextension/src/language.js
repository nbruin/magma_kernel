import { insertNewlineKeepIndent } from '@codemirror/commands';
import { HighlightStyle, LanguageSupport, LRLanguage, syntaxHighlighting } from '@codemirror/language';
import { Prec } from '@codemirror/state';
import { EditorView, keymap } from '@codemirror/view';
import { NodeProp } from '@lezer/common';
import { styleTags, Tag, tags } from '@lezer/highlight';
import { parser } from './parser.js';

const magmaTags = {
  tupleBracket: Tag.define(tags.bracket),
  constructorBracket: Tag.define(tags.bracket),
  generatorBracket: Tag.define(tags.bracket),
  generatorName: Tag.define(tags.variableName),
  separator: Tag.define(tags.separator),
  mapArrow: Tag.define(tags.operator)
};

export const magmaParser = parser.configure({
  props: [
    NodeProp.closedBy.add({ AngleOpen: ['AngleClose'], GeneratorOpen: ['AngleClose'] }),
    NodeProp.openedBy.add({ AngleClose: ['AngleOpen', 'GeneratorOpen'] }),
    styleTags({
      'Tuple/AngleOpen Tuple/AngleClose': magmaTags.tupleBracket,
      'Constructor/AngleOpen Constructor/AngleClose': magmaTags.constructorBracket,
      'GeneratorOpen GeneratorNames/AngleClose': magmaTags.generatorBracket,
      'GeneratorName!': magmaTags.generatorName,
      'ConstructorName Keyword': tags.keyword,
      'WordOperator Operator Assignment Arrow': tags.operator,
      'MapArrow': magmaTags.mapArrow,
      'Constructor/Separator': magmaTags.separator,
      'Identifier': tags.variableName,
      'Number': tags.number,
      'String': tags.string,
      'LineComment': tags.lineComment,
      'BlockComment': tags.blockComment,
      'Comma Separator Punctuation': tags.punctuation,
      '( ) [ ] { }': tags.bracket
    })
  ]
});

const magmaLanguage = LRLanguage.define({
  name: 'magma',
  parser: magmaParser,
  languageData: {
    commentTokens: { line: '//', block: { open: '/*', close: '*/' } }
  }
});

const roles = [
  ['tuple-bracket', magmaTags.tupleBracket, 'operator'],
  ['constructor-bracket', magmaTags.constructorBracket, 'keyword', 'bold'],
  ['generator-bracket', magmaTags.generatorBracket, 'variable-2'],
  ['generator-name', magmaTags.generatorName, 'variable-2', 'bold'],
  ['separator', magmaTags.separator, 'keyword', 'bold'],
  ['map-arrow', magmaTags.mapArrow, 'keyword']
];

export const roleHighlighting = HighlightStyle.define(
  roles.map(([name, tag]) => ({ tag, class: `cm-magma-${name}` }))
);

// Target the token inside the content so these roles take precedence over
// the generic bracket and operator colors from the active JupyterLab theme.
const roleTheme = EditorView.baseTheme(Object.fromEntries(
  roles.map(([name, , color, fontWeight]) => [
    `.cm-content .cm-magma-${name}`,
    { color: `var(--jp-mirror-editor-${color}-color)`, ...(fontWeight && { fontWeight }) }
  ])
));

const keepIndentOnEnter = Prec.high(keymap.of([{
  key: 'Enter',
  run: view => !view.state.readOnly && insertNewlineKeepIndent(view)
}]));

export function magma() {
  return new LanguageSupport(magmaLanguage, [
    syntaxHighlighting(roleHighlighting), roleTheme, keepIndentOnEnter
  ]);
}
