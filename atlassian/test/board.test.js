import { test } from 'node:test';
import assert from 'node:assert/strict';
import { buildBoard, columnOf } from '../src/board.js';

test('each design state has its column', () => {
  assert.equal(columnOf(undefined), 'none');
  assert.equal(columnOf({ design_state: 'none', counts: {} }), 'none');
  assert.equal(columnOf({ design_state: 'none', generating: true }), 'generating');
  assert.equal(columnOf({ design_state: 'stale', counts: { passed: 4 } }), 'attention');
  assert.equal(columnOf({ design_state: 'current', counts: { failed: 1 } }), 'attention');
  assert.equal(columnOf({ design_state: 'current', counts: { passed: 2, unknown: 1 } }), 'checks');
  assert.equal(columnOf({ design_state: 'current', counts: { passed: 2, awaiting: 1 } }), 'checks');
  assert.equal(columnOf({ design_state: 'current', counts: { passed: 5, failed: 0, unknown: 0, awaiting: 0 } }), 'done');
});

test('an empty project is an empty board', () => {
  const b = buildBoard([], { items: [] });
  assert.equal(b.total, 0);
  assert.equal(b.columns.length, 5);
  assert.equal(b.generating, false);
});
