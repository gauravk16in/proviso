/**
 * Proviso Ask's native DOM ports of Beautiful UI's MIT chat primitives.
 * Copyright (c) 2026 Shane Levine for adapted portions. See docs/BEAUTIFUL-UI.md.
 * All contract and policy text is rendered with textContent.
 */
import { mountPublisher, type CitedSentence, type CitedSource, type ToolCallItem } from '../../frontend/publisher-mount';
import { renderSourcePassage } from './source-passage.js';
import { reviewerPanel, type SavedReview, type ReviewChange } from './ask-review';

type Matter = 'atlas' | 'consultant';
type Timing = 'entered_date' | 'after_retention';
type Fact = 'true' | 'false' | 'unknown';
type AtlasFacts = {
  deletion_document: string; retention_document: string; same_party: Fact; same_records: Fact;
  written_hold: Fact; termination_on: string | null; planned_on: string | null;
};
type NdaFacts = Record<'need_to_know' | 'undertaking_signed' | 'includes_source_code' | 'prior_written_consent', Fact>;
export type SourceDocument = {id: string; title: string; revision?: string; sha256: string; pdf?: boolean; kind?: 'deletion' | 'retention'};
type SourceNode = {key: string; span_id: number; text: string; start: number; end: number; page?: number};
type UploadedRevision = {matter_id: string; matter_name: string; document_id: string; revision: number; name: string; digest: string};
type Comparison = {amendment: UploadedRevision; reviewOn: string};
export type UploadedPassage = {key: string; id: number; start: number; end: number; text: string; page: number};
export type UploadedReview = {
  kind: 'uploaded_review'; document: SourceDocument; summary: string; suggestions: string[]; review_id?: string;
  groups: {label: string; section: string | null; passages: UploadedPassage[]; document?: SourceDocument | null; policy?: boolean}[];
  limitations: string[]; links?: {from: string; to: string; relation: string}[];
  grounded?: {status: 'answer' | 'insufficient'; statements: {text: string; kind: 'contract' | 'policy'; evidence: number[]}[]};
};
type Evidence = {document: SourceDocument; node: SourceNode};
type PolicyFinding = {rule: string; scope: string; action: string; guidance: string};
type PolicySnapshot = {revision: number; snapshot_id: string};
type Selection = {matter: 'atlas'; deletion_document: string; retention_document: string} | {matter: 'consultant'} | {matter: 'uploaded'; upload: UploadedRevision; comparison?: Comparison; policy?: UploadedRevision};
type Bootstrap = {
  demo: boolean;
  atlas: {title: string; example_facts: AtlasFacts; documents: SourceDocument[]; prompts: string[]};
  consultant: {title: string; example_facts: NdaFacts; documents: SourceDocument[]; prompts: string[]};
};
type Conflict = {
  status: 'no_conflict' | 'possible_conflict' | 'incompatible'; summary: string;
  proposed_action: {date: string | null; headline: string; detail: string} | null;
  missing: {field: string; question: string}[]; implications: string[];
  deletion_due: string | null; retain_through: string | null;
  schedules: {document: SourceDocument; kind: 'deletion' | 'retention'; graph_source: string;
    obligation: Evidence; dependencies: {relationship: string; evidence: Evidence}[]}[];
};
type Receipt = {
  receipt_id: string; facts: NdaFacts; document: SourceDocument;
  result: {status: 'blocked' | 'unknown' | 'met'; consequence: string; anchor: string;
    exact_evidence: Record<string, SourceNode>;
    findings: {label: string; state: string; detail: string; citations: string[]}[]};
  team_policy?: {snapshot: PolicySnapshot; findings: PolicyFinding[]};
};
type Versions = {
  before: SourceDocument; after: SourceDocument;
  changes: {title: string; kind: string; before: Evidence | null; after: Evidence | null}[];
  impacts: {decision: string; status: string; detail: string}[];
};
type Card =
  | UploadedReview
  | {kind: 'conflict'; facts: AtlasFacts; timing: Timing; result: Conflict}
  | {kind: 'what_if'; focus: 'contract' | 'policy'; result: {receipt: Receipt; graph_source: string; policy_error?: string}}
  | {kind: 'versions'; result: Versions}
  | {kind: 'clarification'; text: string; suggestions: string[]};
type UploadedInput = {
  message: string; previous_question: string;
  amendment?: {document_id: string; revision: number} | null; review_on?: string | null;
  policy?: {document_id: string; revision: number} | null;
  chat?: boolean; earlier_questions?: string[];
};
type Turn = {uploadedInput?: UploadedInput; review?: SavedReview; id: number; question: string; pending: boolean; card?: Card; error?: string; request?: AbortController};
type Thread = {
  savedReviewId?: string; id: number; sample: boolean; timing: Timing;
  atlas: AtlasFacts; nda: NdaFacts; turns: Turn[]; working: boolean;
} & ({matter: Matter; upload?: never} | {matter: 'uploaded'; upload: UploadedRevision; comparison?: Comparison; policy?: UploadedRevision});

const $ = <T extends HTMLElement = HTMLElement>(id: string) => document.getElementById(id) as T;
function make<K extends keyof HTMLElementTagNameMap>(tag: K, cls = '', content?: string) {
  const node = document.createElement(tag);
  if (cls) node.className = cls;
  if (content !== undefined) node.textContent = content;
  return node;
}
function button(text: string, cls: string, action: () => void) {
  const item = make('button', cls, text);
  item.type = 'button';
  item.onclick = action;
  return item;
}
function link(text: string, path: string) {
  const item = make('a', 'ask-light', text);
  item.href = path;
  item.target = '_blank';
  item.rel = 'noopener';
  return item;
}
async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(path, init);
  if (response.status === 204) return undefined as T;
  const payload = await response.json();
  if (!response.ok) throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Check the selected facts and try again.');
  return payload as T;
}
function post<T>(path: string, content: unknown, signal?: AbortSignal) {
  return api<T>(path, {method: 'POST', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(content), signal});
}

const chatMode = document.body.dataset.chat;
const chatDrawer = $<HTMLDialogElement>('chat-documents');
const chatFile = $<HTMLInputElement>('chat-file');
const chatAttach = $<HTMLButtonElement>('chat-attach');
const chatLibrary = $<HTMLButtonElement>('chat-library');
const chatNew = $<HTMLButtonElement>('chat-new');
let chatReady = false;
let attaching = false;
let drawerOrigin: HTMLElement | null = null;
type AttachmentKind = 'document' | 'amendment' | 'revision' | 'policy';
let attachmentKind: AttachmentKind = 'document';
const matterSelect = $<HTMLSelectElement>('ask-matter');
const deletionSelect = $<HTMLSelectElement>('ask-deletion-doc');
const sourceOptions = $<HTMLButtonElement>('ask-source-options');
const commandOptions = $<HTMLButtonElement>('ask-command-options');
const amendmentOptions = $<HTMLButtonElement>('ask-amendment-options');
const amendmentForm = $<HTMLFormElement>('ask-amendment-form');
const amendmentSelect = $<HTMLSelectElement>('ask-amendment');
const reviewDate = $<HTMLInputElement>('ask-review-date');
const palette = $('ask-palette');
const paletteList = $('ask-palette-options');
type PaletteKind = 'sources' | 'actions';
let paletteKind: PaletteKind | null = null;
const log = $('ask-log');
const toolbar = $('ask-composer');
let draft = '';
const mounts = new Map<number, {article: HTMLElement; details: HTMLElement; view: ReturnType<typeof mountPublisher>}>();
const reader = $<HTMLDialogElement>('ask-reader');
const workspaceMenu = $<HTMLDetailsElement>('ask-workspace');
const threads: Thread[] = [];
const uploads = new Map<string, UploadedRevision>();
const uploadedPrompts = [
  'When may confidential information be disclosed?',
  'Do confidentiality obligations survive termination?',
  'What is excluded from confidential information?',
];
let config: Bootstrap;
let active: Thread | undefined;
let nextId = 0;
let fieldId = 0;
let preparing = false;
let readerOrigin: HTMLButtonElement | null = null;
let readerRequest = 0;

const atlasLabels = {
  same_party: 'Do both schedules bind Nova Services?',
  same_records: 'Are the same export records in scope and in the Atlas archive?',
  written_hold: 'Did Northwind give a written retention instruction?',
};
const ndaLabels = {
  need_to_know: 'The consultant needs to know',
  undertaking_signed: 'The consultant signed the undertaking',
  includes_source_code: 'The disclosure includes source code',
  prior_written_consent: 'The discloser gave prior written consent',
};
const atlasStatus = {no_conflict: 'No conflict', possible_conflict: 'Possible conflict', incompatible: 'Evidenced incompatibility'};
const ndaStatus = {met: 'Cited conditions met', blocked: 'Conditions outstanding', unknown: 'Open questions'};
const findingStatus: Record<string, string> = {met: 'Met', blocked: 'Outstanding', unknown: 'Unknown', inapplicable: 'Outside scope'};
const unknownNda: NdaFacts = {
  need_to_know: 'unknown', undertaking_signed: 'unknown', includes_source_code: 'unknown', prior_written_consent: 'unknown',
};

