import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { describe, expect, it } from 'vitest';
import { rowsOf, readScreen, idleFor } from '../../test/surface-corpus';
import { composerReady, extractInputDraft, extractStatusLines, parsePrompt } from './hermes/chrome';
const panes = join(import.meta.dirname, '../../fixtures/panes');
const load = (name: string) => rowsOf(readFileSync(join(panes, `hermes--${name}.txt`), 'utf8').replaceAll('☤', '⚕'));
describe('local Hermes medical staff marker compatibility', () => {
  for (const name of ['idle', 'idle-w60', 'running', 'draft', 'draft-w60', 'draft-wrapped']) {
    it(`reads ${name} with current marker`, () => {
      const rows = load(name);
      const read = readScreen(rows, 'hermes', idleFor('hermes'));
      expect(read.frame).not.toBeNull();
      expect(read.surface.modal).toBe('none');
      expect(read.surface.turn).toBe(name === 'running' ? 'running' : 'idle');
      expect(composerReady(rows)).toBe(true);
      expect(extractStatusLines(rows).length).toBe(1);
      expect(read.surface.composer).toBe(name.startsWith('draft') ? 'draft' : 'empty');
      if (name.startsWith('draft')) expect(extractInputDraft(rows)).not.toBeNull();
    });
  }
  it('keeps both running glyphs and refuses unknown ones', () => {
    for (const glyph of ['☤','⚕']) for (const prefix of [`${glyph} `,`${glyph} ❯ `]) expect(parsePrompt(prefix)?.state).toBe('running');
    expect(parsePrompt('⚚ unknown')).toBeNull();
  });
  for (const name of ['approval','approval-w60','clarify-choices','clarify-choices-w60','model-picker','palette','exited']) {
    it(`keeps ${name} blocked`, () => {
      const rows = load(name);
      expect(composerReady(rows)).toBe(false);
      expect(readScreen(rows,'hermes',idleFor('hermes')).surface.modal).not.toBe('none');
    });
  }
});
