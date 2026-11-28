// The WireEmbedd server, Jira and Confluence as the Forge functions use them.
import { asApp, asUser, fetch, route } from '@forge/api';
import { adfToText, storageToText } from './text.js';

export class BackendError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

export async function backend(path, body) {
  const base = (process.env.WIREEMBEDD_URL || '').replace(/\/$/, '');
  const secret = process.env.WIREEMBEDD_SECRET;
  if (!base || !secret) throw new BackendError(503, 'WireEmbedd is not configured: set WIREEMBEDD_URL and WIREEMBEDD_SECRET with forge variables set.');
  const res = await fetch(`${base}/api/atlassian/${path}`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', Authorization: `Bearer ${secret}` },
    body: JSON.stringify(body),
  });
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch { data = null; }
  if (!res.ok) {
    const detail = data?.detail;
    throw new BackendError(res.status, typeof detail === 'string' ? detail : `WireEmbedd answered ${res.status}`);
  }
  return data;
}

// asUser in the panel (the viewer's permissions), asApp in the trigger and Rovo actions.
const as = (who) => (who === 'user' ? asUser() : asApp());

export async function readIssue(issueKey, who = 'user') {
  const res = await as(who).requestJira(route`/rest/api/3/issue/${issueKey}?fields=summary,description`, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new BackendError(res.status, `Jira could not read ${issueKey} (${res.status})`);
  const issue = await res.json();
  return { title: issue.fields?.summary || '', text: adfToText(issue.fields?.description) };
}

// the project's issues, most recently updated first, as the viewer may see them
export async function projectIssues(projectKey, max = 50) {
  const jql = `project = "${projectKey}" ORDER BY updated DESC`;
  const res = await asUser().requestJira(route`/rest/api/3/search/jql?jql=${jql}&fields=summary,status,assignee&maxResults=${max}`,
    { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new BackendError(res.status, `Jira could not list the issues of ${projectKey} (${res.status})`);
  return (await res.json()).issues || [];
}

export async function comment(issueKey, body) {
  const res = await asApp().requestJira(route`/rest/api/3/issue/${issueKey}/comment`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ body }),
  });
  if (!res.ok) console.warn(`comment on ${issueKey} failed: ${res.status} ${await res.text()}`);
}

export async function readPage(pageId, who = 'user') {
  const res = await as(who).requestConfluence(route`/wiki/api/v2/pages/${pageId}?body-format=storage`, { headers: { Accept: 'application/json' } });
  if (res.status === 404) throw new BackendError(404, `Confluence page ${pageId} was not found, or you cannot view it.`);
  if (!res.ok) throw new BackendError(res.status, `Confluence could not read page ${pageId} (${res.status})`);
  const p = await res.json();
  const url = p._links?.base && p._links?.webui ? `${p._links.base}${p._links.webui}` : '';
  return { page_id: String(p.id), title: p.title || '', space_id: String(p.spaceId || ''), url, text: storageToText(p.body?.storage?.value) };
}

export async function spaceIdForKey(key) {
  const res = await asUser().requestConfluence(route`/wiki/api/v2/spaces?keys=${key}`, { headers: { Accept: 'application/json' } });
  if (!res.ok) throw new BackendError(res.status, `Confluence could not find space ${key} (${res.status})`);
  const id = (await res.json()).results?.[0]?.id;
  if (!id) throw new BackendError(404, `There is no Confluence space with key ${key}, or you cannot view it.`);
  return String(id);
}

export async function createPage({ spaceId, parentId, title, storage }) {
  const post = (t, parent) => asUser().requestConfluence(route`/wiki/api/v2/pages`, {
    method: 'POST',
    headers: { Accept: 'application/json', 'Content-Type': 'application/json' },
    body: JSON.stringify({ spaceId, status: 'current', title: t, ...(parent ? { parentId: parent } : {}), body: { representation: 'storage', value: storage } }),
  });
  let res = await post(title, parentId);
  if (res.status === 400 || res.status === 409) {
    // a page of that title exists in the space already (a report published twice): keep both, stamped
    res = await post(`${title} (${new Date().toISOString().slice(0, 16).replace('T', ' ')} UTC)`, parentId);
  }
  if (!res.ok) throw new BackendError(res.status, `Confluence did not create the page (${res.status}): ${(await res.text()).slice(0, 300)}`);
  const p = await res.json();
  return { page_id: String(p.id), url: p._links?.base && p._links?.webui ? `${p._links.base}${p._links.webui}` : '' };
}

export async function myName() {
  const res = await asUser().requestJira(route`/rest/api/3/myself`, { headers: { Accept: 'application/json' } });
  return res.ok ? (await res.json()).displayName || '' : '';
}