function selection(matter: Matter, facts: AtlasFacts): Extract<Selection, {matter: Matter}> {
  return matter === 'atlas'
    ? {matter, deletion_document: facts.deletion_document, retention_document: facts.retention_document}
    : {matter};
}
function uploadKey(upload: UploadedRevision) {
  return upload.document_id + ':' + upload.revision;
}

function uploadPath(upload: UploadedRevision) {
  return '/api/private/matters/' + upload.matter_id + '/documents/' + upload.document_id + '/versions/' + upload.revision;
}

function threadSelection(thread: Thread, facts = thread.atlas): Selection {
  return thread.matter === 'uploaded' ? {matter: 'uploaded', upload: thread.upload, comparison: thread.comparison, policy: thread.policy} : selection(thread.matter, facts);
}

function threadTitle(thread: Thread) {
  return thread.matter === 'uploaded' ? thread.upload.name : config[thread.matter].title;
}

function promptsFor(thread: Thread) {
  return thread.matter === 'uploaded' ? uploadedPrompts : config[thread.matter].prompts;
}

function displayDate(value: string) {
  const date = new Date(value + 'T12:00:00Z');
  return Number.isNaN(date.getTime()) ? value : new Intl.DateTimeFormat('en-US', {
    year: 'numeric', month: 'short', day: 'numeric', timeZone: 'UTC',
  }).format(date);
}
function setControls() {
  const disabled = !active || active.working;
  deletionSelect.disabled = Boolean(disabled);
  sourceOptions.disabled = Boolean(disabled);
  commandOptions.disabled = Boolean(disabled);
  amendmentOptions.disabled = Boolean(disabled);
  $<HTMLButtonElement>('ask-unknown').disabled = Boolean(disabled);
  $<HTMLButtonElement>('ask-prepare').disabled = Boolean(disabled) || preparing;
  if (chatMode) {
    chatAttach.disabled = chatNew.disabled = chatLibrary.disabled = !chatReady || attaching || Boolean(active?.working);
    const unavailable = active?.matter !== 'uploaded';
    $('chat-what-if').hidden = unavailable;
    $<HTMLButtonElement>('chat-what-if').disabled = Boolean(active?.working);
    for (const id of ['chat-revise', 'chat-original', 'chat-policy-panel', 'chat-saved-panel']) {
      $(id).hidden = unavailable;
    }
    if (active?.matter === 'uploaded') {
      $<HTMLAnchorElement>('chat-original').href = uploadPath(active.upload) + '/original';
      $('chat-policy-clear').hidden = !active.policy;
      $('chat-policy-status').textContent = active.policy ? active.policy.name + ' · r' + active.policy.revision : '';
    }
  }
}

function selectedDocuments(thread: Thread): SourceDocument[] {
  if (thread.matter === 'uploaded') {
    return [thread.upload, ...(thread.comparison ? [thread.comparison.amendment] : []), ...(thread.policy ? [thread.policy] : [])].map(upload =>
      ({id: upload.document_id, title: upload.name, revision: String(upload.revision), sha256: upload.digest}));
  }
  return config[thread.matter].documents.filter(doc => thread.matter === 'consultant' ||
    [thread.atlas.deletion_document, thread.atlas.retention_document].includes(doc.id));
}

function renderRail() {
  if (!active) return;
  const thread = active;
  const title = threadTitle(thread);
  $('ask-matter-caption').textContent = thread.matter === 'uploaded'
    ? (chatMode ? thread.upload.name : thread.upload.matter_name + ' · Private matter') : title + ' · Illustrative matter';
  $('ask-composer-matter').textContent = title;
  matterSelect.value = thread.matter === 'uploaded' ? uploadKey(thread.upload) : thread.matter;
  amendmentOptions.hidden = thread.matter !== 'uploaded';
  $('ask-amendment-panel').hidden = thread.matter !== 'uploaded';
  amendmentOptions.textContent = thread.matter === 'uploaded' && thread.comparison ? 'Amendment selected' : 'Compare amendment';
  $('ask-unknown').hidden = thread.matter === 'uploaded';
  $('ask-prepare').hidden = thread.matter === 'uploaded' || config.demo;
  $('ask-graph-mode').textContent = thread.matter === 'uploaded' ? 'Local document review' : config.demo ? 'Local demo' : 'Local HydraDB';
  $('ask-schedule-select').hidden = thread.matter !== 'atlas';
  deletionSelect.value = thread.atlas.deletion_document;
  const docs = selectedDocuments(thread);
  $('ask-scope-count').textContent = String(docs.length);
  $('ask-documents').replaceChildren(...docs.map(doc => make('li', '', doc.title + ' · r' + doc.revision)));
  $('ask-unknown').textContent = thread.sample ? 'Start from unknown facts' : 'Load example facts';
  $('ask-thread-case').textContent = thread.matter === 'uploaded'
    ? thread.comparison
      ? 'NDA r' + thread.upload.revision + ' · Amendment r' + thread.comparison.amendment.revision +
        (thread.comparison.reviewOn ? ' · ' + displayDate(thread.comparison.reviewOn) : '')
      : 'Revision ' + thread.upload.revision
    : thread.timing === 'after_retention'
    ? 'Scenario timing · after retention'
    : thread.matter === 'atlas' && thread.atlas.planned_on
      ? (thread.sample ? 'Example scenario · ' : 'Planned deletion · ') + displayDate(thread.atlas.planned_on)
      : thread.sample ? 'Example scenario facts' : 'Selected scenario facts';

  $('ask-threads').replaceChildren(...threads.slice().reverse().map(item => {
    const topic = item.turns[0]?.question ?? threadTitle(item);
    const label = item.matter === 'uploaded' && item.comparison
      ? item.comparison.amendment.name + ' · ' + topic : topic;
    const row = button(label.length > 44 ? label.slice(0, 43) + '…' : label, 'ask-thread-link', () => showThread(item, true));
    row.title = label;
    row.setAttribute('aria-current', String(item === thread));
    row.setAttribute('aria-pressed', String(item === thread));
    return row;
  }));
}

function composerInput() {
  return log.querySelector<HTMLTextAreaElement>('[data-current] [data-composer] textarea');
}

function focusDraft() {
  composerInput()?.focus({preventScroll: true});
}

function renderComparisonSelection(thread: Thread) {
  if (thread.matter !== 'uploaded') return;
  const options = [...uploads.values()].filter(upload =>
    upload.matter_id === thread.upload.matter_id && upload.document_id !== thread.upload.document_id
    && upload.document_id !== thread.policy?.document_id);
  const placeholder = make('option', '', 'Choose an amendment');
  placeholder.value = '';
  placeholder.disabled = true;
  amendmentSelect.replaceChildren(placeholder, ...options.map(upload => {
    const option = make('option', '', upload.name + ' · r' + upload.revision);
    option.value = uploadKey(upload);
    return option;
  }));
  amendmentSelect.value = thread.comparison ? uploadKey(thread.comparison.amendment) : '';
  reviewDate.value = thread.comparison?.reviewOn ?? '';
  $('ask-clear-amendment').hidden = !thread.comparison;
  const uploadLink = $('ask-amendment-upload') as HTMLAnchorElement;
  uploadLink.href = '/?' + new URLSearchParams({view: 'contracts', matter: thread.upload.matter_id});
  uploadLink.hidden = Boolean(chatMode) || options.length > 0;
  amendmentForm.querySelector<HTMLButtonElement>('button[type=submit]')!.disabled = !options.length;
  $('ask-amendment-status').textContent = options.length || chatMode ? '' : 'Upload the amendment as a separate document in this matter.';
}

function updateThreadAddress(thread: Thread) {
  const url = new URL(location.href);
  if (thread.matter === 'uploaded') {
    url.searchParams.set('matter', thread.upload.matter_id);
    url.searchParams.set('document', thread.upload.document_id);
    url.searchParams.set('revision', String(thread.upload.revision));
  } else if (url.searchParams.has('document')) {
    for (const key of ['matter', 'document', 'revision']) url.searchParams.delete(key);
  }
  if (thread.matter === 'uploaded' && thread.comparison) {
    url.searchParams.set('amendment', uploadKey(thread.comparison.amendment));
    if (thread.comparison.reviewOn) url.searchParams.set('review_on', thread.comparison.reviewOn);
    else url.searchParams.delete('review_on');
  } else {
    url.searchParams.delete('amendment');
    url.searchParams.delete('review_on');
  }
  if (thread.matter === 'uploaded' && thread.policy) url.searchParams.set('policy', uploadKey(thread.policy));
  else url.searchParams.delete('policy');
  if (thread.savedReviewId) url.searchParams.set('review', thread.savedReviewId);
  else url.searchParams.delete('review');
  history.replaceState(null, '', url);
}

