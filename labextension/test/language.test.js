import assert from 'node:assert/strict';
import test from 'node:test';
import { matchBrackets } from '@codemirror/language';
import { EditorState } from '@codemirror/state';
import { keymap } from '@codemirror/view';
import { highlightTree } from '@lezer/highlight';
import { magma, magmaParser, roleHighlighting } from '../src/language.js';

function nodes(code, ...names) {
  const found = [];
  magmaParser.parse(code).iterate({
    enter(node) {
      if (names.includes(node.name)) {
        found.push([node.name, code.slice(node.from, node.to)]);
      }
    }
  });
  return found;
}

test('classifies nested tuples, constructors, and map arrows', () => {
  const code = 'f := map< A -> B | <a, <b, c>>, x :-> y >;';
  assert.deepEqual(nodes(code, 'ConstructorName', 'Arrow', 'Separator', 'Tuple', 'MapArrow'), [
    ['ConstructorName', 'map'], ['Arrow', '->'], ['Separator', '|'],
    ['Tuple', '<a, <b, c>>'], ['Tuple', '<b, c>'], ['MapArrow', ':->']
  ]);
  const state = EditorState.create({ doc: code, extensions: magma() });
  for (const [start, end] of [
    [code.indexOf('<'), code.lastIndexOf('>')],
    [code.indexOf('<a'), code.indexOf('>>,') + 1],
    [code.indexOf('<b'), code.indexOf('>>,')]
  ]) {
    const match = matchBrackets(state, start, 1);
    assert.equal(match?.matched, true);
    assert.equal(match.end.from, end);
  }
});

test('recognizes generator declarations across lines and comments', () => {
  const code = 'P< x, /* <ignored> **/\n y > /* comment */ := R; t := <x, y>;';
  assert.deepEqual(nodes(code, 'GeneratorName', 'Tuple'), [
    ['GeneratorName', 'x'], ['GeneratorName', 'y'], ['Tuple', '<x, y>']
  ]);
  const state = EditorState.create({ doc: code, extensions: magma() });
  assert.equal(matchBrackets(state, 1, 1)?.end.from, code.indexOf('> /*'));
});

test('ignores angle brackets in comments and strings', () => {
  const code = '/* < **/ print "< // >"; // >\n if x lt y and z ge w then';
  assert.deepEqual(nodes(code, 'BlockComment', 'String', 'LineComment', 'WordOperator', 'AngleOpen', 'AngleClose'), [
    ['BlockComment', '/* < **/'], ['String', '"< // >"'], ['LineComment', '// >'],
    ['WordOperator', 'lt'], ['WordOperator', 'ge']
  ]);
});

test('distinguishes bracket roles visually and highlights incomplete constructs', () => {
  const code = 'P<x> := R; t := <x>; H := sub<G | x';
  const spans = new Map();
  highlightTree(magmaParser.parse(code), roleHighlighting, (from, to, classes) => {
    spans.set(from, [code.slice(from, to), classes]);
  });
  const openings = [...spans.values()].filter(([value]) => value === '<');
  assert.equal(openings.length, 3);
  assert.equal(new Set(openings.map(([, classes]) => classes)).size, 3);
  assert.equal(spans.get(code.indexOf('x'))?.[0], 'x');
  assert.equal(spans.get(code.indexOf('|'))?.[0], '|');
  assert.deepEqual(nodes(code, 'ConstructorName'), [['ConstructorName', 'sub']]);
});

test('Enter preserves the current line indentation in Magma', () => {
  for (const indent of ['    ', '\t', '']) {
    const doc = indent + 'x := 1;';
    const state = EditorState.create({
      doc,
      selection: { anchor: doc.length },
      extensions: [keymap.of([{ key: 'Enter', run: () => false }]), magma()]
    });
    const enter = state.facet(keymap).flat().find(binding => binding.key === 'Enter');
    let result;
    assert.equal(enter.run({ state, dispatch: tr => { result = tr.newDoc.toString(); } }), true);
    assert.equal(result, doc + '\n' + indent);
  }
});
