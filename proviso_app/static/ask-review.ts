import type { SourceDocument, UploadedPassage, UploadedReview } from './ask';

export type ReviewSource = {number: number; document: SourceDocument; passage: UploadedPassage};
type Disposition = 'accept' | 'correct' | 'reject';
type ReviewEvent = {
  finding: number; revision: number; disposition: Disposition; note: string; citations: number[]; recorded_at: string; actor?: string;
};
export type ReviewChange = Pick<ReviewEvent, 'disposition' | 'note' | 'citations'> & {expected_revision: number};
export type SavedReview = {
  id: string;
  snapshot: {
    matter_id: string; question: string; previous_question: string; answer: UploadedReview;
    selection: {
      document_id: string; revision: number; review_on: string | null;
      amendment: {document_id: string; revision: number} | null;
      policy?: {document_id: string; revision: number} | null;
    };
  };
  sources: ReviewSource[]; finding_citations: number[][]; history: ReviewEvent[];
};

type PanelOptions = {
  initial?: SavedReview;
  save: () => Promise<SavedReview>;
  change: (finding: number, change: ReviewChange) => Promise<SavedReview>;
  openSource: (source: ReviewSource, button: HTMLButtonElement) => void;
  reviewUrl: (record: SavedReview) => string;
  reportUrl: (record: SavedReview) => string;
};
const dispositionLabels: Record<Disposition, string> = {accept: 'Confirm', correct: 'Correct', reject: 'Reject'};
const decisionLabels: Record<Disposition, string> = {accept: 'Confirmed', correct: 'Corrected', reject: 'Rejected'};

function element<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string, classes?: string) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (classes) node.className = classes;
  return node;
}

function action(text: string, handler: () => void) {
  const control = element('button', text, 'ask-light');
  control.type = 'button';
  control.addEventListener('click', handler);
  return control;
}

let fieldId = 0;
function labeled(label: string, control: HTMLElement) {
  const field = element('div', undefined, 'ask-review-field');
  const caption = element('label', label);
  control.id = 'ask-review-field-' + ++fieldId;
  caption.htmlFor = control.id;
  field.append(caption, control);
  return field;
}

function labelFor(group: UploadedReview['groups'][number]) {
  return group.label + (group.section ? ' §' + group.section : '');
}