function showThread(thread: Thread, focus: boolean) {
  active = thread;
  updateThreadAddress(thread);
  renderComparisonSelection(thread);
  $('ask-new').removeAttribute('disabled');
  workspaceMenu.open = false;
  if (chatDrawer.open) chatDrawer.close();
  if (chatMode) {
    $('ask-title').textContent = 'Ask about your documents';
    sourceOptions.hidden = commandOptions.hidden = false;
    drawerOrigin = null;
  }
  if (reader.open) reader.close();
  $('ask-context-status').textContent = '';
  draft = '';
  closePalette();
  $('ask-intro').hidden = thread.turns.length > 0;
  $('ask-intro').textContent = thread.matter === 'uploaded'
    ? thread.comparison
      ? 'Ask how the amendment affects this NDA. Open either document’s citations to check the wording.'
      : chatMode === 'hosted'
        ? 'Ask about this document. Your question and selected excerpts are sent to Gemini.'
        : 'Ask about this revision. Open any citation to check the exact wording.'
    : 'Check a decision against the selected contracts. Open any citation to see the exact wording.';
  $('ask-starts').replaceChildren(...(thread.turns.length ? [] : promptsFor(thread).map(prompt =>
    button(prompt, 'ask-prompt', () => suggest(prompt)))));
  for (const entry of mounts.values()) entry.view.unmount();
  mounts.clear();
  log.replaceChildren();
  const last = thread.turns.at(-1);
  if (last) for (const turn of thread.turns) renderTurn(thread, turn, turn === last, true);
  else renderTurn(thread, undefined, true);
  renderRail();
  setControls();
  if (focus) {
    window.scrollTo({top: 0});
    focusDraft();
  }
}

function newThread(scope: Matter | UploadedRevision, focus = true, comparison?: Comparison, saved?: SavedReview, policy?: UploadedRevision) {
  const thread: Thread = {
    ...(typeof scope === 'string' ? {matter: scope} : {matter: 'uploaded', upload: scope, comparison, policy} as const),
    id: ++nextId, timing: 'entered_date', sample: true, working: false, turns: [],
    atlas: {...config.atlas.example_facts}, nda: {...config.consultant.example_facts},
  };
  if (saved) {
    thread.savedReviewId = saved.id;
    thread.turns.push({
      id: ++nextId, question: saved.snapshot.question, pending: false, review: saved,
      card: {...saved.snapshot.answer, review_id: saved.id},
    });
  }
  threads.push(thread);
  showThread(thread, focus);
}

function suggest(prompt: string) {
  if (!active || active.working) return;
  draft = prompt;
  closePalette();
  renderTurn(active, active.turns.at(-1), true);
  focusDraft();
}

function answerFor(card?: Card) {
  const evidence = new Map<string, (scope: Selection, origin: HTMLButtonElement) => void>();
  const sources: CitedSource[] = [];
  const answer: CitedSentence[] = [];
  const calls: ToolCallItem[] = [];
  const cite = (proof: Evidence, label: string, section = sectionLabel(proof.node), domain = proof.document.title,
    nodes = [proof.node]) => {
    const end = nodes.at(-1);
    const range = end && end.key !== proof.node.key ? '-through-' + end.key : '';
    const id = proof.document.id + '-' + proof.node.key + range;
    if (!evidence.has(id)) {
      evidence.set(id, (scope, origin) => void openSource(proof.document, scope, origin, proof.node, nodes.slice(1)));
      sources.push({id, title: label + (section ? ' §' + section : ''), domain});
    }
    return id;
  };
  if (card?.kind === 'conflict') {
    const {result, timing, facts} = card;
    const [deletion, retention] = result.schedules.map(schedule => cite(schedule.obligation,
      schedule.kind === 'deletion' ? 'Deletion schedule' : 'Retention schedule'));
    const action = result.proposed_action;
    const date = action?.date ? displayDate(action.date) : undefined;
    const consequence = action?.detail ?? result.summary;
    const detail = result.deletion_due ? consequence.replace(result.deletion_due, displayDate(result.deletion_due)) : consequence;
    answer.push({text: `${action?.headline ?? atlasStatus[result.status]}.${date ? ' Proposed deletion: ' + date + '.' : ''} ${detail}`,
      cite: action?.headline === 'Retention still applies' ? [retention] : [deletion, retention]});
    if (result.deletion_due && result.retain_through && facts.same_party === 'true' &&
        facts.same_records === 'true' && facts.written_hold === 'false') {
      answer.push({text: 'Deletion is due ' + displayDate(result.deletion_due) + '.', cite: [deletion]},
        {text: 'Retain through ' + displayDate(result.retain_through) + '.', cite: [retention]});
    }
    if (timing === 'after_retention') answer.push({text: 'Same schedules and applicability facts. Only the proposed date changed.'});
    for (const schedule of result.schedules) {
      calls.push({id: schedule.document.id, tool: 'read_contract', done: 'Verified ' + schedule.kind + ' dependencies',
        detail: schedule.document.title, result: schedule.dependencies.length + ' links', state: 'output-available'});
    }
  } else if (card?.kind === 'what_if') {
    const {receipt} = card.result;
    const result = receipt.result;
    const contractCitation = (key: string, label: string) => cite(
      {document: receipt.document, node: result.exact_evidence[key]}, label, undefined, 'Contract · ' + receipt.document.title,
    );
    if (card.focus === 'policy') {
      const policy = receipt.team_policy;
      if (policy) {
        answer.push({text: 'Team policy · Team playbook revision ' + policy.snapshot.revision + '\n'});
        for (const item of policy.findings) {
          const id = 'playbook-' + policy.snapshot.snapshot_id + '-' + item.rule;
          evidence.set(id, (_scope, origin) => openPolicySource(policy.snapshot, item, origin));
          sources.push({id, title: policyRuleLabel(item), domain: 'Team playbook · Revision ' + policy.snapshot.revision});
          answer.push({text: item.guidance, cite: [id]});
        }
        if (!policy.findings.length) answer.push({text: 'No team policy rules apply to these facts.'});
      } else {
        answer.push({text: card.result.policy_error ?? 'Team policy is unavailable for this receipt.'});
      }
      answer.push({text: '\n\n'});
    }
    answer.push({text: 'Contract requirements\nThe NDA permits disclosure to professional consultants subject to §4.',
      cite: [contractCitation(result.anchor, 'Consultant permission')]});
    answer.push({
      text: 'The consultant must need the information for the proposed transaction.',
      cite: [contractCitation('s8', 'Legitimate need to know')],
    }, {
      text: 'The recipient must obtain a written confidentiality undertaking before disclosure.',
      cite: [contractCitation('s9', 'Written confidentiality undertaking')],
    }, {
      text: 'Source-code disclosure to consultants requires prior written consent from the discloser.',
      cite: [contractCitation('s11', contractRuleLabel('s11', 'Prior written consent'))],
    });
    answer.push({text: '\n\n' + ndaStatus[result.status] + (result.status === 'met' ? ' on the stated facts.' : '\n')});
    for (const finding of result.findings) {
      if (finding.state !== 'unknown' && finding.state !== 'blocked') continue;
      const refs = finding.citations.map(key => contractCitation(key, contractRuleLabel(key, finding.label)));
      answer.push({text: finding.detail, cite: refs});
    }
  } else if (card?.kind === 'versions') {
    const result = card.result;
    const override = result.changes.find(change => change.title === 'Source-code override');
    const refs = [];
    if (override?.before) refs.push(cite(override.before, 'Earlier source-code override'));
    if (override?.after) refs.push(cite(override.after, 'Revised source-code override'));
    const impact = result.impacts.find(item => item.status === 'Requires new facts');
    answer.push({text: `Consultant NDA revision comparison, ${result.before.revision} to ${result.after.revision}. ${impact?.detail ?? ''}`, cite: refs});
  } else if (card?.kind === 'uploaded_review') {
    const groupRefs = card.groups.map(group => {
      const document = group.document ?? card.document;
      const pages = new Map<number, SourceNode[]>();
      for (const passage of group.passages) {
        const nodes = pages.get(passage.page) ?? [];
        nodes.push({...passage, span_id: passage.id});
        pages.set(passage.page, nodes);
      }
      return [...pages.entries()].map(([page, nodes]) => cite(
        {document, node: nodes[0]},
        group.label,
        (group.section ? group.section : ''),
        document.title + (document.pdf ? ' · Page ' + page : ''),
        nodes,
      ));
    });
    if (card.grounded) {
      if (card.grounded.status === 'insufficient') answer.push({text: 'The available evidence leaves this question unresolved.'});
      for (const kind of ['contract', 'policy'] as const) {
        const items = card.grounded.statements.filter(item => item.kind === kind);
        if (!items.length) continue;
        answer.push({text: (answer.length ? '\n\n' : '') + (kind === 'contract' ? 'Contract' : 'Team policy') + '\n'});
        for (const item of items) answer.push({
          text: item.text, cite: [...new Set(item.evidence.flatMap(number => groupRefs[number - 1] ?? []))],
        });
      }
    } else {
      answer.push({text: card.summary});
      for (const [index, group] of card.groups.entries()) {
        const section = group.section ? ' §' + group.section : '';
        answer.push({
          text: '\n\n' + group.label + section + '. “' + group.passages.map(passage => passage.text.trim()).join(' ') + '”',
          cite: groupRefs[index],
        });
      }
    }
    for (const limitation of card.limitations) answer.push({text: '\n\n' + limitation});
  } else if (card?.kind === 'clarification') {
    answer.push({text: card.text});
  }
  return {answer, sources, evidence, calls};
}

