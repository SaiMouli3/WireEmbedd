import ResolverModule from '@forge/resolver';
import { BackendError, backend, comment, createPage, myName, projectIssues, readIssue, readPage, spaceIdForKey } from './backend.js';
import { buildBoard } from './board.js';
import { adfComment, cloudIdOf, pageIdFrom } from './text.js';

// ------------------------------------------------------------------ Jira issue panel
// the Forge bundler hands over the class; plain Node ESM (tests) hands over the CommonJS exports object
const Resolver = ResolverModule.default ?? ResolverModule;
const resolver = new Resolver();

const issueOf = (context) => {
  const key = context?.extension?.issue?.key;
  if (!key) throw new BackendError(400, 'Open this panel on a Jira issue.');
  return key;
};

// Every panel call answers {ok, data} or {ok: false, error}: the panel shows the error instead of a blank frame.
const safe = (fn) => async (req) => {
  try {
    return { ok: true, data: await fn(req) };
  } catch (e) {
    console.error(e);
    return { ok: false, error: e instanceof BackendError ? e.message : 'Something went wrong talking to WireEmbedd.', status: e.status || 500 };
  }
};

// The issue as it is now (and the specification as last read) goes to WireEmbedd, which re-parses the requirements.
async function sync(context, extra = {}, issueKey = issueOf(context)) {
  const issue = await readIssue(issueKey, 'user');
  return backend('sync', { cloud_id: context.cloudId, issue_key: issueKey, ...issue, ...extra });
}

resolver.define('load', safe(({ context }) => sync(context)));

resolver.define('status', safe(({ context }) => backend('status', { cloud_id: context.cloudId, issue_key: issueOf(context) })));

resolver.define('generate', safe(async ({ context, payload }) => {
  await sync(context);
  const started = await backend('generate', { cloud_id: context.cloudId, issue_key: issueOf(context), note: payload?.note || '' });
  const status = await backend('status', { cloud_id: context.cloudId, issue_key: issueOf(context) });
  return { ...status, started };
}));

resolver.define('linkSpec', safe(async ({ context, payload }) => {
  const pageId = pageIdFrom(payload?.ref);
  if (!pageId) throw new BackendError(400, 'Paste a Confluence page link or page id.');
  const spec = await readPage(pageId, 'user');
  return sync(context, { spec });
}));

resolver.define('refreshSpec', safe(async ({ context }) => {
  const st = await backend('status', { cloud_id: context.cloudId, issue_key: issueOf(context) });
  if (!st.spec?.page_id) throw new BackendError(400, 'No specification is linked yet.');
  return sync(context, { spec: await readPage(st.spec.page_id, 'user') });
}));

resolver.define('verify', safe(async ({ context, payload }) => backend('verify', {
  cloud_id: context.cloudId, issue_key: issueOf(context), requirement_id: payload.requirementId,
  by: await myName(), note: payload.note || '', undo: Boolean(payload.undo),
})));

resolver.define('publishReport', safe(async ({ context, payload }) => {
  const issueKey = issueOf(context);
  const rep = await backend('report', { cloud_id: context.cloudId, issue_key: issueKey });
  let spaceId = rep.space_id;
  let parentId = rep.parent_id;
  if (payload?.spaceKey) {
    spaceId = await spaceIdForKey(String(payload.spaceKey).trim().toUpperCase());
    parentId = null;
  }
  if (!spaceId) throw new BackendError(400, 'Link a Confluence specification first, or enter the key of the space to publish in.');
  const page = await createPage({ spaceId, parentId, title: rep.title, storage: rep.storage });
  await backend('report/published', { cloud_id: context.cloudId, issue_key: issueKey, page_id: page.page_id, url: page.url, design_version: rep.design_version });
  await comment(issueKey, adfComment(`WireEmbedd published the design report for design v${rep.design_version}.`, [], page.url ? { text: rep.title, href: page.url } : null));
  return { ...(await backend('status', { cloud_id: context.cloudId, issue_key: issueKey })), published: page };
}));