export function reviewerPanel(options: PanelOptions) {
  const panel = element('section', undefined, 'ask-card ask-result-review');
  panel.setAttribute('aria-label', 'Review and export');
  const tools = element('div', undefined, 'ask-card-tools');
  const status = element('p', '', 'ask-card-meta');
  status.setAttribute('role', 'status');
  const editor = element('div', undefined, 'ask-review-editor');
  editor.hidden = true;
  let state = options.initial;
  let finding = 0;
  let pending: Promise<SavedReview> | undefined;

  function currentRecord() {
    if (state) return Promise.resolve(state);
    pending ??= options.save().then(record => {
      state = record;
      return record;
    }).finally(() => { pending = undefined; });
    return pending;
  }

  const toggle = action('Review findings', () => {
    if (!editor.hidden) {
      editor.hidden = true;
      toggle.setAttribute('aria-expanded', 'false');
      return;
    }
    toggle.disabled = true;
    void currentRecord().then(record => {
      editor.hidden = false;
      toggle.setAttribute('aria-expanded', 'true');
      renderEditor(record);
      editor.querySelector('select')?.focus();
      status.textContent = 'Review saved to this matter.';
    }).catch(showError).finally(() => { toggle.disabled = false; });
  });
  editor.id = 'ask-review-editor-' + ++fieldId;
  toggle.setAttribute('aria-controls', editor.id);
  toggle.setAttribute('aria-expanded', 'false');
  const download = action('Export report', () => {
    download.disabled = true;
    void currentRecord().then(record => {
      const link = element('a');
      link.href = options.reportUrl(record);
      panel.append(link);
      link.click();
      link.remove();
      status.textContent = 'Report download requested.';
    }).catch(showError).finally(() => { download.disabled = false; });
  });
  tools.append(toggle, download);
  panel.append(tools, editor, status);

  function showError(error: unknown) {
    status.textContent = error instanceof Error ? error.message : 'Could not save this review.';
  }

  function sourceButton(record: SavedReview, number: number) {
    const citation = record.sources[number - 1];
    const control = action('Source ' + number, () => options.openSource(citation, control));
    return control;
  }

  function renderEditor(record: SavedReview) {
    const answer = record.snapshot.answer;
    const generated = answer.grounded?.statements ?? [];
    const labels = ['Summary', ...answer.groups.map(labelFor),
      ...generated.map((item, index) => 'Gemini draft · ' + item.kind + ' ' + (index + 1))];
    const decision = record.history.findLast(item => item.finding === finding);
    const selection = element('select');
    labels.forEach((label, index) => {
      const option = element('option', label);
      option.value = String(index);
      selection.append(option);
    });
    selection.value = String(finding);
    selection.addEventListener('change', () => {
      finding = Number(selection.value);
      renderEditor(record);
      editor.querySelector('select')?.focus();
    });

    const group = answer.groups[finding - 1];
    const original = element('blockquote', finding === 0 ? answer.summary :
      group ? group.passages.map(passage => passage.text).join(' ') :
      generated[finding - 1 - answer.groups.length]?.text, 'ask-review-original');
    const sourceLinks = element('div', undefined, 'ask-citations');
    for (const index of record.finding_citations[finding]) sourceLinks.append(sourceButton(record, index));
    const form = element('form', undefined, 'ask-review-form');
    const outcome = element('select');
    for (const value of Object.keys(dispositionLabels) as Disposition[]) {
      const option = element('option', dispositionLabels[value]);
      option.value = value;
      outcome.append(option);
    }
    outcome.value = decision?.disposition ?? 'correct';
    const note = element('textarea');
    note.maxLength = 2000;
    note.rows = 3;
    note.value = decision?.note ?? '';
    const sources = element('details');
    sources.append(element('summary', 'Citations for this decision'));
    const citationBoxes: HTMLInputElement[] = [];
    const chosen = new Set(decision?.citations ?? record.finding_citations[finding]);
    for (const source of record.sources) {
      const box = element('input');
      box.type = 'checkbox';
      box.value = String(source.number);
      box.checked = chosen.has(source.number);
      citationBoxes.push(box);
      const row = element('div', undefined, 'ask-review-source');
      const label = element('label');
      const excerpt = source.passage.text.replace(/\s+/g, ' ').trim();
      const preview = excerpt.length > 100 ? excerpt.slice(0, 99) + '…' : excerpt;
      label.append(box, ' [' + source.number + '] ' + source.document.title + ' · r' + source.document.revision,
        element('small', preview, 'ask-card-meta'));
      row.append(label, sourceButton(record, source.number));
      sources.append(row);
    }
    const save = element('button', 'Save decision', 'ask-light');
    save.type = 'submit';
    const reopen = element('a', 'Open saved review', 'ask-light');
    reopen.href = options.reviewUrl(record);
    const buttons = element('div', undefined, 'ask-card-tools');
    buttons.append(save, reopen);
    form.append(labeled('Decision', outcome), labeled('Reviewer note', note));
    if (record.sources.length) form.append(sources);
    form.append(buttons);

    form.onsubmit = event => {
      event.preventDefault();
      if (save.disabled) return;
      const disposition = outcome.value as Disposition;
      const text = note.value.trim();
      if (disposition !== 'accept' && !text) {
        status.textContent = 'Enter the correction or the reason for rejection.';
        note.focus();
        return;
      }
      const target = finding;
      const controls = [selection, outcome, note, save, download, ...citationBoxes];
      controls.forEach(control => { control.disabled = true; });
      void options.change(target, {
        disposition, note: text, expected_revision: decision?.revision ?? 0,
        citations: citationBoxes.filter(box => box.checked).map(box => Number(box.value)),
      }).then(updated => {
        state = updated;
        status.textContent = 'Reviewer decision saved.';
        renderEditor(updated);
        editor.querySelector<HTMLButtonElement>('button[type=submit]')?.focus();
      }).catch(showError).finally(() => {
        controls.forEach(control => { control.disabled = false; });
      });
    };

    editor.replaceChildren(labeled('Finding', selection),
      element('h4', 'Original finding'), original, sourceLinks,
      element('p', decision ? decisionLabels[decision.disposition] + ' · Revision ' + decision.revision + (decision.actor ? ' · ' + decision.actor : '') : 'Awaiting review', 'ask-card-meta'),
      form);
    const earlier = record.history.filter(entry => entry.finding === finding && entry.revision !== decision?.revision);
    if (earlier.length) {
      const history = element('details');
      history.append(element('summary', 'Earlier decisions'));
      for (const item of earlier.slice().reverse()) {
        const entry = element('div', undefined, 'ask-clause');
        entry.append(element('h4', decisionLabels[item.disposition] + ' · Revision ' + item.revision + (item.actor ? ' · ' + item.actor : '')),
          element('p', item.note, 'ask-review-history-note'));
        if (item.citations.length) {
          const references = element('div', undefined, 'ask-citations');
          for (const number of item.citations) references.append(sourceButton(record, number));
          entry.append(references);
        }
        history.append(entry);
      }
      editor.append(history);
    }
  }

  return panel;
}