function renderTurn(thread: Thread, turn: Turn | undefined, current: boolean, renderDetails = false) {
  const id = turn?.id ?? 0;
  let entry = mounts.get(id);
  if (!entry) {
    const article = make('article', 'ask-turn');
    const mount = make('div', 'ask-publisher-mount');
    const supplemental = make('div', 'ask-review-details');
    article.append(mount, supplemental);
    log.append(article);
    entry = {article, details: supplemental, view: mountPublisher(mount)};
    mounts.set(id, entry);
  }
  entry.article.toggleAttribute('data-uploaded', thread.matter === 'uploaded');
  if (current) {
    log.querySelector('[data-current]')?.removeAttribute('data-current');
    entry.article.setAttribute('data-current', '');
  }
  const result = answerFor(turn?.card);
  const scope = threadSelection(thread, turn?.card?.kind === 'conflict' ? turn.card.facts : thread.atlas);
  entry.view.render({
    status: turn ? (turn.pending ? 'reading' : 'done') : 'idle',
    prompt: turn?.question,
    sources: result.sources,
    answer: turn?.error ? [{text: turn.error}] : result.answer,
    calls: result.calls,
    answerNote: turn?.card?.kind === 'uploaded_review'
      ? turn.card.grounded ? 'Gemini draft · Check cited evidence'
        : chatMode ? 'Selected document evidence'
        : thread.matter === 'uploaded' && thread.comparison ? 'Local review · NDA and amendment' : 'Local review · Selected document revision'
      : turn?.card && turn.card.kind !== 'clarification' ? 'Local review · Illustrative contracts' : undefined,
    placeholder: 'Ask a question', followUpPlaceholder: 'Ask a follow-up',
    value: current ? draft : '', disabled: !current,
    onValueChange: current ? updateDraft : undefined,
    onSubmit: current ? message => {
      if (active !== thread || thread.working || readPrefix()) return;
      draft = '';
      closePalette();
      void send(thread, message);
    } : undefined,
    onStop: current && turn?.pending && turn.request ? () => turn.request?.abort() : undefined,
    onEvidence: (source, origin) => {
      if (active !== thread) return;
      const proof = result.evidence.get(source.id);
      proof?.(scope, origin);
    },
  });
  const input = current ? composerInput() : null;
  if (input) input.maxLength = 1200;
  if (renderDetails) {
    const card = turn?.card;
    if (!card) entry.details.replaceChildren();
    else if (card.kind === 'conflict') entry.details.replaceChildren(conflictCard(thread, card));
    else if (card.kind === 'what_if') entry.details.replaceChildren(whatIfCard(thread, card));
    else if (card.kind === 'versions') entry.details.replaceChildren(versionsCard(card));
    else if (card.kind === 'uploaded_review' && turn && scope.matter === 'uploaded') {
      const matterId = scope.upload.matter_id;
      const reviews = '/api/private/matters/' + matterId + '/reviews';
      const panel = reviewerPanel({
        initial: turn.review,
        save: async () => {
          if (turn.review) return turn.review;
          if (!turn.uploadedInput || !card.review_id) throw new Error('Run the question again before saving this review.');
          const record = await post<SavedReview>(uploadPath(scope.upload) + '/reviews', {
            ...turn.uploadedInput, review_id: card.review_id,
          });
          turn.review = record;
          return record;
        },
        change: async (finding: number, change: ReviewChange) => {
          if (!turn.review) throw new Error('Open the saved review before editing.');
          const record = await api<SavedReview>(reviews + '/' + turn.review.id + '/findings/' + finding, {
            method: 'PUT', headers: {'Content-Type': 'application/json'}, body: JSON.stringify(change),
          });
          turn.review = record;
          return record;
        },
        openSource: (source, trigger) => {
          if (active === thread) void openSource(source.document, scope, trigger, {
            ...source.passage, span_id: source.passage.id,
          });
        },
        reviewUrl: record => reviewAddress(matterId, record.id),
        reportUrl: record => reviews + '/' + record.id + '/report' + (chatMode ? '?view=chat' : ''),
      });
      const paths = card.links?.length ? [evidencePaths(card, scope)] : [];
      entry.details.replaceChildren(...paths, panel, ...card.suggestions.map(item => button(item, 'ask-prompt', () => suggest(item))));
    } else entry.details.replaceChildren(...card.suggestions.map(item => button(item, 'ask-prompt', () => suggest(item))));
  }
  return entry.article;
}

function evidencePaths(card: UploadedReview, scope: Selection) {
  const panel = details('Clause links');
  panel.className = 'ask-card ask-tool-disclosure';
  for (const path of card.links ?? []) {
    const line = make('p', 'ask-clause-path');
    for (const [index, section] of [path.from, path.to].entries()) {
      if (index) line.append(make('span', '', path.relation.toLowerCase().replaceAll('_', ' ') + ' →'));
      const group = card.groups.find(item => item.section === section && !item.document);
      const passage = group?.passages[0];
      if (!passage) {
        line.append(make('span', '', '§' + section));
        continue;
      }
      const trigger = button('§' + section, 'ask-cite', () => void openSource(card.document, scope, trigger,
        {...passage, span_id: passage.id}));
      line.append(trigger);
    }
    panel.append(line);
  }
  return panel;
}

function updateTurn(thread: Thread, turn: Turn) {
  if (active !== thread) return;
  const idle = mounts.get(0);
  if (idle) {
    idle.view.unmount();
    idle.article.remove();
    mounts.delete(0);
  }
  const row = renderTurn(thread, turn, true, true);
  $('ask-intro').hidden = true;
  $('ask-starts').replaceChildren();
  renderRail();
  setControls();
  if (thread.turns.length > 1) row.scrollIntoView({block: 'start'});
}

async function send(thread: Thread, message: string, update?: {atlas?: AtlasFacts; nda?: NdaFacts; timing?: Timing}) {
  if (active !== thread || thread.working) return;
  const request = new AbortController();
  const turn: Turn = {id: ++nextId, question: message, pending: true, request};
  const previousQuestion = thread.turns.findLast(item => item.card?.kind === 'uploaded_review' && item.card.groups.length)?.question;
  const prior = thread.turns.some(item => item.card?.kind === 'conflict'
    && item.card.facts.deletion_document === thread.atlas.deletion_document
    && item.card.facts.retention_document === thread.atlas.retention_document);
  const operation = update ? 'recalculate' : 'question';
  const payload = thread.matter === 'atlas'
    ? {matter: 'atlas', message, facts: update?.atlas ?? thread.atlas, operation, prior_check: prior, timing: update?.timing ?? thread.timing}
    : {matter: 'consultant', message, facts: update?.nda ?? thread.nda, operation};
  if (thread.matter === 'uploaded') {
    turn.uploadedInput = {
      ...(chatMode ? {chat: true, earlier_questions: thread.turns.filter(item => item.card?.kind === 'uploaded_review')
        .slice(-4).map(item => item.question)} : {}),
      message, previous_question: previousQuestion ?? '',
      ...(thread.comparison ? {
        amendment: {document_id: thread.comparison.amendment.document_id, revision: thread.comparison.amendment.revision},
        review_on: thread.comparison.reviewOn || null,
      } : {}),
      ...(thread.policy ? {policy: {document_id: thread.policy.document_id, revision: thread.policy.revision}} : {}),
    };
  }
  thread.working = true;
  thread.turns.push(turn);
  updateTurn(thread, turn);
  try {
    const card = thread.matter === 'uploaded'
      ? await post<Card>(uploadPath(thread.upload) + '/ask', turn.uploadedInput, request.signal)
      : await post<Card>('/api/ask/turn', payload, request.signal);
    turn.card = card;
    if (card.kind === 'conflict') {
      thread.atlas = card.facts;
      thread.timing = card.timing;
    }
    if (card.kind === 'what_if') thread.nda = card.result.receipt.facts;
    if (update) thread.sample = false;
  } catch (error) {
    turn.error = request.signal.aborted ? 'Check stopped.' : error instanceof Error ? error.message : String(error);
    if (request.signal.aborted && !update && active === thread) draft = message;
  } finally {
    thread.working = false;
    turn.pending = false;
    updateTurn(thread, turn);
    if (active === thread) focusDraft();
  }
}

