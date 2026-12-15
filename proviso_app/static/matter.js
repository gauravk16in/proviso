let versionComparison = null;
let readingMatterSource = false;
function matterError(value) {
    const notice = $('matter-error');
    notice.textContent = value instanceof Error ? value.message : String(value);
    notice.hidden = false;
}
function documentIdentity(doc) {
    const info = el('div', 'matter-identity');
    const hash = el('code', '', doc.sha256.slice(0, 12));
    hash.title = doc.sha256;
    info.append(el('strong', '', doc.title), el('span', '', 'Revision ' + doc.revision), hash);
    return info;
}
function matterCitation(evidence, label) {
    const btn = el('button', 'citation', label + ' ↗');
    btn.type = 'button';
    btn.onclick = async ()=>{
        if (readingMatterSource || busy) return;
        readingMatterSource = true;
        try {
            if (current?.id !== evidence.document.id) await selectDoc(evidence.document.id);
            if (current?.id !== evidence.document.id) throw new Error('The cited revision could not be opened.');
            focusSpan(evidence.node.span_id, evidence.node, btn);
        } catch (error) {
            matterError(error);
        } finally{
            readingMatterSource = false;
        }
    };
    return btn;
}
function matterQuote(evidence, label) {
    const quote = el('div', 'matter-quote');
    const comparison = label === 'Before' || label === 'After';
    const actions = el('div', 'matter-quote-actions');
    actions.append(matterCitation(evidence, 'Open ' + label.toLowerCase() + ' source'));
    if (comparison || label === 'Obligation') {
        const review = el('button', 'secondary compact', 'Review ' + label.toLowerCase() + ' passage');
        review.type = 'button';
        review.onclick = async ()=>{
            await setMatterView('feedback', evidence);
            $('feedback-document').focus();
        };
        actions.append(review);
    }
    const heading = comparison ? label + ' · revision ' + evidence.document.revision : label;
    quote.append(el('div', 'matter-quote-label', heading), el('blockquote', '', evidence.node.text), actions);
    return quote;
}
function renderVersions(comp) {
    const identities = el('div', 'matter-pair');
    identities.append(documentIdentity(comp.before), documentIdentity(comp.after));
    $('version-overview').replaceChildren(el('h3', '', 'Compare NDA revisions'), identities);
    const impact = $('version-impact-list');
    impact.replaceChildren();
    for (const row of comp.impacts){
        const card = el('article', 'matter-impact-row');
        card.append(el('strong', '', row.decision), el('span', 'matter-status', row.status), el('p', '', row.detail));
        impact.append(card);
    }
    const root = $('version-changes');
    root.replaceChildren(el('h3', '', 'Clause changes'));
    for (const change of comp.changes){
        const details = el('details', 'matter-change matter-' + change.kind);
        const heading = el('summary');
        heading.append(el('strong', '', change.title), el('span', 'matter-status', change.kind));
        const pair = el('div', 'matter-pair');
        if (change.before) pair.append(matterQuote(change.before, 'Before'));
        if (change.after) pair.append(matterQuote(change.after, 'After'));
        details.append(heading, pair);
        details.open = change.title === 'Source-code override';
        root.append(details);
    }
}
async function openMatter() {
    changeDesk('matter');
    $('matter-error').hidden = true;
    if (matterView === 'feedback') {
        await loadFeedback();
        return;
    }
    if (matterView === 'conflict') {
        await loadConflictChoices();
        return;
    }
    if (versionComparison) return;
    try {
        versionComparison = await api('/api/matter/versions');
        renderVersions(versionComparison);
    } catch (error) {
        matterError(error);
    }
}
$('tab-matter').onclick = ()=>void openMatter();
const versionReceipt = $('version-receipt-file');
$('check-old-receipt').onclick = ()=>versionReceipt.click();
versionReceipt.onchange = async ()=>{
    const file = versionReceipt.files?.[0];
    versionReceipt.value = '';
    if (!file) return;
    const result = $('version-receipt-result');
    result.replaceChildren();
    $('matter-error').hidden = true;
    try {
        if (file.size > 32 * 1024) throw new Error('The decision receipt must be 32 KB or smaller.');
        const impact = await api('/api/matter/version-impact', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: await file.text()
        });
        result.append(el('h4', '', impact.assessment), el('p', '', 'Revision 1 receipt verified · ' + resultLabels[impact.previous_outcome]), el('p', '', impact.detail));
    } catch (error) {
        matterError(error);
    }
};
let matterView = 'versions';
let feedbackDocs = [];
let feedbackState = null;
let feedbackRequest = 0;
let feedbackWriting = false;
const feedbackDocument = $('feedback-document');
const feedbackPassage = $('feedback-passage');
const feedbackDisposition = $('feedback-disposition');
const feedbackNote = $('feedback-note');
const feedbackOptIn = $('feedback-opt-in');
const dispositionLabels = {
    accept: 'Accepted',
    correct: 'Correction suggested',
    reject: 'Rejected'
};
async function setMatterView(view, evidence) {
    matterView = view;
    $('versions-view').hidden = view !== 'versions';
    $('feedback-view').hidden = view !== 'feedback';
    $('conflict-view').hidden = view !== 'conflict';
    for (const name of [
        'versions',
        'feedback',
        'conflict'
    ])$('matter-tab-' + name).setAttribute('aria-pressed', String(name === view));
    $('matter-error').hidden = true;
    if (view === 'feedback') await loadFeedback(evidence);
    else if (view === 'conflict') await loadConflictChoices();
    else if (!versionComparison) await openMatter();
}
function selectedFeedback() {
    return feedbackState?.excerpts.find((item)=>item.node.key === feedbackPassage.value);
}
function updateFeedbackButtons() {
    const annotation = selectedFeedback();
    const editable = !feedbackWriting && Boolean(feedbackState?.opted_in && annotation);
    feedbackOptIn.disabled = feedbackWriting || !feedbackState;
    feedbackDocument.disabled = feedbackWriting;
    feedbackPassage.disabled = feedbackWriting || !feedbackState;
    feedbackDisposition.disabled = !editable;
    feedbackNote.disabled = !editable;
    $('feedback-save').disabled = !editable;
    $('feedback-remove').hidden = !annotation?.annotation;
    $('feedback-remove').disabled = feedbackWriting;
}
function renderFeedback() {
    const excerpt = selectedFeedback();
    $('feedback-exact').replaceChildren();
    feedbackNote.setCustomValidity('');
    feedbackDisposition.value = excerpt?.annotation?.disposition ?? 'accept';
    feedbackNote.value = excerpt?.annotation?.note ?? '';
    if (excerpt) $('feedback-exact').append(matterQuote(excerpt, 'Exact clause'));
    const archive = $('feedback-saved');
    archive.replaceChildren(el('h4', '', 'Saved notes for this revision'));
    let count = 0;
    for (const entry of feedbackState?.excerpts ?? []){
        if (!entry.annotation) continue;
        count++;
        const row = el('article', 'matter-impact-row');
        const reopen = el('button', 'citation', 'Reopen reviewed passage');
        reopen.type = 'button';
        reopen.onclick = ()=>{
            feedbackPassage.value = entry.node.key;
            renderFeedback();
            feedbackPassage.focus();
        };
        row.append(el('strong', '', dispositionLabels[entry.annotation.disposition]), reopen);
        if (entry.annotation.note) row.append(el('p', '', entry.annotation.note));
        archive.append(row);
    }
    if (!count) archive.append(el('p', 'fine', 'No notes for this revision.'));
    updateFeedbackButtons();
}
function setOptions(select, options) {
    select.replaceChildren();
    for (const item of options){
        const option = el('option', '', item.label);
        option.value = item.value;
        select.append(option);
    }
}
async function loadFeedback(source, preserveMessage = false) {
    const request = ++feedbackRequest;
    const wantedDoc = source?.document.id ?? feedbackDocument.value;
    const wantedKey = source?.node.key ?? feedbackPassage.value;
    feedbackState = null;
    feedbackOptIn.checked = false;
    if (!preserveMessage) $('feedback-message').textContent = '';
    renderFeedback();
    try {
        if (!feedbackDocs.length) feedbackDocs = await api('/api/matter/feedback-documents');
        if (request !== feedbackRequest) return;
        setOptions(feedbackDocument, feedbackDocs.map((doc)=>({
                value: doc.id,
                label: doc.title + ' · revision ' + doc.revision
            })));
        if (feedbackDocs.some((doc)=>doc.id === wantedDoc)) feedbackDocument.value = wantedDoc;
        const state = await api('/api/matter/feedback/' + encodeURIComponent(feedbackDocument.value));
        if (request !== feedbackRequest) return;
        feedbackState = state;
        feedbackOptIn.checked = state.opted_in;
        setOptions(feedbackPassage, state.excerpts.map((item)=>({
                value: item.node.key,
                label: item.node.text.trim().slice(0, 96)
            })));
        if (state.excerpts.some((item)=>item.node.key === wantedKey)) feedbackPassage.value = wantedKey;
        renderFeedback();
    } catch (error) {
        if (request === feedbackRequest) matterError(error);
    }
}
async function writeFeedback(path, value, method, message) {
    if (feedbackWriting) return;
    feedbackWriting = true;
    $('matter-error').hidden = true;
    updateFeedbackButtons();
    try {
        await api(path, {
            method,
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify(value)
        });
        $('feedback-message').textContent = message;
        await loadFeedback(undefined, true);
    } catch (error) {
        feedbackOptIn.checked = Boolean(feedbackState?.opted_in);
        matterError(error);
    } finally{
        feedbackWriting = false;
        updateFeedbackButtons();
    }
}
function annotationChange(remove = false) {
    const excerpt = selectedFeedback();
    if (!excerpt) return;
    const path = '/api/matter/feedback/' + encodeURIComponent(excerpt.document.id) + '/' + encodeURIComponent(excerpt.node.key);
    const reference = {
        revision_sha256: excerpt.document.sha256,
        evidence_sha256: excerpt.evidence_sha256
    };
    if (remove) {
        void writeFeedback(path, reference, 'DELETE', 'Reviewer note removed.');
        return;
    }
    const note = feedbackNote.value.trim();
    if (feedbackDisposition.value !== 'accept' && !note) {
        feedbackNote.setCustomValidity('Enter a reason for your correction or rejection.');
        feedbackNote.reportValidity();
        return;
    }
    void writeFeedback(path, {
        ...reference,
        disposition: feedbackDisposition.value,
        note
    }, 'PUT', 'Reviewer note saved locally.');
}
$('matter-tab-versions').onclick = ()=>void setMatterView('versions');
$('matter-tab-feedback').onclick = ()=>void setMatterView('feedback');
feedbackDocument.onchange = ()=>{
    feedbackPassage.value = '';
    void loadFeedback();
};
feedbackPassage.onchange = renderFeedback;
feedbackOptIn.onchange = ()=>{
    const consent = feedbackOptIn.checked;
    void writeFeedback('/api/matter/feedback-consent', {
        enabled: consent
    }, 'PUT', consent ? 'Local reviewer notes enabled.' : 'New reviewer notes paused. Existing notes can still be removed.');
};
feedbackNote.oninput = ()=>feedbackNote.setCustomValidity('');
feedbackDisposition.onchange = ()=>feedbackNote.setCustomValidity('');
$('feedback-remove').onclick = ()=>annotationChange(true);
$('feedback-form').onsubmit = (event)=>{
    event.preventDefault();
    annotationChange();
};
const conflictTitles = {
    no_conflict: 'No conflict',
    possible_conflict: 'Possible conflict',
    incompatible: 'Evidenced incompatibility'
};
const conflictFacts = [
    'same_party',
    'same_records',
    'written_hold'
];
let conflictChoices = null;
let conflictRequest = 0;
const conflictForm = $('conflict-form');
const conflictButton = $('inspect-conflict');
function conflictId(key) {
    return 'conflict-' + key.replaceAll('_', '-');
}
async function loadConflictChoices() {
    if (conflictChoices) return;
    conflictButton.disabled = true;
    try {
        const choices = await api('/api/matter/conflict-documents');
        for (const kind of [
            'deletion',
            'retention'
        ]){
            const docs = choices.documents.filter((doc)=>doc.kind === kind);
            setOptions($('conflict-' + kind), [
                {
                    value: '',
                    label: 'Choose a ' + kind + ' schedule'
                },
                ...docs.map((doc)=>({
                        value: doc.id,
                        label: doc.title + ' · revision ' + doc.revision
                    }))
            ]);
        }
        const root = $('conflict-questions');
        root.replaceChildren();
        for (const key of conflictFacts){
            const item = el('div', 'conflict-question');
            const label = el('label', '', choices.questions[key]);
            const select = el('select');
            select.id = conflictId(key);
            label.htmlFor = select.id;
            setOptions(select, [
                {
                    value: 'unknown',
                    label: 'Unknown'
                },
                {
                    value: 'true',
                    label: 'Yes'
                },
                {
                    value: 'false',
                    label: 'No'
                }
            ]);
            item.append(label, select);
            root.append(item);
        }
        conflictChoices = choices;
    } catch (error) {
        matterError(error);
    } finally{
        conflictButton.disabled = !conflictChoices;
    }
}
function renderConflict(result) {
    const outcome = el('section', 'sim-summary conflict-' + result.status);
    outcome.append(el('h4', '', conflictTitles[result.status]), el('p', '', result.summary));
    if (result.deletion_due && result.retain_through) {
        const timing = el('dl', 'conflict-deadlines');
        timing.append(el('dt', '', 'Deletion due'), el('dd', '', result.deletion_due), el('dt', '', 'Retain through'), el('dd', '', result.retain_through));
        outcome.append(timing);
    }
    if (result.implications.length) {
        const list = el('ul', 'conflict-implications');
        for (const implication of result.implications)list.append(el('li', '', implication));
        outcome.append(list);
    }
    if (result.missing.length) {
        const questions = el('div', 'conflict-missing');
        questions.append(el('strong', '', 'Facts to confirm'));
        for (const fact of result.missing){
            const question = el('button', 'citation', fact.question);
            question.type = 'button';
            question.onclick = ()=>$(conflictId(fact.field)).focus();
            questions.append(question);
        }
        outcome.append(questions);
    }
    $('conflict-summary').replaceChildren(outcome);
    const evidence = $('conflict-evidence');
    evidence.replaceChildren(el('h3', '', 'Cited obligations and dependencies'));
    for (const schedule of result.schedules){
        const section = el('section', 'conflict-source');
        section.append(documentIdentity(schedule.document), matterQuote(schedule.obligation, 'Obligation'));
        const details = el('details', 'sim-evidence');
        details.append(el('summary', '', 'Scope and exceptions · ' + schedule.dependencies.length + ' verified links'));
        for (const dependency of schedule.dependencies){
            const label = dependency.relationship === 'SUBJECT_TO' ? 'Scope clause' : 'Exception clause';
            details.append(matterQuote(dependency.evidence, label));
        }
        details.append(el('p', 'fine', schedule.graph_source));
        section.append(details);
        evidence.append(section);
    }
}
function invalidateConflict() {
    conflictRequest++;
    conflictButton.disabled = !conflictChoices;
    $('conflict-summary').replaceChildren();
    $('conflict-evidence').replaceChildren();
    $('matter-error').hidden = true;
    renderDocument();
}
async function compareSchedules(event) {
    event.preventDefault();
    invalidateConflict();
    const request = conflictRequest;
    const facts = Object.fromEntries(conflictFacts.map((key)=>[
            key,
            $(conflictId(key)).value
        ]));
    const selection = {
        ...facts,
        deletion_document: $('conflict-deletion').value,
        retention_document: $('conflict-retention').value,
        termination_on: $('conflict-termination-on').value || null,
        planned_on: $('conflict-planned-on').value || null
    };
    conflictButton.disabled = true;
    $('conflict-summary').textContent = 'Checking the two clause paths…';
    try {
        const result = await post('/api/matter/conflicts', selection);
        if (request === conflictRequest) renderConflict(result);
    } catch (error) {
        if (request !== conflictRequest) return;
        $('conflict-summary').replaceChildren();
        matterError(error);
    } finally{
        if (request === conflictRequest) conflictButton.disabled = false;
    }
}
$('matter-tab-conflict').onclick = ()=>void setMatterView('conflict');
conflictForm.onchange = invalidateConflict;
conflictForm.onsubmit = (event)=>void compareSchedules(event);
const matterEntry = new URLSearchParams(window.location.search);
if (matterEntry.get('view') === 'matter') {
    const tool = matterEntry.get('tool');
    if (tool === 'feedback' || tool === 'conflict') {
        changeDesk('matter');
        void setMatterView(tool);
    } else void openMatter();
}
