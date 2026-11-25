import { test } from 'node:test';
import assert from 'node:assert/strict';
import { adfComment, adfToText, cloudIdOf, pageIdFrom, storageToText } from '../src/text.js';

test('ADF description becomes one requirement per line', () => {
  const adf = {
    type: 'doc', version: 1, content: [
      { type: 'paragraph', content: [{ type: 'text', text: 'Design a USB-C weather station with an OLED.' }] },
      { type: 'bulletList', content: [
        { type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Maximum enclosure width: ' }, { type: 'text', text: '65 mm', marks: [{ type: 'strong' }] }] }] },
        { type: 'listItem', content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Firmware must compile' }] }] },
      ] },
    ],
  };
  assert.equal(adfToText(adf), 'Design a USB-C weather station with an OLED.\n- Maximum enclosure width: 65 mm\n- Firmware must compile');
  assert.equal(adfToText(null), '');
});

test('Confluence storage tables and lists become lines', () => {
  const html = '<h2>Acceptance criteria</h2><table><tbody><tr><th>Requirement</th><th>Value</th></tr>'
    + '<tr><td><p>Maximum enclosure width</p></td><td><p>65&nbsp;mm</p></td></tr></tbody></table>'
    + '<ul><li><p>USB connector must be accessible</p></li></ul><p>Height &le; 30 mm</p>';
  const text = storageToText(html);
  assert.match(text, /^Maximum enclosure width 65 mm$/m);
  assert.match(text, /^- USB connector must be accessible$/m);
  assert.match(text, /^Height ≤ 30 mm$/m);
});

test('page ids from links', () => {
  assert.equal(pageIdFrom('123456'), '123456');
  assert.equal(pageIdFrom('https://acme.atlassian.net/wiki/spaces/HW/pages/98765/Weather+spec'), '98765');
  assert.equal(pageIdFrom('https://acme.atlassian.net/wiki/pages/viewpage.action?pageId=42'), '42');
  assert.equal(pageIdFrom('https://acme.atlassian.net/wiki/spaces/HW/pages/edit-v2/777'), '777');
  assert.equal(pageIdFrom('not a page'), null);
});

test('cloud id from each module kind', () => {
  assert.equal(cloudIdOf({ cloudId: 'a' }), 'a');
  assert.equal(cloudIdOf(null, { context: { cloudId: 'b' } }), 'b');
  assert.equal(cloudIdOf({ installContext: 'ari:cloud:jira::site/0a1b2c3d-1111-2222-3333-444455556666' }), '0a1b2c3d-1111-2222-3333-444455556666');
  assert.equal(cloudIdOf({}), null);
});

test('comment ADF is a valid doc', () => {
  const doc = adfComment('Requirements changed:', ['Maximum width: 55 mm (was: Maximum width: 65 mm)'], { text: 'Open', href: 'https://x' });
  assert.equal(doc.type, 'doc');
  assert.equal(doc.version, 1);
  assert.equal(doc.content[1].type, 'bulletList');
  assert.equal(doc.content[2].content[0].marks[0].attrs.href, 'https://x');
});