function details(label: string) {
  const item = make('details');
  item.append(make('summary', '', label));
  return item;
}
function sectionLabel(node: SourceNode) {
  return node.text.trimStart().match(/^§?\s*(\d+(?:\.\d+)*)(?:\.\s|\s)/)?.[1];
}
function citation(proof: Evidence, scope: Selection, name: string) {
  const section = sectionLabel(proof.node);
  const label = name + (section ? ' §' + section : '');
  const source = button(label + ' ↗', 'ask-cite', () => void openSource(proof.document, scope, source, proof.node));
  source.title = proof.document.title;
  return source;
}
function appendDependencies(body: HTMLElement, result: Conflict, scope: Selection) {
  const audit = details('Clause paths · ' + result.schedules.reduce((count, s) => count + s.dependencies.length, 0) + ' verified links');
  audit.classList.add('ask-tool-disclosure');
  for (const schedule of result.schedules) {
    const row = make('div', 'ask-tool-row');
    row.append(make('h4', '', schedule.document.title));
    const links = make('div', 'ask-citations');
    for (const dependency of schedule.dependencies) {
      links.append(citation(dependency.evidence, scope,
        dependency.relationship === 'SUBJECT_TO' ? 'Scope clause' : 'Exception clause'));
    }
    row.append(links);
    audit.append(row);
  }
  audit.append(make('p', 'ask-card-meta', result.schedules[0]?.graph_source));
  body.append(audit);
}

function conflictCard(thread: Thread, data: Extract<Card, {kind: 'conflict'}>) {
  const {result, timing, facts} = data;
  const answer = make('section', 'ask-card ask-conflict-card');
  const scope = selection('atlas', facts);
  const action = result.proposed_action;
  if (timing !== 'after_retention') {
    const next = make('div', 'ask-card-tools');
    const question = 'What if the retention period has ended?';
    next.append(button(question, 'ask-prompt', () => void send(thread, question)));
    answer.append(next);
  }
  appendDependencies(answer, result, scope);
  const follow = details('Consequences and facts');
  const otherImplications = result.implications.filter(item => item !== action?.detail);
  if (otherImplications.length) {
    const list = make('ul', 'ask-implications');
    for (const item of otherImplications) list.append(make('li', '', item));
    follow.append(list);
  }
  if (result.missing.length) {
    follow.open = true;
    follow.append(make('h4', '', 'Confirm these facts'));
    const list = make('ul', 'ask-implications');
    for (const fact of result.missing) list.append(make('li', '', fact.question));
    follow.append(list);
  }
  follow.append(conflictForm(thread, facts));
  answer.append(follow);
  return answer;
}

function optionField(label: string, name: string, value: string, choices: [string, string][]) {
  const field = make('div', 'ask-fact-field');
  const caption = make('label', '', label);
  const input = make('select');
  input.name = name;
  input.id = 'ask-fact-' + ++fieldId;
  caption.htmlFor = input.id;
  for (const [key, title] of choices) {
    const option = make('option', '', title);
    option.value = key;
    input.append(option);
  }
  input.value = value;
  field.append(caption, input);
  return field;
}
function dateField(label: string, name: string, value: string | null) {
  const field = make('div', 'ask-fact-field');
  const caption = make('label', '', label);
  const input = make('input');
  input.type = 'date';
  input.name = name;
  input.id = 'ask-fact-' + ++fieldId;
  caption.htmlFor = input.id;
  input.value = value ?? '';
  field.append(caption, input);
  return field;
}
function conflictForm(thread: Thread, facts: AtlasFacts) {
  const form = make('form');
  const fields = make('div', 'ask-facts');
  const docs = config.atlas.documents;
  fields.append(
    optionField('Deletion schedule', 'deletion_document', facts.deletion_document,
      docs.filter(d => d.kind === 'deletion').map(d => [d.id, d.title])),
    optionField('Retention schedule', 'retention_document', facts.retention_document,
      docs.filter(d => d.kind === 'retention').map(d => [d.id, d.title])),
    dateField('Common termination date', 'termination_on', facts.termination_on),
    dateField('Planned deletion date', 'planned_on', facts.planned_on),
  );
  for (const [key, label] of Object.entries(atlasLabels)) {
    fields.append(optionField(label, key, facts[key as keyof typeof atlasLabels], [['unknown', 'Unknown'], ['true', 'Yes'], ['false', 'No']]));
  }
  const apply = make('button', 'ask-primary', 'Update Atlas facts');
  apply.type = 'submit';
  form.append(fields, apply);
  form.onsubmit = event => {
    event.preventDefault();
    const changes = Object.fromEntries(new FormData(form)) as AtlasFacts;
    changes.termination_on ||= null;
    changes.planned_on ||= null;
    void send(thread, 'Update the Atlas facts', {atlas: changes, timing: 'entered_date'});
  };
  return form;
}

function policyRuleLabel(item: PolicyFinding) {
  return item.action.charAt(0).toUpperCase() + item.action.slice(1) + ' · ' + item.scope;
}

function contractRuleLabel(key: string, fallback: string) {
  if (key === 's11') return 'Source-code consent rule';
  if (key === 's11q1') return 'Exact consent wording';
  return fallback;
}

function whatIfCard(thread: Thread, data: Extract<Card, {kind: 'what_if'}>) {
  const {receipt, policy_error} = data.result;
  const result = receipt.result;
  const body = make('section', 'ask-card ask-what-if-card');
  const scope = selection('consultant', thread.atlas);
  const proof = (key: string): Evidence => ({document: receipt.document, node: result.exact_evidence[key]});
  const team = details('Team policy');
  team.open = data.focus === 'policy';
  const policy = receipt.team_policy;
  if (policy) {
    team.append(make('p', 'ask-card-meta', 'Playbook revision ' + policy.snapshot.revision));
    for (const item of policy.findings) {
      const trigger = button('Open playbook rule ↗', 'ask-cite', () => openPolicySource(policy.snapshot, item, trigger));
      team.append(make('h4', '', policyRuleLabel(item)), make('p', '', item.guidance), trigger);
    }
    if (!policy.findings.length) team.append(make('p', '', 'No team preferences apply to these facts.'));
  } else team.append(make('p', '', policy_error ?? 'Contract-only receipt'));
  const findings = details('Contract conditions and citations');
  findings.classList.add('ask-tool-disclosure');
  for (const finding of result.findings) {
    const clause = make('section', 'ask-clause');
    clause.append(make('h4', '', finding.label + ' · ' + findingStatus[finding.state]), make('p', '', finding.detail));
    const cites = make('div', 'ask-citations');
    for (const key of finding.citations) cites.append(citation(proof(key), scope, contractRuleLabel(key, 'Open clause')));
    clause.append(cites);
    findings.append(clause);
  }
  findings.append(make('p', 'ask-card-meta', data.result.graph_source));

  const edit = details('What-if circumstances');
  const form = make('form');
  const fields = make('div', 'ask-facts');
  for (const [key, label] of Object.entries(ndaLabels)) {
    fields.append(optionField(label, key, receipt.facts[key as keyof NdaFacts], [['unknown','Unknown'], ['true','True'], ['false','False']]));
  }
  const apply = make('button', 'ask-primary', 'Update What-if facts');
  apply.type = 'submit';
  form.append(fields, apply);
  form.onsubmit = event => {
    event.preventDefault();
    void send(thread, 'Update the What-if facts', {nda: Object.fromEntries(new FormData(form)) as NdaFacts});
  };
  edit.append(form);

  const tools = details('Decision receipt');
  const tool = make('div', 'ask-card-tools');
  const download = button('Export receipt', 'ask-tool-chip', () => exportReceipt(receipt));
  download.disabled = Boolean(policy_error);
  const fileInput = make('input');
  fileInput.type = 'file';
  fileInput.accept = '.json,application/json';
  fileInput.hidden = true;
  fileInput.onchange = () => {
    const file = fileInput.files?.[0];
    fileInput.value = '';
    if (file) void replayReceipt(thread, file);
  };
  tool.append(download, button('Replay receipt', 'ask-tool-chip', () => fileInput.click()), fileInput,
    link('Edit playbook ↗', '/?view=what-if'));
  tools.append(tool);
  body.append(findings, edit, team, tools);
  return body;
}

