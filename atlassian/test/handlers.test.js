// The Forge functions with @forge/api replaced: Jira, Confluence and the WireEmbedd server are fakes that record calls.
import { mock, test, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

const calls = [];
let backendReply = () => ({});
let issueDescription = null;

const json = (status, body) => ({ ok: status < 300, status, json: async () => body, text: async () => JSON.stringify(body) });
const product = (who) => ({
  requestJira: async (path, init = {}) => {
    calls.push({ who, kind: 'jira', path: String(path), method: init.method || 'GET', body: init.body && JSON.parse(init.body) });
    if (String(path).includes('/myself')) return json(200, { displayName: 'Dana Reviewer' });
    if (String(path).endsWith('/comment')) return json(201, { id: '1' });
    return json(200, { fields: { summary: 'Weather station', description: issueDescription } });
  },
  requestConfluence: async (path, init = {}) => {
    calls.push({ who, kind: 'confluence', path: String(path), method: init.method || 'GET', body: init.body && JSON.parse(init.body) });
    if ((init.method || 'GET') === 'POST') return json(200, { id: '555', _links: { base: 'https://acme.atlassian.net/wiki', webui: '/spaces/HW/pages/555' } });
    return json(200, { id: '98765', title: 'Weather spec', spaceId: '42', body: { storage: { value: '<ul><li><p>Maximum enclosure width: 65 mm</p></li></ul>' } },
      _links: { base: 'https://acme.atlassian.net/wiki', webui: '/spaces/HW/pages/98765' } });
  },
});

mock.module('@forge/api', {
  namedExports: {
    route: (strings, ...vals) => strings.reduce((s, part, i) => s + part + (i < vals.length ? encodeURIComponent(vals[i]) : ''), ''),
    asUser: () => product('user'),
    asApp: () => product('app'),
    fetch: async (url, init) => {
      const body = JSON.parse(init.body);
      calls.push({ kind: 'backend', path: url.replace('https://we.test/api/atlassian/', ''), body, auth: init.headers.Authorization });
      const [status, reply] = backendReply(url.split('/api/atlassian/')[1], body);
      return { ok: status < 300, status, text: async () => JSON.stringify(reply) };
    },
  },
});
process.env.WIREEMBEDD_URL = 'https://we.test/';
process.env.WIREEMBEDD_SECRET = 's3cret';
const { handler, onIssueUpdated, rovoReview, rovoStatus } = await import('../src/index.js');

const ADF = { type: 'doc', version: 1, content: [{ type: 'paragraph', content: [{ type: 'text', text: 'Maximum enclosure width: 55 mm' }] }] };
const STALE = {
  tracked: true, design_version: 3, studio_url: 'https://we.test/d/p_1',
  changed: [{ id: 'max_width', change: 'changed', label: 'Maximum width: 55 mm', was: 'Maximum width: 65 mm' }],
  review: { state: 'stale', rows: [{ id: 'max_width', requirement: 'Maximum width: 55 mm', status: 'failed', stale: true, detail: '62 mm enclosure > 55 mm' }] },
};
const invoke = (call, payload) => handler({ call: { functionKey: call, payload }, context: { cloudId: 'c1', extension: { issue: { key: 'HW-1' } } } }, {});

beforeEach(() => { calls.length = 0; issueDescription = ADF; backendReply = () => [200, STALE]; });

test('a description change on a linked issue syncs and comments what went stale', async () => {
  await onIssueUpdated({ issue: { key: 'HW-1' }, changelog: { items: [{ field: 'description' }] }, context: { cloudId: 'c1' } }, {});
  const sync = calls.find((c) => c.kind === 'backend');
  assert.equal(sync.path, 'sync');
  assert.equal(sync.auth, 'Bearer s3cret');
  assert.deepEqual({ ...sync.body, text: undefined }, { cloud_id: 'c1', issue_key: 'HW-1', title: 'Weather station', text: undefined, only_existing: true });
  assert.equal(sync.body.text, 'Maximum enclosure width: 55 mm');
  const posted = calls.find((c) => c.kind === 'jira' && c.method === 'POST');
  assert.equal(posted.who, 'app');
  const text = JSON.stringify(posted.body.body);
  assert.match(text, /design v3/);
  assert.match(text, /Maximum width: 55 mm \(was: Maximum width: 65 mm\)/);
  assert.match(text, /Current design fails: Maximum width: 55 mm: 62 mm enclosure > 55 mm/);
});

test('other field changes and unlinked issues stay quiet', async () => {
  await onIssueUpdated({ issue: { key: 'HW-1' }, changelog: { items: [{ field: 'assignee' }] }, context: { cloudId: 'c1' } }, {});
  assert.equal(calls.length, 0);
  backendReply = () => [200, { tracked: false, changed: [] }];
  await onIssueUpdated({ issue: { key: 'HW-9' }, changelog: { items: [{ field: 'description' }] }, context: { cloudId: 'c1' } }, {});
  assert.ok(!calls.some((c) => c.method === 'POST' && c.kind === 'jira'));
});

test('the panel imports a Confluence specification by link', async () => {
  backendReply = (path) => [200, { issue_key: 'HW-1', review: { state: 'none', rows: [] } }];
  const res = await invoke('linkSpec', { ref: 'https://acme.atlassian.net/wiki/spaces/HW/pages/98765/Weather+spec' });
  assert.equal(res.ok, true);
  const page = calls.find((c) => c.kind === 'confluence');
  assert.match(page.path, /\/wiki\/api\/v2\/pages\/98765\?body-format=storage/);
  const sync = calls.find((c) => c.kind === 'backend');
  assert.deepEqual(sync.body.spec, { page_id: '98765', title: 'Weather spec', space_id: '42', url: 'https://acme.atlassian.net/wiki/spaces/HW/pages/98765', text: '- Maximum enclosure width: 65 mm' });
});

test('the panel publishes the report under the specification and comments the link', async () => {
  backendReply = (path) => (path === 'report'
    ? [200, { title: 'HW-1 design report: v3', storage: '<p>x</p>', space_id: '42', parent_id: '98765', design_version: 3 }]
    : [200, { issue_key: 'HW-1', review: { state: 'current', rows: [] } }]);
  const res = await invoke('publishReport', {});
  assert.equal(res.ok, true);
  const created = calls.find((c) => c.kind === 'confluence' && c.method === 'POST');
  assert.deepEqual(created.body, { spaceId: '42', status: 'current', title: 'HW-1 design report: v3', parentId: '98765', body: { representation: 'storage', value: '<p>x</p>' } });
  assert.deepEqual(calls.find((c) => c.path === 'report/published').body,
    { cloud_id: 'c1', issue_key: 'HW-1', page_id: '555', url: 'https://acme.atlassian.net/wiki/spaces/HW/pages/555', design_version: 3 });
  assert.ok(calls.some((c) => c.kind === 'jira' && c.method === 'POST' && JSON.stringify(c.body).includes('/pages/555')));
});

test('a backend error reaches the panel as a message, not a crash', async () => {
  backendReply = () => [503, { detail: 'the Atlassian integration is not configured (FW_ATLASSIAN_SECRET)' }];
  const res = await invoke('load');
  assert.deepEqual(res, { ok: false, error: 'the Atlassian integration is not configured (FW_ATLASSIAN_SECRET)', status: 503 });
});

test('Rovo actions take the issue from the input or the context', async () => {
  backendReply = () => [200, { items: [{ issue_key: 'HW-1' }] }];
  await rovoReview({ issueKey: ' hw-1 ', context: { cloudId: 'c1' } });
  assert.deepEqual(calls.at(-1).body, { cloud_id: 'c1', issue_keys: ['HW-1'] });
  await rovoReview({ context: { cloudId: 'c1', jira: { issueKey: 'HW-7' } } });
  assert.deepEqual(calls.at(-1).body, { cloud_id: 'c1', issue_keys: ['HW-7'] });
  backendReply = () => [404, { detail: 'this issue is not synced yet' }];
  assert.deepEqual(await rovoStatus({ issueKey: 'HW-2', context: { cloudId: 'c1' } }), { error: 'HW-2 has no WireEmbedd design linked.' });
});