// ------------------------------------------------------------------ Jira project page: the hardware board
const projectOf = (context) => {
  const key = context?.extension?.project?.key;
  if (!key) throw new BackendError(400, 'Open this page from a Jira project.');
  return key;
};

async function board(context) {
  const issues = await projectIssues(projectOf(context));
  const review = issues.length ? await backend('review', { cloud_id: context.cloudId, issue_keys: issues.map((i) => i.key) }) : { items: [] };
  return { project: projectOf(context), ...buildBoard(issues, review) };
}

resolver.define('board', safe(({ context }) => board(context)));

// a card's Generate: the issue is read as it is now (tracking it if it was not yet), then designed
resolver.define('boardGenerate', safe(async ({ context, payload }) => {
  const issueKey = String(payload?.issueKey || '').toUpperCase();
  if (!issueKey.startsWith(`${projectOf(context)}-`)) throw new BackendError(400, 'That issue is not in this project.');
  await sync(context, {}, issueKey);
  await backend('generate', { cloud_id: context.cloudId, issue_key: issueKey, note: '' });
  return board(context);
}));

export const handler = resolver.getDefinitions();

// ------------------------------------------------------------------ trigger: a requirement changed in Jira
export async function onIssueUpdated(event, context) {
  const fields = (event?.changelog?.items || []).map((i) => i.field || i.fieldId);
  if (fields.length && !fields.some((f) => ['description', 'summary'].includes(String(f).toLowerCase()))) return;
  const issueKey = event?.issue?.key;
  const cloudId = cloudIdOf(event, context);
  if (!issueKey || !cloudId) return;
  try {
    const issue = await readIssue(issueKey, 'app');
    const res = await backend('sync', { cloud_id: cloudId, issue_key: issueKey, ...issue, only_existing: true });
    if (!res.tracked || !res.changed?.length || res.design_version == null) return;
    const lines = res.changed.map((c) => (c.change === 'changed' ? `${c.label} (was: ${c.was})` : `${c.label} (${c.change})`));
    const failing = res.review.rows.filter((r) => r.stale && r.status === 'failed').map((r) => `${r.requirement}: ${r.detail}`);
    await comment(issueKey, adfComment(
      `Requirements changed after design v${res.design_version} was generated, so its validation is stale:`,
      [...lines, ...failing.map((f) => `Current design fails: ${f}`)],
      res.studio_url ? { text: 'Generate a revised design from the WireEmbedd panel, or open the design', href: res.studio_url } : null,
    ));
  } catch (e) {
    console.error(`requirement sync for ${issueKey} failed`, e);
  }
}

// ------------------------------------------------------------------ Rovo actions
const rovoContext = (payload, context) => ({
  cloudId: cloudIdOf(payload?.context, payload, context),
  issueKey: (payload?.issueKey || payload?.context?.jira?.issueKey || '').trim().toUpperCase(),
});

export async function rovoReview(payload, context) {
  const { cloudId, issueKey } = rovoContext(payload, context);
  if (!cloudId) return { error: 'No site context.' };
  try {
    const res = await backend('review', { cloud_id: cloudId, issue_keys: issueKey ? [issueKey] : [] });
    if (!res.items.length) return { items: [], note: issueKey ? `${issueKey} has no WireEmbedd design linked.` : 'No issues are linked to WireEmbedd designs yet.' };
    return res;
  } catch (e) {
    return { error: e.message };
  }
}

export async function rovoStatus(payload, context) {
  const { cloudId, issueKey } = rovoContext(payload, context);
  if (!cloudId || !issueKey) return { error: 'Give an issue key, such as HW-12.' };
  try {
    const st = await backend('status', { cloud_id: cloudId, issue_key: issueKey });
    return {
      issue_key: st.issue_key, design_state: st.review.state, design_version: st.design_version, revision: st.revision,
      evidence: st.evidence, bill_of_materials: st.bom, requirements: st.review.rows, removed_requirements: st.review.removed,
      generation: st.job, specification: st.spec, reports: st.reports, studio_url: st.studio_url,
    };
  } catch (e) {
    return { error: e.status === 404 ? `${issueKey} has no WireEmbedd design linked.` : e.message };
  }
}