function versionsCard(data: Extract<Card, {kind: 'versions'}>) {
  const result = data.result;
  const body = make('section', 'ask-card');
  const scope: Selection = {matter: 'consultant'};
  // DiffTable's fixed columns and per-row change pills map to immutable revisions.
  const table = make('table', 'ask-diff-table');
  table.setAttribute('role', 'table');
  table.append(make('caption', 'visually-hidden', 'Exact wording by revision'));
  const head = table.createTHead();
  head.setAttribute('role', 'rowgroup');
  const heading = head.insertRow();
  heading.setAttribute('role', 'row');
  for (const [side, doc] of [['Before', result.before], ['After', result.after]] as const) {
    const column = make('th', 'primitive-table-cell', side + ' · r' + doc.revision);
    column.scope = 'col';
    column.setAttribute('role', 'columnheader');
    column.title = doc.title;
    heading.append(column);
  }
  for (const change of result.changes) {
    const group = table.createTBody();
    group.dataset.change = change.kind;
    group.setAttribute('role', 'rowgroup');
    const label = make('th', 'primitive-table-cell');
    label.scope = 'rowgroup';
    label.colSpan = 2;
    label.append(change.title, make('span', 'ask-change-pill', change.kind));
    label.setAttribute('role', 'rowheader');
    const title = group.insertRow();
    title.setAttribute('role', 'row');
    title.append(label);
    const wording = group.insertRow();
    wording.setAttribute('role', 'row');
    for (const [side, proof] of [['Before', change.before], ['After', change.after]] as const) {
      const cell = wording.insertCell();
      cell.className = 'primitive-table-cell';
      cell.setAttribute('role', 'cell');
      const column = make('span', 'ask-diff-side', side + ' · r' + (side === 'Before' ? result.before.revision : result.after.revision));
      column.setAttribute('aria-hidden', 'true');
      cell.append(column);
      if (proof) cell.append(make('blockquote', '', proof.node.text),
        citation(proof, scope, 'Open ' + side.toLowerCase() + ' source'));
      else cell.append(make('span', 'ask-card-meta', 'No matching clause'));
    }
  }
  const impact = details('Decision impact');
  for (const item of result.impacts) {
    impact.append(make('h4', '', item.decision + ' · ' + item.status), make('p', '', item.detail));
  }
  const more = make('div', 'ask-card-tools');
  more.append(link('Open full comparison ↗', '/?view=matter'));
  const comparison = details('Compare exact wording');
  comparison.append(table, more);
  body.append(comparison, impact);
  return body;
}

function openPolicySource(snapshot: PolicySnapshot, rule: PolicyFinding, origin: HTMLButtonElement) {
  readerRequest++;
  readerOrigin = origin;
  $('ask-source-title').textContent = 'Team playbook';
  $('ask-source-meta').textContent = 'Revision ' + snapshot.revision + ' · ' + snapshot.snapshot_id.slice(0, 12);
  const body = $('ask-source-body');
  if (!reader.open) reader.showModal();
  const span = {id: 0, text: rule.guidance, start: 0, end: Array.from(rule.guidance).length};
  renderSourcePassage(body, [span], {...span, span_id: 0});
  body.prepend(make('p', 'ask-card-meta', policyRuleLabel(rule)));
}

async function openSource(sourceDocument: SourceDocument, scope: Selection, origin: HTMLButtonElement | null, expected?: SourceNode, continuation: SourceNode[] = []) {
  const request = ++readerRequest;
  readerOrigin = origin;
  const sourceBody = $('ask-source-body');
  $('ask-source-title').textContent = sourceDocument.title;
  $('ask-source-meta').textContent = 'Revision ' + (sourceDocument.revision ?? '1') + ' · ' + sourceDocument.sha256.slice(0, 12);
  sourceBody.replaceChildren(make('p', '', 'Opening the cited revision…'));
  if (!reader.open) reader.showModal();
  $('ask-reader-close').focus({preventScroll: true});
  try {
    type SourceResponse = {evidence: Evidence; spans: {id: number; text: string; start: number; end: number}[]; page?: number};
    const citedUpload = scope.matter === 'uploaded'
      ? [scope.upload, scope.comparison?.amendment, scope.policy].find(upload => upload &&
        upload.document_id === sourceDocument.id && String(upload.revision) === sourceDocument.revision && upload.digest === sourceDocument.sha256)
      : undefined;
    if (scope.matter === 'uploaded' && !citedUpload) throw new Error('The cited revision is outside this comparison.');
    const source = citedUpload
      ? await api<SourceResponse>(uploadPath(citedUpload) + '/source/' + (expected?.key ?? 'first'))
      : await post<SourceResponse>(
        '/api/ask/source', {selection: scope, document_id: sourceDocument.id, key: expected?.key ?? 's0'},
      );
    if (readerRequest !== request || !reader.open) return;
    const node = source.evidence.node;
    if (source.evidence.document.id !== sourceDocument.id || source.evidence.document.sha256 !== sourceDocument.sha256 ||
        (expected && (node.start !== expected.start || node.end !== expected.end || node.text !== expected.text)) ||
        (scope.matter === 'uploaded' && (source.evidence.document.revision !== sourceDocument.revision ||
          (expected && (node.key !== expected.key || node.page !== expected.page)) ||
          continuation.some(item => item.page !== node.page || item.key !== 'p' + node.page + 's' + item.span_id)))) {
      throw new Error('The cited source revision could not be verified.');
    }
    if (source.page) $('ask-source-meta').prepend('Page ' + source.page + ' · ');
    renderSourcePassage(sourceBody, source.spans, [node, ...continuation]);
  } catch (error) {
    if (request === readerRequest && reader.open) sourceBody.replaceChildren(make('p', 'ask-error', (error as Error).message));
  }
}

