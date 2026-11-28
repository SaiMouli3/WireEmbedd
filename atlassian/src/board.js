// The project's hardware board: every Jira issue of the project, in a column by where its WireEmbedd design stands.

export const COLUMNS = [
  { key: 'none', title: 'No design', hint: 'Generate a design from the issue requirements' },
  { key: 'generating', title: 'Generating', hint: 'WireEmbedd is designing it now' },
  { key: 'attention', title: 'Needs attention', hint: 'A requirement failed, or changed after the design' },
  { key: 'checks', title: 'Needs checks', hint: 'Not measured yet, or a person must verify' },
  { key: 'done', title: 'Meets requirements', hint: 'Every requirement passed' },
];

// `item`: the issue's entry from WireEmbedd's review (undefined when the issue was never opened in the panel)
export function columnOf(item) {
  if (!item) return 'none';
  if (item.generating) return 'generating';
  if (item.design_state === 'none') return 'none';
  const c = item.counts || {};
  if (item.design_state === 'stale' || c.failed > 0) return 'attention';
  if (c.awaiting > 0 || c.unknown > 0) return 'checks';
  return 'done';
}

// Jira's issues (search/jql) merged with WireEmbedd's review into the columns, issues in Jira's order within each
export function buildBoard(issues, review) {
  const byKey = Object.fromEntries((review?.items || []).map((i) => [i.issue_key, i]));
  const cards = issues.map((issue) => {
    const item = byKey[issue.key];
    return {
      key: issue.key,
      title: issue.fields?.summary || item?.title || '',
      jiraStatus: issue.fields?.status?.name || '',
      jiraCategory: issue.fields?.status?.statusCategory?.key || '',
      assignee: issue.fields?.assignee?.displayName || '',
      column: columnOf(item),
      tracked: Boolean(item),
      designVersion: item?.design_version ?? null,
      counts: item?.counts || null,
      attention: (item?.needs_attention || []).slice(0, 3),
      previewUrl: item?.preview_url || null,
      studioUrl: item?.studio_url || null,
    };
  });
  return {
    columns: COLUMNS.map((c) => ({ ...c, cards: cards.filter((card) => card.column === c.key) })),
    total: cards.length,
    generating: cards.some((c) => c.column === 'generating'),
    generationReady: Boolean(review?.generation_ready),
  };
}
