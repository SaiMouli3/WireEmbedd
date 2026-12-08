import React, { useCallback, useEffect, useRef, useState } from 'react';
import ForgeReconciler, {
  Badge, Box, Button, EmptyState, Heading, Image, Inline, Link, LoadingButton, Lozenge, SectionMessage, Spinner, Stack, Text, xcss,
} from '@forge/react';
import { invoke } from '@forge/bridge';

const POLL_MS = 8000;
const COLUMN_LOOK = {
  none: 'default', generating: 'inprogress', attention: 'removed', checks: 'moved', done: 'success',
};
const JIRA_LOOK = { new: 'default', indeterminate: 'inprogress', done: 'success' };

const columnStyle = xcss({ backgroundColor: 'color.background.neutral', borderRadius: 'border.radius.200', padding: 'space.100', minHeight: '240px', width: '200px' });
const cardStyle = xcss({
  backgroundColor: 'elevation.surface.raised', boxShadow: 'elevation.shadow.raised', borderRadius: 'border.radius.200', padding: 'space.150',
});

function counts(c) {
  if (!c) return null;
  const parts = [c.passed && `${c.passed} passed`, c.failed && `${c.failed} failed`, (c.unknown || c.awaiting) && `${(c.unknown || 0) + (c.awaiting || 0)} to check`];
  return parts.filter(Boolean).join(' · ') || null;
}

function Card({ card, column, ready, busy, onGenerate }) {
  const canGenerate = ready && (column === 'none' || column === 'attention');
  return (
    <Box xcss={cardStyle}>
      <Stack space="space.100">
        <Inline spread="space-between" alignBlock="center">
          <Link href={`/browse/${card.key}`}>{card.key}</Link>
          {card.jiraStatus ? <Lozenge appearance={JIRA_LOOK[card.jiraCategory] || 'default'}>{card.jiraStatus}</Lozenge> : null}
        </Inline>
        <Text>{card.title}</Text>
        {card.previewUrl ? <Image src={card.previewUrl} alt={`Design preview for ${card.key}`} size="small" /> : null}
        {card.designVersion != null ? <Text size="small">Design v{card.designVersion}{counts(card.counts) ? ` · ${counts(card.counts)}` : ''}</Text> : null}
        {card.attention.map((a) => (
          <Text key={a.requirement} size="small">
            {a.stale ? 'Changed: ' : a.status === 'failed' ? 'Failed: ' : 'Check: '}{a.requirement}{a.detail ? ` (${a.detail})` : ''}
          </Text>
        ))}
        {card.assignee ? <Text size="small">Assignee: {card.assignee}</Text> : null}
        <Inline space="space.100" alignBlock="center">
          {canGenerate ? (
            <LoadingButton appearance={column === 'attention' ? 'warning' : 'primary'} isLoading={busy === card.key} isDisabled={Boolean(busy)}
              onClick={() => onGenerate(card.key)}>
              {column === 'attention' ? 'Revise design' : 'Generate design'}
            </LoadingButton>
          ) : null}
          {card.studioUrl ? <Link href={card.studioUrl} openNewTab>Open design</Link> : null}
        </Inline>
      </Stack>
    </Box>
  );
}

function App() {
  const [board, setBoard] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(null);
  const timer = useRef(null);

  const call = useCallback(async (name, payload) => {
    try {
      const res = await invoke(name, payload);
      if (res?.ok) {
        setBoard(res.data);
        setError(null);
      } else setError(res?.error || 'WireEmbedd did not answer.');
    } catch (e) {
      setError('The app could not reach its backend.');
    }
  }, []);

  useEffect(() => { call('board'); }, [call]);

  // while a design is generating, the board follows it
  useEffect(() => {
    clearTimeout(timer.current);
    if (board?.generating) timer.current = setTimeout(() => call('board'), POLL_MS);
    return () => clearTimeout(timer.current);
  }, [board, call]);

  const generate = async (issueKey) => {
    setBusy(issueKey);
    await call('boardGenerate', { issueKey });
    setBusy(null);
  };

  if (!board && !error) return <Spinner label="Loading the hardware board" />;
  return (
    <Stack space="space.200">
      <Inline spread="space-between" alignBlock="center">
        <Stack space="space.050">
          <Heading size="medium">{board ? `Prototypes in ${board.project}` : 'Prototypes'}</Heading>
          <Text>Every issue of this project, by where its WireEmbedd prototype (circuit board, enclosure and firmware) stands against its requirements.</Text>
        </Stack>
        <Button onClick={() => call('board')}>Refresh</Button>
      </Inline>
      {error ? <SectionMessage appearance="error" title="WireEmbedd"><Text>{error}</Text></SectionMessage> : null}
      {board && !board.generationReady ? (
        <SectionMessage appearance="information" title="Design generation is not configured">
          <Text>The WireEmbedd server has no model API key yet: the board shows requirements, but cannot generate designs.</Text>
        </SectionMessage>
      ) : null}
      {board && board.total === 0 ? (
        <EmptyState header="No issues yet" description="Create an issue with the device's requirements (sizes, connectors, firmware) and it appears here." />
      ) : null}
      {board && board.total > 0 ? (
        <Inline space="space.150" alignBlock="start" shouldWrap>
          {board.columns.map((col) => (
            <Box key={col.key} xcss={columnStyle}>
              <Stack space="space.100">
                <Inline space="space.075" alignBlock="center">
                  <Lozenge appearance={COLUMN_LOOK[col.key]} isBold>{col.title}</Lozenge>
                  <Badge>{col.cards.length}</Badge>
                </Inline>
                <Text size="small">{col.hint}</Text>
                {col.cards.map((card) => (
                  <Card key={card.key} card={card} column={col.key} ready={board.generationReady} busy={busy} onGenerate={generate} />
                ))}
              </Stack>
            </Box>
          ))}
        </Inline>
      ) : null}
    </Stack>
  );
}

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