function exportReceipt(receipt: Receipt) {
  const blob = new Blob([JSON.stringify(receipt, null, 2) + '\n'], {type: 'application/json'});
  const url = URL.createObjectURL(blob);
  const anchor = make('a');
  anchor.href = url;
  anchor.download = 'proviso-receipt-' + receipt.receipt_id.slice(0, 12) + '.json';
  anchor.click();
  window.setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function replayReceipt(thread: Thread, file: File) {
  if (active !== thread || thread.working) return;
  const turn: Turn = {id: ++nextId, question: 'Replay a decision receipt', pending: true};
  thread.working = true;
  thread.turns.push(turn);
  updateTurn(thread, turn);
  try {
    if (file.size > 32 * 1024) throw new Error('Choose a Proviso receipt of 32 KB or smaller.');
    const card = await api<Extract<Card, {kind: 'what_if'}>>('/api/ask/receipt', {
      method: 'POST', headers: {'Content-Type': 'application/json'}, body: await file.text(),
    });
    turn.card = card;
    thread.nda = card.result.receipt.facts;
    thread.sample = false;
  } catch (error) {
    turn.error = (error as Error).message;
  } finally {
    thread.working = false;
    turn.pending = false;
    updateTurn(thread, turn);
    if (active === thread) focusDraft();
  }
}

$('ask-reader-close').onclick = () => reader.close();
reader.addEventListener('close', () => {
  // Native dialog close events are queued. A different citation may have opened since then.
  if (reader.open) return;
  readerRequest++;
  if (readerOrigin?.isConnected) readerOrigin.focus({preventScroll: true});
  else focusDraft();
  readerOrigin = null;
});
$('ask-new').onclick = () => newThread(
  active?.upload ?? (active?.matter === 'consultant' ? 'consultant' : 'atlas'),
  true,
  active?.matter === 'uploaded' ? active.comparison : undefined,
);
amendmentOptions.onclick = () => {
  if (active?.matter !== 'uploaded') return;
  closePalette();
  if (chatMode) openChatDrawer(amendmentOptions);
  else workspaceMenu.open = true;
  amendmentSelect.focus();
};
amendmentForm.onsubmit = event => {
  event.preventDefault();
  if (active?.matter !== 'uploaded' || active.working) return;
  const amendment = uploads.get(amendmentSelect.value);
  if (amendment) newThread(active.upload, true, {amendment, reviewOn: reviewDate.value}, undefined, active.policy);
};
$('ask-clear-amendment').onclick = () => {
  if (active?.matter === 'uploaded' && !active.working) newThread(active.upload, true, undefined, undefined, active.policy);
};
matterSelect.onchange = () => {
  const value = matterSelect.value;
  const upload = uploads.get(value);
  if (upload) newThread(upload);
  else if (value === 'atlas' || value === 'consultant') newThread(value);
};
deletionSelect.onchange = () => {
  if (!active || active.matter !== 'atlas' || active.working) return;
  active.atlas = {...active.atlas, deletion_document: deletionSelect.value};
  active.timing = 'entered_date';
  closePalette();
  $('ask-context-status').textContent = 'The next check will use the selected deletion schedule.';
  renderRail();
};
$('ask-unknown').onclick = () => {
  const thread = active;
  if (!thread || thread.matter === 'uploaded' || thread.working) return;
  if (thread.sample) {
    thread.atlas = {...thread.atlas, same_party: 'unknown', same_records: 'unknown', written_hold: 'unknown', termination_on: null, planned_on: null};
    thread.nda = {...unknownNda};
    thread.sample = false;
    $('ask-context-status').textContent = 'The next check will start from unknown facts.';
  } else {
    thread.atlas = {...config.atlas.example_facts, deletion_document: thread.atlas.deletion_document,
      retention_document: thread.atlas.retention_document};
    thread.nda = {...config.consultant.example_facts};
    thread.sample = true;
    $('ask-context-status').textContent = 'Illustrative example facts loaded.';
  }
  thread.timing = 'entered_date';
  renderRail();
};

$('ask-prepare').onclick = async () => {
  const thread = active;
  if (!thread || thread.matter === 'uploaded' || preparing || thread.working) return;
  preparing = true;
  setControls();
  $('ask-context-status').textContent = 'Preparing only the selected illustrative sources…';
  try {
    const result = await post<{mode: string}>('/api/ask/prepare', selection(thread.matter, thread.atlas));
    if (active === thread) $('ask-context-status').textContent = 'Sources ready · ' + result.mode;
  } catch (error) {
    if (active === thread) $('ask-context-status').textContent = (error as Error).message;
  } finally {
    preparing = false;
    setControls();
  }
};

// PromptBar: an anchored @ source and / action picker, selection via arrows or Enter.
function readPrefix() {
  return draft.match(/^\s*([@/])([^\n]*)$/);
}

function closePalette() {
  paletteKind = null;
  palette.hidden = true;
  sourceOptions.setAttribute('aria-expanded', 'false');
  commandOptions.setAttribute('aria-expanded', 'false');
}

function openPalette(kind: PaletteKind, query = '') {
  const thread = active;
  if (!thread || thread.working) return;
  const scope = threadSelection(thread);
  const items: {label: string; detail: string; choose: () => void}[] = kind === 'sources'
    ? selectedDocuments(thread).map(doc => ({
      label: doc.title, detail: 'Revision ' + doc.revision,
      choose: () => {
        if (readPrefix()) draft = '';
        closePalette();
        renderTurn(thread, thread.turns.at(-1), true);
        void openSource(doc, scope, sourceOptions);
      },
    }))
    : promptsFor(thread).map(prompt => ({label: prompt, detail: '', choose: () => suggest(prompt)}));
  if (kind === 'actions' && scope.matter === 'atlas' && thread.turns.some(turn => turn.card?.kind === 'conflict' &&
      turn.card.facts.deletion_document === scope.deletion_document && turn.card.facts.retention_document === scope.retention_document)) {
    const prompt = 'What if the retention period has ended?';
    items.push({label: prompt, detail: 'Uses the same schedules and facts', choose: () => suggest(prompt)});
  }
  $('ask-palette-title').textContent = kind === 'sources' ? 'Selected matter sources' : 'Supported questions';
  const rows = items.filter(item => item.label.toLowerCase().includes(query.trim().toLowerCase())).map(item => {
    const row = make('li');
    const action = button('', 'ask-palette-option', item.choose);
    action.append(make('span', '', item.label));
    if (item.detail) action.append(make('small', '', item.detail));
    row.append(action);
    return row;
  });
  paletteList.replaceChildren(...rows);
  $('ask-palette-empty').hidden = Boolean(rows.length);
  paletteKind = kind;
  palette.hidden = false;
  sourceOptions.setAttribute('aria-expanded', String(kind === 'sources'));
  commandOptions.setAttribute('aria-expanded', String(kind === 'actions'));
}

function togglePalette(kind: PaletteKind) {
  if (paletteKind === kind) closePalette();
  else openPalette(kind);
}
sourceOptions.onclick = () => togglePalette('sources');
commandOptions.onclick = () => togglePalette('actions');
function updateDraft(value: string) {
  const thread = active;
  if (!thread || thread.working) return;
  draft = value.slice(0, 1200);
  const prefix = readPrefix();
  if (prefix) openPalette(prefix[1] === '@' ? 'sources' : 'actions', prefix[2]);
  else closePalette();
  renderTurn(thread, thread.turns.at(-1), true);
}
function withinComposer(node: Node) {
  return toolbar.contains(node) || Boolean(composerInput()?.closest('form')?.contains(node));
}
document.addEventListener('keydown', event => {
  if (event.isComposing || !(event.target instanceof Node) || !withinComposer(event.target) || !paletteKind) return;
  const input = composerInput();
  if (event.key === 'Escape') {
    const origin = paletteKind === 'sources' ? sourceOptions : commandOptions;
    event.preventDefault();
    closePalette();
    if (event.target === input) focusDraft();
    else origin.focus();
    return;
  }
  if (event.key === 'ArrowDown' || event.key === 'ArrowUp') {
    const options = Array.from(paletteList.querySelectorAll('button'));
    if (!options.length) return;
    event.preventDefault();
    const current = options.findIndex(option => option === event.target);
    const step = event.key === 'ArrowDown' ? 1 : -1;
    options[current < 0 ? (step > 0 ? 0 : options.length - 1) : (current + options.length + step) % options.length].focus();
    return;
  }
  if (event.target === input && event.key === 'Enter' && !event.shiftKey && readPrefix()) {
    event.preventDefault();
    event.stopPropagation();
    paletteList.querySelector('button')?.click();
  }
}, true);
document.addEventListener('focusout', event => {
  if (event.target instanceof Node && withinComposer(event.target) && event.relatedTarget instanceof Node && !withinComposer(event.relatedTarget)) closePalette();
});
document.addEventListener('pointerdown', event => {
  if (!(event.target instanceof Node)) return;
  if (!withinComposer(event.target)) closePalette();
  if (!workspaceMenu.contains(event.target)) workspaceMenu.open = false;
});
workspaceMenu.addEventListener('keydown', event => {
  if (event.key !== 'Escape' || !workspaceMenu.open) return;
  workspaceMenu.open = false;
  workspaceMenu.querySelector('summary')?.focus();
});
function reviewAddress(matterId: string, reviewId: string) {
  const params = new URLSearchParams({matter: matterId, review: reviewId});
  if (chatMode === 'preview') params.set('view', 'chat');
  return '/?' + params;
}

function showBlankChat(notice = '', focus = false) {
  active = undefined;
  draft = '';
  if (chatDrawer.open) chatDrawer.close();
  const url = new URL(location.href);
  for (const key of ['matter', 'document', 'revision', 'amendment', 'review_on', 'review', 'policy']) url.searchParams.delete(key);
  history.replaceState(null, '', url);
  for (const entry of mounts.values()) entry.view.unmount();
  mounts.clear();
  log.replaceChildren();
  matterSelect.selectedIndex = -1;
  $('ask-context-status').textContent = '';
  $('ask-matter-caption').textContent = '';
  $('ask-title').textContent = 'Ask about your documents';
  $('ask-intro').textContent = chatMode === 'hosted'
    ? 'Attach a document to start. Your question and selected excerpts are sent to Gemini.'
    : 'Attach a PDF, TXT, or Markdown document to start.';
  $('ask-intro').hidden = false;
  $('ask-starts').replaceChildren();
  $('ask-thread-case').textContent = '';
  $('ask-amendment-panel').hidden = amendmentOptions.hidden = true;
  sourceOptions.hidden = commandOptions.hidden = true;
  setControls();
  setChatStatus(notice);
  if (focus) chatAttach.focus();
}

function setChatStatus(text: string) {
  $('chat-status').textContent = text;
  $('chat-drawer-status').textContent = text;
}

function registerUploads(revisions: UploadedRevision[]) {
  const groups = new Map<string, HTMLOptGroupElement>();
  for (const revision of revisions) uploads.set(uploadKey(revision), revision);
  for (const revision of uploads.values()) {
    let group = groups.get(revision.matter_id);
    if (!group) {
      group = make('optgroup');
      group.label = revision.matter_name;
      groups.set(revision.matter_id, group);
      matterSelect.append(group);
    }
    const option = make('option', '', revision.name + ' · r' + revision.revision);
    option.value = uploadKey(revision);
    group.append(option);
  }
}

function chooseAttachment(kind: AttachmentKind) {
  if (attaching || active?.working || !chatReady) return;
  attachmentKind = kind;
  chatFile.click();
}

function openChatDrawer(trigger: HTMLElement) {
  if (!chatDrawer.open) {
    drawerOrigin = trigger;
    chatDrawer.showModal();
    $('chat-documents-close').focus();
  }
  const thread = active;
  const list = $('chat-saved-reviews');
  list.replaceChildren();
  if (thread?.matter !== 'uploaded') return;
  void api<{id: string; question: string; document_revision: string}[]>(
    '/api/private/matters/' + thread.upload.matter_id + '/reviews',
  ).then(reviews => {
    if (!chatDrawer.open || active !== thread) return;
    for (const review of reviews) {
      const item = make('a', 'ask-thread-link', review.question + ' · r' + review.document_revision);
      item.href = reviewAddress(thread.upload.matter_id, review.id);
      list.append(item);
    }
    if (!reviews.length) list.textContent = 'No saved reviews for these documents.';
  }).catch(() => {
    if (chatDrawer.open && active === thread) list.textContent = 'Saved reviews are temporarily unavailable.';
  });
}

if (chatMode) {
  $('chat-version-slot').append(matterSelect);
  const label = make('label', 'ask-card-meta', 'Document revision');
  label.htmlFor = matterSelect.id;
  $('chat-version-slot').prepend(label);
  matterSelect.setAttribute('aria-label', 'Document revision');
  $('chat-amendment-slot').append($('ask-amendment-panel'));
  const addAmendment = button('Attach amendment', 'ask-light', () => chooseAttachment('amendment'));
  $('ask-amendment-panel').prepend(addAmendment);
  chatLibrary.onclick = () => openChatDrawer(chatLibrary);
  $('chat-documents-close').onclick = () => chatDrawer.close();
  chatDrawer.addEventListener('close', () => {
    if (chatDrawer.open) return;
    if (drawerOrigin?.isConnected) drawerOrigin.focus();
    drawerOrigin = null;
  });
  chatNew.onclick = () => showBlankChat('', true);
  $('chat-what-if').onclick = () => suggest('What if ');
  chatAttach.onclick = () => chooseAttachment('document');
  $('chat-drawer-attach').onclick = () => chooseAttachment('document');
  $('chat-revise').onclick = () => chooseAttachment('revision');
  $('chat-policy-file').onclick = () => chooseAttachment('policy');
  $('chat-policy-clear').onclick = () => {
    if (active?.matter === 'uploaded' && !active.working) newThread(active.upload, true, active.comparison);
  };
  chatFile.onchange = async () => {
    const file = chatFile.files?.[0];
    chatFile.value = '';
    if (!file || attaching) return;
    const kind = attachmentKind;
    const thread = active?.matter === 'uploaded' ? active : undefined;
    if (kind !== 'document' && !thread) return;
    const params = new URLSearchParams({name: file.name});
    if (kind === 'revision' && thread) params.set('document_id', thread.upload.document_id);
    const path = kind === 'document' ? '/api/private/chat/documents'
      : '/api/private/matters/' + thread!.upload.matter_id + '/documents';
    attaching = true;
    setControls();
    if (!/\.(pdf|md|txt)$/i.test(file.name) || file.size > 5 * 1024 * 1024) {
      attaching = false;
      setControls();
      setChatStatus('Choose a PDF, TXT, or Markdown file up to 5 MB.');
      return;
    }
    setChatStatus('Reading ' + file.name + '…');
    try {
      const saved = await api<UploadedRevision>(path + '?' + params, {
        method: 'POST', headers: {'Content-Type': 'application/octet-stream'}, body: file,
      });
      const upload = kind === 'document' ? saved : {...saved, matter_id: thread!.upload.matter_id, matter_name: thread!.upload.matter_name};
      matterSelect.replaceChildren();
      registerUploads([upload]);
      if (kind === 'policy') newThread(thread!.upload, true, thread!.comparison, undefined, upload);
      else if (kind === 'amendment') newThread(thread!.upload, true, {amendment: upload, reviewOn: ''}, undefined, thread!.policy);
      else newThread(upload, true, thread?.comparison && kind === 'revision' ? thread.comparison : undefined,
        undefined, kind === 'revision' ? thread?.policy : undefined);
      setChatStatus('');
    } catch (error) {
      setChatStatus((error as Error).message);
    } finally {
      attaching = false;
      setControls();
    }
  };
  const login = $<HTMLFormElement>('chat-login');
  login.onsubmit = async event => {
    event.preventDefault();
    const data = Object.fromEntries(new FormData(login));
    const submit = login.querySelector('button')!;
    submit.disabled = true;
    try {
      await post('/api/private/account/login', data);
      login.reset();
      login.hidden = true;
      await initAsk();
    } catch (error) {
      $('chat-login-error').textContent = (error as Error).message;
      login.reset();
    } finally {
      submit.disabled = false;
    }
  };
  $('chat-logout').onclick = async () => {
    try {
      await post('/api/private/account/logout', {});
      location.assign(chatMode === 'preview' ? '/?view=chat' : '/');
    } catch (error) {
      setChatStatus((error as Error).message);
    }
  };
}

async function initAsk() {
  try {
    const params = new URLSearchParams(window.location.search);
    const requestedUpload = params.has('document');
    const [bootstrap, revisions, account] = await Promise.all([
      api<Bootstrap>('/api/ask/context'),
      api<UploadedRevision[]>('/api/private/ask-documents').catch(() => []),
      api<{pilot: boolean; username: string | null}>('/api/private/account'),
    ]);
    config = bootstrap;
    if (chatMode) {
      if (!account.pilot) await post('/api/private/session', {});
      if (account.pilot && !account.username) {
        $('ask-title').textContent = 'Sign in to Proviso';
        $('ask-intro').hidden = true;
        $('ask-matter-caption').textContent = '';
        $('chat-login').hidden = false;
        return;
      }
      chatReady = true;
      $('chat-logout').hidden = !account.pilot;
      $('chat-login').hidden = true;
      setControls();
    }
    if (account.pilot || chatMode) {
      matterSelect.replaceChildren();
      $('ask-legacy-review').hidden = true;
    }
    if (chatMode) uploads.clear();
    registerUploads(revisions);
    for (const doc of config.atlas.documents.filter(doc => doc.kind === 'deletion')) {
      const option = make('option', '', doc.title);
      option.value = doc.id;
      deletionSelect.append(option);
    }
    matterSelect.disabled = false;
    $<HTMLButtonElement>('ask-new').disabled = false;
    if (account.pilot && !account.username) {
      location.replace('/?' + new URLSearchParams({view: 'contracts', matter: params.get('matter') ?? ''}));
      return;
    }
    if (params.has('review')) {
      const matter = params.get('matter');
      try {
        const saved = await api<SavedReview>('/api/private/matters/' + encodeURIComponent(matter ?? '') +
          '/reviews/' + encodeURIComponent(params.get('review') ?? ''));
        const scope = saved.snapshot.selection;
        const upload = uploads.get(scope.document_id + ':' + scope.revision);
        const amendment = scope.amendment ? uploads.get(scope.amendment.document_id + ':' + scope.amendment.revision) : undefined;
        if (!upload || (scope.amendment && !amendment)) throw new Error('A source revision for this saved review is unavailable.');
        const policy = scope.policy ? uploads.get(scope.policy.document_id + ':' + scope.policy.revision) : undefined;
        if (scope.policy && !policy) throw new Error('The policy revision for this saved review is unavailable.');
        newThread(upload, false, amendment ? {amendment, reviewOn: scope.review_on ?? ''} : undefined, saved, policy);
      } catch (error) {
        $('ask-matter-caption').textContent = 'Saved review';
        $('ask-intro').textContent = error instanceof Error ? error.message : 'This saved review is unavailable.';
        matterSelect.selectedIndex = -1;
        $('ask-new').setAttribute('disabled', '');
      }
      return;
    }
    if (!requestedUpload) {
      if (chatMode) {
        showBlankChat();
        return;
      }
      if (account.pilot) {
        matterSelect.selectedIndex = -1;
        $('ask-matter-caption').textContent = 'Private pilot';
        $('ask-intro').textContent = 'Choose an uploaded revision or open Private matters to add an NDA.';
        $('ask-new').setAttribute('disabled', '');
        return;
      }
      newThread('atlas', false);
      return;
    }
    const upload = uploads.get(params.get('document') + ':' + params.get('revision'));
    if (upload && upload.matter_id === params.get('matter')) {
      const wantedAmendment = params.get('amendment');
      const amendment = uploads.get(wantedAmendment ?? '');
      if (wantedAmendment && (!amendment || amendment.matter_id !== upload.matter_id || amendment.document_id === upload.document_id)) {
        $('ask-matter-caption').textContent = upload.matter_name + ' · Private matter';
        $('ask-intro').textContent = 'This amendment revision is unavailable in this matter. Choose a matter to start a fresh review.';
        matterSelect.selectedIndex = -1;
        $('ask-new').setAttribute('disabled', '');
        return;
      }
      const on = params.get('review_on') ?? '';
      const reviewOn = /^\d{4}-\d{2}-\d{2}$/.test(on) ? on : '';
      const policy = uploads.get(params.get('policy') ?? '');
      if (chatMode && params.has('policy') && (!policy || policy.matter_id !== upload.matter_id || policy.document_id === upload.document_id)) {
        showBlankChat('That team policy is unavailable.');
        return;
      }
      newThread(upload, false, amendment ? {amendment, reviewOn} : undefined, undefined, policy);
      if (chatMode && active && params.has('digest')) {
        const page = params.get('page') ?? '', span = params.get('span') ?? '';
        if (params.get('digest') === upload.digest && /^[1-9][0-9]{0,2}$/.test(page) && /^[0-9]{1,3}$/.test(span)) {
          const path = uploadPath(upload) + '/source/p' + page + 's' + span;
          const selected = active;
          try {
            const source = await api<{evidence: Evidence}>(path);
            if (active === selected) void openSource(source.evidence.document, threadSelection(selected), null, source.evidence.node);
          } catch (error) {
            if (active === selected) setChatStatus((error as Error).message);
          }
        } else setChatStatus('This citation does not match the selected revision.');
      }
    } else if (chatMode) {
      showBlankChat('This document revision is unavailable.');
    } else {
      $('ask-matter-caption').textContent = 'Private matter';
      $('ask-intro').textContent = 'This document revision is unavailable in this browser. Choose a different matter or open Private matters.';
      matterSelect.selectedIndex = -1;
      $('ask-new').setAttribute('disabled', '');
    }
  } catch (error) {
    log.append(make('p', 'ask-error', (error as Error).message));
  }
}
void initAsk();
