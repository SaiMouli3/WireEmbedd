import React, { useCallback, useEffect, useRef, useState } from 'react';
import ForgeReconciler, {
  Box, Button, DynamicTable, Heading, Image, Inline, Link, Lozenge, ProgressBar, SectionMessage, Spinner, Stack, Text, Textfield,
} from '@forge/react';
import { invoke } from '@forge/bridge';

const POLL_MS = 5000;
const RESULT = {
  passed: { text: 'Passed', appearance: 'success' },
  failed: { text: 'Failed', appearance: 'removed' },
  unknown: { text: 'Not measured', appearance: 'default' },
  awaiting: { text: 'Awaiting verification', appearance: 'inprogress' },
};
const STATE = {
  current: { text: 'Design current', appearance: 'success' },
  stale: { text: 'Design outdated', appearance: 'moved' },
  none: { text: 'No design yet', appearance: 'default' },
};

const mm = (v) => (v == null ? '-' : `${Number(v).toFixed(1).replace(/\.0$/, '')}`);

function App() {
  const [st, setSt] = useState(null);
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState('load');
  const [specRef, setSpecRef] = useState('');
  const [spaceKey, setSpaceKey] = useState('');
  const [flash, setFlash] = useState(null);
  const timer = useRef(null);

  const call = useCallback(async (name, payload, label) => {
    setBusy(label || name);
    setError(null);
    try {
      const res = await invoke(name, payload);
      if (res?.ok) setSt(res.data);
      else setError(res?.error || 'WireEmbedd did not answer.');
      return res;
    } catch (e) {
      setError('The app could not reach its backend.');
      return null;
    } finally {
      setBusy(null);
    }
  }, []);

  useEffect(() => { call('load'); }, [call]);

  // while a design is generating, follow its progress; when it ends, re-sync so the table reflects the new design
  const running = Boolean(st?.job?.running);
  useEffect(() => {
    clearTimeout(timer.current);
    if (!running) return undefined;
    timer.current = setTimeout(async () => {
      const res = await invoke('status');
      if (res?.ok) {
        if (!res.data.job?.running) await call('load');
        else setSt(res.data);
      }
    }, POLL_MS);
    return () => clearTimeout(timer.current);
  }, [running, st, call]);

  if (busy === 'load' && !st) return <Inline space="space.100" alignBlock="center"><Spinner size="small" /><Text>Loading WireEmbedd design…</Text></Inline>;

  const review = st?.review;
  const state = STATE[review?.state || 'none'];
  const hasDesign = st?.design_version != null;
  const lastJob = st?.job;

  const verify = (id, undo) => call('verify', { requirementId: id, undo }, `verify-${id}`);

  const rows = (review?.rows || []).map((r) => ({
    key: r.id,
    isHighlighted: r.stale || r.status === 'failed',
    cells: [
      { key: 'req', content: (
        <Stack space="space.025">
          <Text>{r.requirement}</Text>
          {r.was ? <Text size="small" color="color.text.subtle">Was: {r.was}</Text> : null}
        </Stack>
      ) },
      { key: 'result', content: (
        <Inline space="space.050" shouldWrap>
          <Lozenge appearance={RESULT[r.status].appearance}>{RESULT[r.status].text}</Lozenge>
          {r.stale ? <Lozenge appearance="moved">Stale</Lozenge> : null}
        </Inline>
      ) },
      { key: 'evidence', content: <Text size="small">{r.detail}</Text> },
      { key: 'source', content: <Text size="small">{r.source === 'confluence' ? 'Spec' : 'Issue'}</Text> },
      { key: 'act', content: ['hw_test', 'manual'].includes(r.id.startsWith('m_') ? 'manual' : r.id) && hasDesign ? (
        r.status === 'passed'
          ? <Button appearance="subtle" spacing="compact" isDisabled={!!busy} onClick={() => verify(r.id, true)}>Undo</Button>
          : <Button spacing="compact" isDisabled={!!busy} onClick={() => verify(r.id, false)}>Mark verified</Button>
      ) : '' },
    ],
  }));

  return (
    <Stack space="space.200">
      <Inline spread="space-between" alignBlock="center" shouldWrap>
        <Inline space="space.100" alignBlock="center">
          <Lozenge appearance={state.appearance} isBold>{state.text}</Lozenge>
          {hasDesign ? <Text size="small">Design v{st.design_version}{st.revision ? ` · revision ${st.revision}` : ''}</Text> : null}
        </Inline>
        {st?.studio_url ? <Link href={st.studio_url} openNewTab>Open in WireEmbedd</Link> : null}
      </Inline>

      {error ? <SectionMessage appearance="error" title="WireEmbedd"><Text>{error}</Text></SectionMessage> : null}
      {flash ? <SectionMessage appearance="success"><Text>{flash}</Text></SectionMessage> : null}

      {running ? (
        <Stack space="space.075">
          <Text>Generating the board, enclosure and firmware: {lastJob.stage || 'starting'} ({lastJob.elapsed_s}s)</Text>
          <ProgressBar isIndeterminate ariaLabel="Design in progress" />
        </Stack>
      ) : null}
      {!running && lastJob && ['failed', 'cancelled'].includes(lastJob.status) ? (
        <SectionMessage appearance="warning" title="The last generation did not finish">
          <Text>{lastJob.summary || 'It stopped before producing a design.'}</Text>
        </SectionMessage>
      ) : null}

      {review?.state === 'stale' ? (
        <SectionMessage appearance="warning" title="Requirements changed after this design was generated">
          <Text>The rows marked Stale were re-checked against the new requirement. Generate a revised design to bring it up to date.</Text>
        </SectionMessage>
      ) : null}

      {st?.preview_url ? <Image src={st.preview_url} alt="Preview of the generated design" size="large" /> : null}

      {hasDesign && st.evidence ? (
        <Inline space="space.200" shouldWrap>
          {st.evidence.enclosure_mm ? <Text size="small">Enclosure {st.evidence.enclosure_mm.map(mm).join(' × ')} mm</Text> : null}
          {st.evidence.board_mm ? <Text size="small">Board {st.evidence.board_mm.map(mm).join(' × ')} mm</Text> : null}
          {st.bom?.length ? <Text size="small">{st.bom.length} parts</Text> : null}
        </Inline>
      ) : null}

      <Stack space="space.100">
        <Heading as="h4">Requirements and evidence</Heading>
        {rows.length ? (
          <DynamicTable
            head={{ cells: [
              { key: 'req', content: 'Requirement' }, { key: 'result', content: 'Result' }, { key: 'evidence', content: 'Evidence' },
              { key: 'source', content: 'From' }, { key: 'act', content: '' },
            ] }}
            rows={rows}
          />
        ) : (
          <Text>No measurable requirements found yet. Write them in the issue description, for example "Maximum enclosure width: 65 mm",
            "USB connector must be accessible", "Firmware must compile", or link a Confluence specification.</Text>
        )}
        {review?.removed?.length ? <Text size="small">Removed since the design: {review.removed.map((r) => r.label).join(', ')}</Text> : null}
      </Stack>

      <Inline space="space.100" shouldWrap>
        <Button appearance="primary" isDisabled={!!busy || running} onClick={async () => {
          setFlash(null);
          const res = await call('generate', {}, 'generate');
          if (res?.ok && res.data.started && !res.data.started.started) setFlash(res.data.started.reason);
        }}>
          {busy === 'generate' ? 'Starting…' : review?.state === 'stale' ? 'Generate revised design' : hasDesign ? 'Regenerate design' : 'Generate design'}
        </Button>
        <Button isDisabled={!!busy} onClick={() => call('load', undefined, 'refresh')}>{busy === 'refresh' ? 'Refreshing…' : 'Refresh'}</Button>
      </Inline>

      <Stack space="space.100">
        <Heading as="h4">Confluence</Heading>
        {st?.spec?.page_id ? (
          <Inline space="space.100" alignBlock="center" shouldWrap>
            <Text>Specification:</Text>
            {st.spec.url ? <Link href={st.spec.url} openNewTab>{st.spec.title || st.spec.page_id}</Link> : <Text>{st.spec.title}</Text>}
            <Button spacing="compact" isDisabled={!!busy} onClick={() => call('refreshSpec', undefined, 'spec')}>{busy === 'spec' ? 'Reading…' : 'Re-import'}</Button>
          </Inline>
        ) : (
          <Inline space="space.100" alignBlock="end" shouldWrap>
            <Box xcss={{ width: '320px' }}>
              <Textfield placeholder="Confluence specification link or page id" value={specRef} onChange={(e) => setSpecRef(e.target.value)} />
            </Box>
            <Button isDisabled={!!busy || !specRef.trim()} onClick={async () => { const r = await call('linkSpec', { ref: specRef }, 'spec'); if (r?.ok) setSpecRef(''); }}>
              {busy === 'spec' ? 'Importing…' : 'Import specification'}
            </Button>
          </Inline>
        )}
        {hasDesign ? (
          <Inline space="space.100" alignBlock="end" shouldWrap>
            {!st?.spec?.space_id ? (
              <Box xcss={{ width: '160px' }}>
                <Textfield placeholder="Space key" value={spaceKey} onChange={(e) => setSpaceKey(e.target.value)} />
              </Box>
            ) : null}
            <Button isDisabled={!!busy || running || (!st?.spec?.space_id && !spaceKey.trim())} onClick={async () => {
              setFlash(null);
              const r = await call('publishReport', spaceKey.trim() ? { spaceKey } : {}, 'publish');
              if (r?.ok) setFlash('Design report published to Confluence.');
            }}>
              {busy === 'publish' ? 'Publishing…' : 'Publish design report'}
            </Button>
          </Inline>
        ) : null}
        {st?.reports?.length ? (
          <Stack space="space.050">
            {st.reports.slice(-3).reverse().map((r) => (
              <Link key={r.page_id} href={r.url} openNewTab>{`Report for design v${r.design_version ?? '?'}`}</Link>
            ))}
          </Stack>
        ) : null}
      </Stack>
    </Stack>
  );
}

ForgeReconciler.render(
  <React.StrictMode>
    <App />
  </React.StrictMode>,
);
