import { ExternalTokenizer } from '@lezer/lr';
import { ConstructorName, GeneratorOpen } from './parser.terms.js';

const constructors = new Set([
  'AffineAlgebra', 'AssociativeArray', 'car', 'elt', 'ext', 'hom',
  'ideal', 'iso', 'map', 'quo', 'rec', 'recformat', 'sub'
]);

// Lezer tracks this lookahead for incremental reparsing. Bound it so an
// unfinished construction cannot trigger a scan across an entire cell.
const limit = 4096;
const isIdentifierStart = code => (code >= 65 && code <= 90) ||
  (code >= 97 && code <= 122) || code === 95;
const isIdentifierPart = code => isIdentifierStart(code) || (code >= 48 && code <= 57);

function skipTrivia(input, offset) {
  while (offset < limit) {
    const first = input.peek(offset);
    const next = input.peek(offset + 1);
    if (first === 32 || first === 9 || first === 10 || first === 13) {
      offset++;
    } else if (first === 47 && next === 47) {
      offset += 2;
      while (offset < limit && ![-1, 10, 13].includes(input.peek(offset))) {
        offset++;
      }
    } else if (first === 47 && next === 42) {
      offset += 2;
      while (offset < limit && input.peek(offset) !== -1 &&
             !(input.peek(offset) === 42 && input.peek(offset + 1) === 47)) {
        offset++;
      }
      if (input.peek(offset) !== 42) {
        return limit;
      }
      offset += 2;
    } else {
      break;
    }
  }
  return offset;
}

function generatorDeclaration(input) {
  let offset = skipTrivia(input, 1);
  while (offset < limit && isIdentifierStart(input.peek(offset))) {
    do {
      offset++;
    } while (offset < limit && isIdentifierPart(input.peek(offset)));
    offset = skipTrivia(input, offset);
    if (input.peek(offset) === 62) {
      const assignment = skipTrivia(input, offset + 1);
      return assignment < limit && input.peek(assignment) === 58 &&
        input.peek(assignment + 1) === 61;
    }
    if (input.peek(offset) !== 44) {
      return false;
    }
    offset = skipTrivia(input, offset + 1);
  }
  return false;
}

export const context = new ExternalTokenizer(input => {
  if (input.next === 60 && generatorDeclaration(input)) {
    input.acceptToken(GeneratorOpen, 1);
  } else if (isIdentifierStart(input.next)) {
    let word = '';
    let length = 0;
    while (length < 24 && isIdentifierPart(input.peek(length))) {
      word += String.fromCharCode(input.peek(length++));
    }
    if (constructors.has(word) && input.peek(skipTrivia(input, length)) === 60) {
      input.acceptToken(ConstructorName, length);
    }
  }
});
