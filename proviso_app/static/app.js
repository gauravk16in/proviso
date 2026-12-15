const $ = (id)=>document.getElementById(id);
const el = (tag, cls = '', text)=>{
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    if (text !== undefined) n.textContent = text;
    return n;
};
const svg = (tag, attrs = {})=>{
    const n = document.createElementNS('http://www.w3.org/2000/svg', tag);
    Object.entries(attrs).forEach(([k, v])=>n.setAttribute(k, String(v)));
    return n;
};
let deskMode = 'decision';
let decision = null;
let intelligence = null;
let docs = [];
let current = null;
let active = null;
let config = null;
let busy = false;
let raw = false;
let selectionVersion = 0;
const action = $('action');
const q = $('question');
const mode = $('mode');
const money = (n)=>'$' + n.toFixed(6);
const percent = (n)=>typeof n === 'number' ? (n * 100).toFixed(2) + '%' : '—';
const num = (n, d = 2)=>typeof n === 'number' ? n.toFixed(d) : '—';
async function api(path, init) {
    const r = await fetch(path, init);
    if (!r.ok) {
        let m = r.statusText;
        try {
            const j = await r.json();
            m = typeof j.detail === 'string' ? j.detail : JSON.stringify(j.detail ?? j);
        } catch  {}
        throw new Error(m);
    }
    return r.json();
}
function post(path, body) {
    return api(path, {
        method: 'POST',
        headers: {
            'Content-Type': 'application/json'
        },
        body: JSON.stringify(body)
    });
}
function error(e) {
    const n = $('error');
    n.textContent = e instanceof Error ? e.message : String(e);
    n.hidden = false;
}
function clearError() {
    $('error').hidden = true;
}
function setBusy(on, message = '') {
    busy = on;
    $('busy').hidden = !on;
    $('busy').textContent = message;
    updateButtons();
}
function updateButtons() {
    $('trace-button').disabled = busy || !current || q.value.trim().length < 3;
    $('answer-button').disabled = busy || !active || !config?.gemini_enabled;
    $('upload-button').disabled = busy;
    $('mode').disabled = busy;
    q.disabled = busy;
    $('preset').disabled = busy;
    $('inspect-action').disabled = busy || !current || action.value.trim().length < 3;
    $('assess-action').disabled = busy || !decision || !config?.gemini_enabled;
    action.disabled = busy;
    $('standard-question').disabled = busy;
    document.querySelectorAll('.example-action').forEach((b)=>b.disabled = busy);
}
function renderLibrary() {
    const find = $('doc-search').value.toLowerCase();
    const list = $('doc-list');
    list.replaceChildren();
    const filtered = docs.filter((d)=>(d.title + ' ' + d.id + ' ' + d.source).toLowerCase().includes(find));
    $('library-count').textContent = `${filtered.length} of ${docs.length} contracts`;
    for (const d of filtered){
        const b = el('button', 'doc-item' + (current?.id === d.id ? ' selected' : ''));
        b.type = 'button';
        b.title = d.title;
        b.disabled = busy;
        b.setAttribute('aria-pressed', String(current?.id === d.id));
        const label = el('div');
        label.append(el('span', 'doc-label', d.title), el('span', 'doc-sub', `${d.source === 'Local upload' ? 'Upload' : d.source === 'Illustrative sample' ? 'Illustrative sample' : 'Contract ' + d.id.split(':')[1]} · ${d.span_count} spans`));
        b.append(el('span', 'file-glyph'), label);
        b.onclick = ()=>{
            const picker = $('what-if-documents');
            if (picker.open) {
                picker.open = false;
                picker.querySelector('summary')?.focus();
            }
            void selectDoc(d.id);
        };
        list.append(b);
    }
}
function clearTrace() {
    active = null;
    $('graph-stage').replaceChildren(el('div', 'empty', 'Trace a statement to discover its connected evidence.'));
    $('edge-list').replaceChildren();
    $('trace-meta').textContent = '';
    $('edge-count').textContent = '—';
    $('diff-chip').textContent = '—';
    $('diff-chip').className = 'chip';
    for (const id of [
        'vector-list',
        'proviso-list'
    ])$(id).replaceChildren(el('p', 'muted', 'No trace yet.'));
    $('answer-results').replaceChildren();
    updateButtons();
}
async function selectDoc(id) {
    if (busy) return;
    const ver = ++selectionVersion;
    clearError();
    setBusy(true, 'Opening contract…');
    try {
        const d = await api('/api/document/' + encodeURIComponent(id));
        if (ver !== selectionVersion) return;
        current = d;
        raw = false;
        clearTrace();
        resetDecision();
        intelligence = null;
        renderIntelligence();
        $('doc-source').textContent = d.source.toUpperCase();
        $('doc-title').textContent = d.title;
        $('doc-meta').textContent = `${d.span_count} indexed spans · ${d.characters.toLocaleString()} characters`;
        $('raw-toggle').disabled = false;
        renderDocument();
        try {
            intelligence = await api('/api/intelligence/' + encodeURIComponent(d.id));
            renderIntelligence();
        } catch (e) {
            error(e);
        }
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
        updateWhatIfDocument();
    }
}
function highlightClass(id) {
    if (deskMode === 'what-if' || deskMode === 'matter') return '';
    if (deskMode === 'decision') {
        if (!decision) return '';
        const v = decision.vector.includes(id), g = decision.selected.includes(id);
        return v && g ? 'both' : v ? 'vector' : g ? 'proviso' : '';
    }
    if (!active) return '';
    const v = active.vector.includes(id), g = active.proviso.includes(id);
    return v && g ? 'both' : v ? 'vector' : g ? 'proviso' : '';
}
function renderDocument() {
    if (!current) return;
    sourceReturn = null;
    $('return-review').hidden = true;
    const body = $('document-body');
    body.replaceChildren();
    $('reading-status').textContent = raw ? 'Original extracted text' : 'Indexed spans';
    $('raw-toggle').textContent = raw ? 'Show spans' : 'Full text';
    if (raw) {
        body.append(el('div', 'raw-text', current.text));
        return;
    }
    const frag = document.createDocumentFragment();
    for (const s of current.spans){
        const row = el('div', 'span-row ' + highlightClass(s.id));
        row.id = 'span-' + s.id;
        row.tabIndex = -1;
        row.append(el('span', 'span-id', String(s.id).padStart(3, '0')), el('div', 'span-text', s.text));
        frag.append(row);
    }
    body.append(frag);
}
let sourceReturn = null;
function focusSpan(id, excerpt, origin) {
    const span = current?.spans.find((item)=>item.id === id);
    if (!span) return;
    if (raw) {
        raw = false;
        renderDocument();
    }
    document.querySelectorAll('.span-row.focused').forEach((previous)=>{
        previous.classList.remove('focused');
        const mark = previous.querySelector('mark');
        if (mark) mark.replaceWith(document.createTextNode(mark.textContent ?? ''));
    });
    const row = $('span-' + id);
    const text = row.querySelector('.span-text');
    row.classList.add('focused');
    if (excerpt && text) {
        const characters = Array.from(span.text);
        const start = excerpt.start - span.start;
        const end = excerpt.end - span.start;
        if (start >= 0 && end <= characters.length && start < end) {
            const mark = el('mark', 'source-highlight', characters.slice(start, end).join(''));
            text.replaceChildren(characters.slice(0, start).join(''), mark, characters.slice(end).join(''));
            mark.scrollIntoView({
                block: 'center'
            });
        }
    }
    if (!row.querySelector('mark')) row.scrollIntoView({
        block: 'center'
    });
    row.focus({
        preventScroll: true
    });
    sourceReturn = origin ?? null;
    $('return-review').hidden = !sourceReturn;
}
function returnToReview() {
    const origin = sourceReturn;
    if (!origin?.isConnected) return;
    origin.scrollIntoView({
        block: 'center'
    });
    origin.focus({
        preventScroll: true
    });
}
$('return-review').onclick = returnToReview;
$('document-body').addEventListener('keydown', (event)=>{
    if (event.key === 'Escape' && sourceReturn?.isConnected) {
        event.preventDefault();
        returnToReview();
    }
});
function evidenceCard(id, rank, graph, t) {
    const btn = el('button', 'evidence-card');
    const top = el('div', 'evidence-top');
    top.append(el('span', '', `#${rank + 1} · Span ${id}`));
    const score = graph ? t.adjusted[id] : t.scores[id];
    top.append(el('span', '', score.toFixed(3)));
    btn.append(top);
    if (graph && t.adjusted[id] - t.scores[id] > .00001) btn.append(el('div', 'boost', `+${(t.adjusted[id] - t.scores[id]).toFixed(3)} graph boost`));
    btn.append(el('div', 'evidence-preview', current?.spans[id]?.text ?? ''));
    btn.title = 'Jump to span ' + id;
    btn.onclick = ()=>focusSpan(id);
    return btn;
}
function nodeLabel(g, x, y, id, t, isSeed) {
    const selected = t.proviso.includes(id);
    const group = svg('g', {
        tabindex: 0,
        role: 'button',
        'aria-label': `Span ${id}, ${isSeed ? 'vector seed' : selected ? 'selected by Proviso' : 'connected candidate'}`,
        'data-span': id
    });
    group.style.cursor = 'pointer';
    const box = svg('rect', {
        x: x - 41,
        y: y - 15,
        width: 82,
        height: 30,
        rx: 7,
        fill: isSeed ? '#e8eef5' : selected ? '#e5f2eb' : '#ffffff',
        stroke: isSeed ? '#6584a0' : selected ? '#428968' : '#c8d1c6',
        'stroke-width': selected || isSeed ? 1.4 : 1
    });
    const text = svg('text', {
        x,
        y: y + 4,
        'text-anchor': 'middle',
        'font-size': 11,
        'font-weight': 650,
        fill: '#34483a'
    });
    text.textContent = `Span ${id}`;
    group.append(box, text);
    group.addEventListener('click', ()=>focusSpan(id));
    group.addEventListener('keydown', (e)=>{
        const k = e;
        if (k.key === 'Enter' || k.key === ' ') {
            k.preventDefault();
            focusSpan(id);
        }
    });
    g.append(group);
}
function renderGraph(t) {
    const stage = $('graph-stage'), list = $('edge-list');
    stage.replaceChildren();
    list.replaceChildren();
    $('edge-count').textContent = `${t.paths.length} ${t.paths.length === 1 ? 'edge' : 'edges'}`;
    if (!t.paths.length) {
        stage.append(el('div', 'empty', 'No outgoing relationships from the two vector seeds in this mode. Proviso retains vector ranking. Try Explore to inspect all four legal relationship types.'));
        return;
    }
    const edges = [
        ...t.paths
    ].sort((a, b)=>Number(t.proviso.includes(b[2])) - Number(t.proviso.includes(a[2])) || a[0] - b[0] || a[2] - b[2]);
    const visible = edges.slice(0, 12);
    const targets = [
        ...new Set(visible.map((e)=>e[2]).filter((id)=>!t.seeds.includes(id)))
    ];
    const height = Math.max(160, targets.length * 43 + 46);
    const s = svg('svg', {
        viewBox: `0 0 420 ${height}`,
        role: 'img',
        'aria-label': 'Live evidence relationships. Select a node to read its source span.'
    });
    const defs = svg('defs');
    const marker = svg('marker', {
        id: 'arrow',
        markerWidth: 7,
        markerHeight: 7,
        refX: 6,
        refY: 3,
        orient: 'auto'
    });
    marker.append(svg('path', {
        d: 'M0 0 L6 3 L0 6',
        fill: '#76917e'
    }));
    defs.append(marker);
    s.append(defs);
    const pos = new Map();
    t.seeds.forEach((id, i)=>pos.set(id, [
            62,
            height * (i + 1) / (t.seeds.length + 1)
        ]));
    targets.forEach((id, i)=>pos.set(id, [
            350,
            35 + i * 43
        ]));
    const seedCaption = svg('text', {
        x: 62,
        y: 14,
        'text-anchor': 'middle',
        'font-size': 9,
        fill: '#737d74'
    });
    seedCaption.textContent = 'VECTOR SEEDS';
    const targetCaption = svg('text', {
        x: 350,
        y: 14,
        'text-anchor': 'middle',
        'font-size': 9,
        fill: '#737d74'
    });
    targetCaption.textContent = 'CONNECTED SPANS';
    s.append(seedCaption, targetCaption);
    for (const [a, kind, b] of visible){
        const pa = pos.get(a), pb = pos.get(b);
        if (!pa || !pb) continue;
        const x1 = pa[0] + 41, y1 = pa[1], x2 = pb[0] - 41, y2 = pb[1];
        const path = svg('path', {
            d: `M${x1} ${y1} C${x1 + 75} ${y1} ${x2 - 75} ${y2} ${x2 - 3} ${y2}`,
            stroke: t.proviso.includes(b) ? '#428968' : '#a5b4a8',
            'stroke-width': t.proviso.includes(b) ? 1.7 : 1,
            fill: 'none',
            'marker-end': 'url(#arrow)'
        });
        const title = svg('title');
        title.textContent = `Span ${a} — ${kind} → Span ${b}`;
        path.append(title);
        s.append(path);
    }
    for (const [id, [x, y]] of pos)nodeLabel(s, x, y, id, t, t.seeds.includes(id));
    stage.append(s);
    if (edges.length > visible.length) stage.append(el('div', 'fine', `Showing first ${visible.length} of ${edges.length} edges; all listed below.`));
    for (const [a, kind, b] of edges){
        const button = el('button', 'edge-row');
        button.append(el('span', '', `S${a}`), el('span', 'edge-name', `→ ${kind.toLowerCase().replaceAll('_', ' ')} →`), el('span', '', `S${b}`));
        if (t.proviso.includes(b)) button.append(el('span', 'edge-selected', 'IN TOP 5'));
        button.onclick = ()=>focusSpan(b);
        list.append(button);
    }
}
async function runTrace() {
    if (!current || busy) return;
    const doc = current;
    clearError();
    clearTrace();
    renderDocument();
    setBusy(true, 'Embedding question and traversing HydraDB…');
    renderLibrary();
    try {
        const t = await post('/api/trace', {
            document_id: doc.id,
            question: q.value.trim(),
            mode: mode.value
        });
        active = t;
        renderDocument();
        renderGraph(t);
        $('trace-meta').textContent = `${t.graph_source} · ${t.vector_ms.toFixed(1)} ms embedding/search · +${t.graph_ms.toFixed(1)} ms graph · α ${t.alpha}`;
        const chip = $('diff-chip');
        chip.textContent = t.changed ? 'Evidence changed' : 'Same evidence set';
        chip.className = 'chip' + (t.changed ? ' changed' : '');
        $('vector-list').replaceChildren(...t.vector.map((id, i)=>evidenceCard(id, i, false, t)));
        $('proviso-list').replaceChildren(...t.proviso.map((id, i)=>evidenceCard(id, i, true, t)));
        if (t.proviso.length) focusSpan(t.proviso[0]);
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
    }
}
function renderAnswer(name, a) {
    const box = el('div', 'answer-card');
    box.append(el('div', 'compare-title', name), el('div', 'answer-label', a.label), el('p', '', a.explanation));
    const citations = el('div');
    for (const id of a.citations){
        const valid = a.selected.includes(id);
        const b = el('button', 'citation' + (valid ? '' : ' invalid'), `S${id}${valid ? '' : ' · invalid'}`);
        b.disabled = !valid;
        b.onclick = ()=>focusSpan(id);
        citations.append(b);
    }
    if (!a.citations.length) citations.append(el('span', 'muted', 'No citations returned'));
    box.append(citations, el('div', 'answer-stats', `${a.input_tokens} in · ${a.output_tokens} out · ${a.api_latency_s.toFixed(2)} s · ${money(a.estimated_cost_usd)} est.${a.cached ? ' · cached' : ''}${a.valid_citations ? '' : ' · INVALID CITATION ID'}`));
    return box;
}
async function runAnswer() {
    if (!active || busy || !config?.gemini_enabled) return;
    const trace = active;
    clearError();
    setBusy(true, 'Generating answers with Gemini…');
    renderLibrary();
    try {
        const r = await post('/api/answer', {
            trace_id: trace.trace_id,
            method: 'Both'
        });
        $('answer-results').replaceChildren(...Object.entries(r.results).map(([m, a])=>renderAnswer(m, a)));
        if (Object.keys(r.errors).length) error(Object.values(r.errors).join('\n'));
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
    }
}
async function uploadFile(file) {
    if (busy) return;
    clearError();
    setBusy(true, 'Extracting local document text…');
    renderLibrary();
    try {
        const d = await api('/api/upload?name=' + encodeURIComponent(file.name), {
            method: 'POST',
            headers: {
                'Content-Type': 'application/octet-stream'
            },
            body: file
        });
        docs = await api('/api/documents');
        setBusy(false);
        await selectDoc(d.id);
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
    }
}
function renderTable(headers, rows) {
    const t = el('table', 'eval-table');
    const head = el('thead');
    const tr = el('tr');
    headers.forEach((h)=>tr.append(el('th', '', h)));
    head.append(tr);
    t.append(head);
    const body = el('tbody');
    rows.forEach((row)=>{
        const r = el('tr');
        row.forEach((v)=>r.append(el('td', '', v)));
        body.append(r);
    });
    t.append(body);
    return t;
}
function renderHoldout(report) {
    const card = el('div', 'eval-card');
    const [low, high] = report.recall_ci;
    const signedPoints = new Intl.NumberFormat('en', {
        signDisplay: 'always',
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
    });
    card.append(el('h2', '', 'Grouped holdout · Evidence retrieval'), el('p', 'muted', `ContractNLI training partition · ${report.documents} NDAs · ${report.questions.toLocaleString()} queries · ${report.evidence.toLocaleString()} with gold evidence`), renderTable([
        'Matched ranking',
        'Recall@5',
        'All evidence found'
    ], [
        [
            'Text ranker',
            percent(report.scores.calibrated_plain.recall),
            percent(report.scores.calibrated_plain.all_gold)
        ],
        [
            'Text ranker + graph',
            percent(report.scores.calibrated_graph.recall),
            percent(report.scores.calibrated_graph.all_gold)
        ]
    ]), el('p', 'eval-note', `Paired 95% interval for recall gain: ${signedPoints.format(low * 100)} to ${signedPoints.format(high * 100)} percentage points.`));
    return card;
}
async function showBenchmark() {
    const root = $('benchmark-content');
    root.replaceChildren(el('p', 'muted', 'Reading saved reports…'));
    try {
        const r = await api('/api/benchmark');
        root.replaceChildren();
        if (r.holdout) root.append(renderHoldout(r.holdout));
        if (r.retrieval) {
            const a = r.retrieval;
            const c = el('div', 'eval-card');
            c.append(el('h2', '', 'Official test · evidence retrieval'), el('p', 'muted', `${a.questions} questions · ${a.with_evidence} with annotated evidence · ${a.changed} changed top-five sets`));
            c.append(renderTable([
                'Method',
                'Recall@5',
                'All evidence',
                'Multi-span recall'
            ], Object.entries(a.methods).map(([k, v])=>[
                    k,
                    percent(v.recall_at_5),
                    percent(v.all_found_at_5),
                    percent(v.multi_span_recall_at_5)
                ])));
            c.append(el('p', 'eval-note', `Proviso gain: ${num(a.gain_pp)} pp · Vector search ${num(a.mean_vector_ms, 3)} ms · Proviso search ${num(a.mean_proviso_ms, 3)} ms. Search excludes embedding and generation.`));
            root.append(c);
        }
        for (const key of [
            'sample',
            'diagnostic'
        ]){
            const a = r[key];
            if (!a && r.holdout) continue;
            const c = el('div', 'eval-card');
            c.append(el('h2', '', key === 'sample' ? 'Random test sample · answer evaluation' : 'Changed-evidence diagnostic'));
            if (!a) {
                c.append(el('p', 'muted', 'No saved answer report yet. Finish or regenerate the benchmark report.'));
            } else {
                c.append(el('p', 'muted', `${a.complete_questions} / ${a.planned_questions} complete paired questions`));
                if (a.complete_questions > 0) c.append(renderTable([
                    'Method',
                    'Accuracy',
                    'Citation recall',
                    'Input tokens',
                    'Median API s',
                    'Est. USD / q'
                ], Object.entries(a.methods).map(([k, v])=>[
                        k,
                        percent(v.accuracy),
                        percent(v.citation_recall),
                        num(v.input_tokens, 1),
                        num(v.median_api_latency_s),
                        typeof v.estimated_paid_cost_usd_per_question === 'number' ? money(v.estimated_paid_cost_usd_per_question) : '—'
                    ])));
                c.append(el('p', 'eval-note', 'Standalone paid cost estimates, not actual free-tier billing. Cached answers retain original generation timings. Diagnostic results are not representative of the full test set.'));
            }
            root.append(c);
        }
        if (!r.retrieval && !r.holdout) root.prepend(el('p', 'muted', 'Retrieval report not found in runs/.'));
    } catch (e) {
        root.replaceChildren(el('p', 'muted', String(e)));
    }
}
function nav(evaluation) {
    $('workspace').hidden = evaluation;
    $('evaluation').hidden = !evaluation;
    $('nav-workspace').classList.toggle('active', !evaluation);
    $('nav-benchmark').classList.toggle('active', evaluation);
    if (evaluation) void showBenchmark();
}
$('nav-workspace').onclick = ()=>nav(false);
$('nav-benchmark').onclick = ()=>nav(true);
$('refresh-benchmark').onclick = ()=>void showBenchmark();
$('trace-button').onclick = ()=>void runTrace();
$('answer-button').onclick = ()=>void runAnswer();
$('raw-toggle').onclick = ()=>{
    raw = !raw;
    renderDocument();
};
$('doc-search').oninput = renderLibrary;
$('upload-button').onclick = ()=>$('upload-input').click();
$('upload-input').onchange = ()=>{
    const inp = $('upload-input');
    if (inp.files?.[0]) void uploadFile(inp.files[0]);
    inp.value = '';
};
function invalidate() {
    if (active) {
        clearTrace();
        renderDocument();
    }
    updateButtons();
}
q.oninput = invalidate;
mode.onchange = ()=>{
    $('mode-note').textContent = mode.value === 'frozen' ? "Frozen ranking: two seeds, one hop, alpha 0.75. Workspace preview uses up to five spans, not the benchmark's token cap." : 'Exploratory mode: all four legal relationships, alpha 0.50. Not the frozen test configuration.';
    invalidate();
};
$('preset').onchange = ()=>{
    const select = $('preset');
    if (select.value) {
        q.value = select.value;
        invalidate();
    }
};
async function init() {
    try {
        config = await api('/api/config');
        const standard = $('standard-question');
        if (config.review_questions?.length) {
            $('standard-label').hidden = false;
            for (const question of config.review_questions){
                const option = el('option', '', question);
                option.value = question;
                standard.append(option);
            }
            standard.onchange = ()=>{
                if (standard.value) {
                    action.value = standard.value;
                    action.dispatchEvent(new Event('input'));
                }
            };
        }
        $('api-status').textContent = config.gemini_enabled ? 'Gemini enabled · local' : config.demo ? 'Offline demo · Gemini off' : 'Live mode · Gemini off';
        $('answer-note').textContent = config.gemini_enabled ? 'Explicit request sends retrieved text to Gemini. Up to two generations, identical contexts reused. Workspace uses five spans, not the benchmark token budget.' : 'Gemini disabled: zero API quota. Relaunch with --gemini only after the benchmark stops.';
        const preset = $('preset');
        for (const text of config.hypotheses){
            const opt = el('option', '', text);
            opt.value = text;
            preset.append(opt);
        }
        q.value = config.hypotheses.find((h)=>h.toLowerCase().includes('verbally conveyed')) ?? config.hypotheses[0] ?? '';
        docs = await api('/api/documents');
        renderLibrary();
        $('assessment-note').textContent = config.gemini_enabled ? 'Explicit assessment sends only selected excerpts and path metadata to Gemini. Verify findings against the contract.' : 'Gemini disabled. Launch with --gemini to assess; local inspection uses zero API quota.';
        action.value = 'I want to disclose source code to a consultant without written consent.';
        const d = docs.find((d)=>d.id === 'demo:consultant-nda') ?? docs[0];
        if (d) await selectDoc(d.id);
        else updateButtons();
    } catch (e) {
        error(e);
    }
}
function changeDesk(next) {
    const focus = document.activeElement;
    const moveTabFocus = focus?.closest('.desk-tabs') || focus?.id === 'sim-research';
    deskMode = next;
    const focusedWorkspace = next === 'what-if' || next === 'matter';
    const workspace = $('workspace');
    const library = $('document-library');
    const picker = $('what-if-documents');
    document.body.classList.toggle('what-if-workspace', focusedWorkspace);
    picker.hidden = !focusedWorkspace;
    if (focusedWorkspace) {
        workspace.prepend($('analysis-pane'));
        picker.append(library);
    } else {
        picker.open = false;
        workspace.prepend(library);
        workspace.append($('analysis-pane'));
    }
    for (const mode of [
        'decision',
        'what-if',
        'matter',
        'research'
    ]){
        const selected = mode === next;
        $(mode + '-desk').hidden = !selected;
        const tab = $('tab-' + mode);
        tab.classList.toggle('active', selected);
        tab.setAttribute('aria-pressed', String(selected));
    }
    renderDocument();
    updateWhatIfDocument();
    if (moveTabFocus) $('tab-' + next).focus({
        preventScroll: true
    });
}
function citation(id, label) {
    const b = el('button', 'citation', label ?? `Span ${id}`);
    b.onclick = ()=>focusSpan(id);
    return b;
}
function renderIntelligence() {
    const root = $('intel-roles'), list = $('intel-clauses');
    root.replaceChildren();
    list.replaceChildren();
    list.hidden = true;
    $('intel-total').textContent = intelligence ? `${intelligence.node_count} nodes · ${intelligence.edge_count} links` : '—';
    if (!intelligence) {
        root.append(el('p', 'muted', 'Opening contract intelligence…'));
        return;
    }
    const categories = [
        'Permission',
        'Obligation',
        'Prohibition',
        'Definition',
        'Condition',
        'Exception'
    ];
    for (const role of categories){
        const n = intelligence.roles[role] ?? 0;
        const b = el('button', 'role-card');
        b.append(el('strong', '', String(n)), el('span', '', role + 's'));
        b.disabled = n === 0;
        b.onclick = ()=>{
            list.hidden = false;
            list.replaceChildren(el('p', 'field-label', `${role} candidates`));
            for (const node of intelligence?.clauses.filter((x)=>x.role === role) ?? []){
                const row = el('button', 'intel-item');
                row.append(el('span', 'clause-label', `Span ${node.span_id}`), el('span', '', node.text));
                row.onclick = ()=>focusSpan(node.span_id);
                list.append(row);
            }
        };
        root.append(b);
    }
}
function resetDecision() {
    decision = null;
    $('assessment-state').textContent = 'Not assessed';
    $('assessment-state').className = 'chip';
    $('decision-output').replaceChildren(el('div', 'decision-empty', 'Inspect an action to locate its clauses and dependencies. No legal conclusion has been generated.'));
    $('decision-path-count').textContent = '—';
    $('decision-paths').replaceChildren(el('p', 'muted', 'Connected clauses will appear here.'));
    $('decision-trace-meta').textContent = '';
    $('decision-evidence-count').textContent = '—';
    $('decision-sources').replaceChildren(el('p', 'muted', 'No evidence selected.'));
    $('decision-comparison').textContent = 'No comparison yet.';
    updateButtons();
}
const relLabel = (r)=>({
        HAS_CONDITION: 'condition',
        HAS_EXCEPTION: 'exception',
        SUBJECT_TO: 'subject to',
        EXCEPTION_REF: 'exception refers to',
        OVERRIDES_REFERENCE: 'notwithstanding',
        HAS_OVERRIDE: 'qualified by override',
        REFERENCES: 'references',
        HAS_SUBCLAUSE: 'subclause',
        HAS_LIST_ITEM: 'list item',
        PART_OF: 'part of',
        USES_DEFINITION: 'uses definition'
    })[r] ?? r.toLowerCase().replaceAll('_', ' ');
function legalNode(n) {
    const b = el('button', 'legal-node');
    b.append(el('span', 'node-role', n.role), el('span', 'node-text', n.text), el('span', 'node-source', `Span ${n.span_id} ↗`));
    b.title = n.text;
    b.onclick = ()=>focusSpan(n.span_id, n, b);
    return b;
}
function clauseSection(node) {
    return node.text.trimStart().match(/^(\d+(?:\.\d+)*)(?:\.\s|\s)/)?.[1];
}
function sourceCitation(node, customLabel) {
    const section = clauseSection(node);
    const label = customLabel ?? (section ? 'Open §' + section : 'Open span ' + node.span_id);
    const button = el('button', 'citation', label + ' ↗');
    button.onclick = ()=>focusSpan(node.span_id, node, button);
    return button;
}
function renderReview(t) {
    const review = $('decision-output');
    const edges = t.paths.flat();
    const selected = t.selected.map((id)=>t.nodes['s' + id]);
    const override = edges.find(([, relation])=>relation === 'HAS_OVERRIDE');
    const overrideReference = edges.find(([from, relation])=>relation === 'OVERRIDES_REFERENCE' && t.nodes[from].role !== 'Override language');
    const ruleKey = override?.[0] ?? overrideReference?.[2];
    const overrideKey = override?.[2] ?? overrideReference?.[0];
    const directlyQualified = selected.find((node)=>edges.some(([from, relation])=>from === node.key && [
                'HAS_EXCEPTION',
                'HAS_CONDITION',
                'SUBJECT_TO'
            ].includes(relation)));
    const rule = ruleKey ? t.nodes[ruleKey] : directlyQualified ?? selected[0];
    $('assessment-state').textContent = t.paths.length ? 'Linked evidence' : 'Candidate sources';
    review.replaceChildren();
    const rendered = new Set();
    function add(node, label, prominent = false) {
        if (rendered.has(node.key)) return;
        rendered.add(node.key);
        const card = el('article', 'review-clause' + (prominent ? ' review-override' : ''));
        const head = el('div', 'review-clause-head');
        head.append(el('h3', '', label), sourceCitation(node));
        card.append(head, el('blockquote', '', node.text.trim()));
        review.append(card);
    }
    add(rule, [
        'Permission',
        'Obligation',
        'Prohibition'
    ].includes(rule.role) ? rule.role + ' to review' : 'First source to review');
    if (overrideKey) add(t.nodes[overrideKey], 'Override to check', true);
    for (const [from, relation, to] of edges){
        if (relation === 'HAS_EXCEPTION' && [
            rule.key,
            overrideKey
        ].includes(from) && t.nodes[to].role === 'Exception') add(t.nodes[to], 'Exception and conditions', Boolean(overrideKey));
    }
    const referencedSections = new Set();
    for (const path of t.paths){
        if (path[0][0] !== rule.key) continue;
        for (const [, relation, target] of path){
            if (relation !== 'SUBJECT_TO') continue;
            const section = clauseSection(t.nodes[target]);
            if (section) referencedSections.add(section);
        }
        const node = t.nodes[path[path.length - 1][2]];
        if (node.role === 'Obligation' && path.some(([, relation])=>relation === 'SUBJECT_TO')) {
            add(node, 'Linked safeguard');
        }
    }
    for (const node of selected){
        const section = clauseSection(node);
        if (node.role === 'Obligation' && section && [
            ...referencedSections
        ].some((ref)=>section.startsWith(ref + '.'))) {
            add(node, 'Safeguard in referenced section');
        }
    }
    for (const [from, relation, to] of edges){
        if (relation === 'HAS_CONDITION' && from === rule.key) add(t.nodes[to], 'Condition to check');
    }
    const scope = t.paths.length ? 'Check the exact wording and confirm which conditions the proposed action satisfies.' : 'Similarity-ranked source. Refine the action or review the full clause for context.';
    review.append(el('p', 'fine review-scope', scope));
}
function renderDecisionTrace(t) {
    renderReview(t);
    $('decision-path-count').textContent = `${t.paths.length} paths`;
    const paths = $('decision-paths');
    paths.replaceChildren();
    if (!t.paths.length) paths.append(el('div', 'empty', 'No complete dependency path was found within the search budget. Evidence selection uses semantic similarity; absence of a path is not absence of a restriction.'));
    for (const [i, p] of t.paths.entries()){
        const group = el('article', 'legal-path');
        group.append(el('div', 'path-index', `PATH ${String(i + 1).padStart(2, '0')} · ${p.length} ${p.length === 1 ? 'hop' : 'hops'}`));
        group.append(legalNode(t.nodes[p[0][0]]));
        for (const [a, r, b] of p){
            const link = el('div', 'legal-link');
            link.append(el('span', 'link-stem'), el('span', '', relLabel(r)), el('span', 'link-arrow', '↓'));
            group.append(link, legalNode(t.nodes[b]));
        }
        paths.append(group);
    }
    $('decision-trace-meta').textContent = `${t.graph_source} · ${t.lookups} ${t.lookups === 1 ? 'lookup' : 'lookups'} · ${t.node_count} nodes · ${t.edge_count} links · traversal ${t.graph_ms.toFixed(1)} ms${t.truncated ? ' · search cap reached, paths may be incomplete' : ''}. Relationships are textual cues, not legal conclusions.`;
    $('decision-evidence-count').textContent = `${t.selected.length} spans`;
    const root = $('decision-sources');
    root.replaceChildren();
    for (const id of t.selected){
        const node = t.nodes['s' + id];
        const b = el('button', 'evidence-card decision-source');
        const row = el('div', 'evidence-top');
        row.append(el('span', '', `Span ${id} · ${node.role}`), el('span', t.added.includes(id) ? 'boost' : '', t.added.includes(id) ? 'GRAPH ADDED' : 'SOURCE ↗'));
        b.append(row, el('div', 'evidence-preview', node.text));
        b.onclick = ()=>focusSpan(id, node, b);
        root.append(b);
    }
    const comp = $('decision-comparison');
    comp.replaceChildren(el('p', 'fine', `Both methods: at most ${t.budget.spans} complete spans and ${t.budget.wordpieces ? t.budget.wordpieces + ' BGE WordPieces' : (t.budget.characters ?? 0).toLocaleString() + ' context characters'}.`));
    for (const [label, ids] of [
        [
            t.baseline_label ?? (t.graph_source.startsWith('Offline') ? 'Lexical' : 'Vector'),
            t.vector
        ],
        [
            'Proviso',
            t.selected
        ]
    ]){
        const line = el('div', 'comparison-line');
        line.append(el('strong', '', label));
        ids.forEach((id)=>line.append(citation(id, 'S' + id)));
        comp.append(line);
    }
    comp.append(el('p', 'fine', t.added.length ? `${t.added.length} additional source spans found in graph selection; ${t.displaced.length} baseline spans displaced. This is not a measured accuracy gain.` : 'Same selected source set as baseline retrieval. Graph paths may still explain dependencies.'));
}
async function inspectAction() {
    if (!current || busy || action.value.trim().length < 3) return;
    clearError();
    resetDecision();
    renderDocument();
    setBusy(true, 'Indexing legal clauses and following clause dependencies…');
    renderLibrary();
    try {
        decision = await post('/api/decision/trace', {
            document_id: current.id,
            action: action.value.trim()
        });
        renderDecisionTrace(decision);
        renderDocument();
        $('review-heading').scrollIntoView({
            block: 'nearest'
        });
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
    }
}
function showQuotes(parent, quotes) {
    for (const q of quotes){
        const line = el('div', 'quoted-source');
        line.append(citation(q.span_id), el('blockquote', '', q.quote));
        parent.append(line);
    }
}
function renderAssessment(a) {
    $('assessment-state').textContent = 'AI-assisted';
    const root = $('decision-output');
    root.replaceChildren();
    const status = el('div', 'verdict verdict-' + a.status.toLowerCase());
    status.append(el('div', 'eyebrow', 'PROVISIONAL ASSESSMENT'), el('h3', '', a.status), el('p', '', a.summary), el('p', 'fine', 'Source quotes matched exactly. This is not verification of the legal interpretation.'));
    root.append(status);
    showQuotes(root, a.evidence);
    if (a.findings.length) {
        const title = el('h3', 'check-title', 'Conditions & findings');
        root.append(title);
        for (const f of a.findings){
            const item = el('article', 'finding');
            item.append(el('span', 'finding-kind', f.kind), el('p', '', f.text));
            showQuotes(item, f.evidence);
            if ([
                'Condition',
                'Obligation',
                'Exception'
            ].includes(f.kind)) {
                const label = el('label', 'review-check');
                const c = el('input');
                c.type = 'checkbox';
                label.append(c, el('span', '', 'Reviewed source (not verified as satisfied)'));
                item.append(label);
            }
            root.append(item);
        }
    }
    if (a.missing_information.length) {
        const block = el('div', 'missing');
        block.append(el('strong', '', 'What remains unknown'));
        for (const line of a.missing_information)block.append(el('p', '', line));
        root.append(block);
    }
    root.append(el('p', 'fine', `${a.model} · ${a.input_tokens} input tokens · ${a.api_latency_s.toFixed(2)}s generation · ${money(a.estimated_cost_usd)} estimated paid cost${a.cached ? ' · cached' : ''}. Retrieved excerpts may omit other applicable clauses.`));
}
async function assessAction() {
    if (!decision || busy || !config?.gemini_enabled) return;
    clearError();
    setBusy(true, 'Assessing the action from selected source clauses…');
    renderLibrary();
    try {
        const a = await post('/api/decision/assess', {
            trace_id: decision.trace_id
        });
        renderAssessment(a);
    } catch (e) {
        error(e);
    } finally{
        setBusy(false);
        renderLibrary();
    }
}
$('tab-decision').onclick = ()=>changeDesk('decision');
$('tab-research').onclick = ()=>changeDesk('research');
$('inspect-action').onclick = ()=>void inspectAction();
$('assess-action').onclick = ()=>void assessAction();
action.oninput = ()=>{
    clearError();
    $('standard-question').value = action.value;
    if (decision) {
        resetDecision();
        renderDocument();
    }
    updateButtons();
};
document.querySelectorAll('.example-action').forEach((b)=>b.onclick = ()=>{
        action.value = b.dataset.action ?? '';
        action.oninput?.(new Event('input'));
    });
const fixtureId = 'demo:consultant-nda';
const questions = {
    need_to_know: 'The consultant needs to know',
    undertaking_signed: 'The consultant signed the written undertaking',
    includes_source_code: 'The disclosure includes source code',
    prior_written_consent: 'The discloser gave prior written consent'
};
const factInputs = new Map();
const findingLabels = {
    met: 'Met',
    blocked: 'Outstanding',
    unknown: 'Unknown',
    inapplicable: 'Outside scope'
};
const resultLabels = {
    met: 'Cited conditions met',
    blocked: 'Conditions outstanding',
    unknown: 'More facts needed'
};
let currentSimulation = null;
let evaluatingScenario = false;
let scenarioRequest = 0;
function updateWhatIfDocument() {
    if (deskMode !== 'what-if') return;
    const supported = current?.id === fixtureId;
    $('what-if-form').hidden = !supported;
    $('what-if-unavailable').hidden = supported;
    if (supported && !currentSimulation && !evaluatingScenario) void runWhatIf();
}
function renderSimulation(simulation, replayed = false) {
    const { receipt, graph_source } = simulation;
    const { result, assumptions } = receipt;
    const summary = el('div', 'sim-summary sim-' + result.status);
    summary.append(el('h4', '', resultLabels[result.status]), el('p', '', result.consequence));
    summary.append(sourceCitation(result.exact_evidence[result.anchor], 'Open permission §2.2'));
    const findings = el('section', 'sim-findings');
    const open = result.findings.filter((finding)=>finding.state === 'blocked' || finding.state === 'unknown');
    const settled = result.findings.filter((finding)=>finding.state === 'met' || finding.state === 'inapplicable');
    findings.append(el('h3', 'sim-section-label', 'Contract conditions'));
    for (const finding of [
        ...open,
        ...settled
    ]){
        const item = el('article', 'sim-finding sim-finding-' + finding.state);
        const head = el('div', 'sim-finding-head');
        head.append(el('h4', '', finding.label), el('span', 'sim-state sim-' + finding.state, findingLabels[finding.state]));
        const sources = el('div', 'sim-citations');
        for (const key of finding.citations){
            const label = key === 's11q1' ? 'Open exact consent wording' : undefined;
            sources.append(sourceCitation(result.exact_evidence[key], label));
        }
        item.append(head, el('p', '', finding.detail), sources);
        findings.append(item);
    }
    const evidence = $('what-if-evidence-body');
    evidence.replaceChildren();
    for (const assumption of assumptions){
        evidence.append(el('p', '', assumption.text));
        for (const key of assumption.citations){
            evidence.append(sourceCitation(result.exact_evidence[key], 'Open purpose §3'));
        }
    }
    evidence.append(el('p', 'fine sim-graph-source', graph_source));
    for (const [from, relation, to] of result.dependencies){
        const row = el('div', 'sim-citations sim-link');
        row.append(sourceCitation(result.exact_evidence[from]), el('span', '', relLabel(relation)), sourceCitation(result.exact_evidence[to], to === 's11q1' ? 'Open exact consent wording' : undefined));
        evidence.append(row);
    }
    $('what-if-summary').replaceChildren(summary);
    $('what-if-conditions').replaceChildren(findings);
    renderTeamPolicy(simulation, replayed);
}
function setScenarioBusy(busy) {
    evaluatingScenario = busy;
    $('receipt-export').disabled = busy || currentSimulation === null || Boolean(currentSimulation.policy_error);
    $('receipt-replay').disabled = busy;
    $('what-if-summary').setAttribute('aria-busy', String(busy));
}
function showScenarioError(error) {
    const notice = $('what-if-error');
    notice.textContent = error instanceof Error ? error.message : String(error);
    notice.hidden = false;
}
async function runWhatIf() {
    const request = ++scenarioRequest;
    const facts = Object.fromEntries([
        ...factInputs
    ].map(([key, input])=>[
            key,
            input.value
        ]));
    currentSimulation = null;
    $('what-if-error').hidden = true;
    $('receipt-status').textContent = '';
    $('what-if-summary').replaceChildren(el('p', 'sim-loading', 'Checking the cited clauses…'));
    $('what-if-conditions').replaceChildren();
    $('policy-result').replaceChildren(el('p', '', 'Checking team policy…'));
    $('what-if-evidence-body').replaceChildren();
    renderDocument();
    setScenarioBusy(true);
    try {
        const result = await post('/api/what-if/evaluate?include_playbook=true', facts);
        if (request !== scenarioRequest) return;
        currentSimulation = result;
        renderSimulation(result);
    } catch (error) {
        if (request !== scenarioRequest) return;
        $('what-if-summary').replaceChildren();
        $('policy-result').replaceChildren();
        showScenarioError(error);
    } finally{
        if (request === scenarioRequest) setScenarioBusy(false);
    }
}
async function replayReceipt(file) {
    if (evaluatingScenario) return;
    const request = ++scenarioRequest;
    $('what-if-error').hidden = true;
    $('receipt-status').textContent = '';
    setScenarioBusy(true);
    try {
        if (file.size > 32 * 1024) throw new Error('The decision receipt must be 32 KB or smaller.');
        const receipt = await api('/api/what-if/replay', {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: await file.text()
        });
        if (request !== scenarioRequest) return;
        currentSimulation = receipt;
        for (const [key, input] of factInputs)input.value = receipt.receipt.facts[key];
        renderDocument();
        renderSimulation(receipt, true);
        $('receipt-status').textContent = 'Receipt matched the source version, facts, and outcome.';
    } catch (error) {
        if (request === scenarioRequest) showScenarioError(error);
    } finally{
        if (request === scenarioRequest) setScenarioBusy(false);
    }
}
$('sim-research').onclick = ()=>changeDesk('research');
$('sim-evaluation').onclick = ()=>nav(true);
$('tab-what-if').onclick = ()=>changeDesk('what-if');
$('what-if-open').onclick = ()=>void selectDoc(fixtureId);
for (const key of Object.keys(questions)){
    const id = 'fact-' + key.replaceAll('_', '-');
    const row = el('div', 'sim-fact');
    const label = el('label', '', questions[key]);
    label.htmlFor = id;
    const input = el('select');
    input.id = id;
    for (const value of [
        'Unknown',
        'True',
        'False'
    ]){
        const option = el('option', '', value);
        option.value = value.toLowerCase();
        input.append(option);
    }
    input.onchange = ()=>void runWhatIf();
    factInputs.set(key, input);
    row.append(label, input);
    $('what-if-facts-grid').append(row);
}
const receiptInput = $('receipt-file');
$('receipt-replay').onclick = ()=>receiptInput.click();
receiptInput.onchange = ()=>{
    const file = receiptInput.files?.[0];
    receiptInput.value = '';
    if (file) void replayReceipt(file);
};
$('receipt-export').onclick = ()=>{
    if (!currentSimulation) return;
    const receipt = currentSimulation.receipt;
    const json = new Blob([
        JSON.stringify(receipt, null, 2) + '\n'
    ], {
        type: 'application/json'
    });
    const url = URL.createObjectURL(json);
    const link = el('a');
    link.href = url;
    link.download = 'proviso-receipt-' + receipt.receipt_id.slice(0, 12) + '.json';
    link.click();
    window.setTimeout(()=>URL.revokeObjectURL(url), 1000);
};
const actionLabels = {
    requirement: 'Requirement',
    fallback: 'Fallback',
    escalation: 'Escalation',
    off: 'Off'
};
const policyRules = [
    'disclosure',
    'missing_safeguard',
    'source_code'
];
const editor = $('playbook-dialog');
const cancelEditor = $('playbook-cancel');
const saveEditor = $('playbook-save');
let playbookDraft = null;
let editorLoad = 0;
let savingPlaybook = false;
function renderTeamPolicy(simulation, replayed) {
    const root = $('policy-result');
    root.replaceChildren();
    const policy = simulation.receipt.team_policy;
    if (!policy) {
        root.append(el('p', '', simulation.policy_error ? simulation.policy_error + ' Receipt export is paused until policy is available.' : 'Contract-only receipt'));
        return;
    }
    const { snapshot, findings } = policy;
    const revision = replayed ? 'Receipt revision ' : 'Playbook revision ';
    root.append(el('div', 'policy-revision', revision + snapshot.revision));
    if (!findings.length) {
        const enabled = Object.values(snapshot.rules).some((rule)=>rule.action !== 'off');
        root.append(el('p', '', enabled ? 'No team preferences apply to these facts.' : 'All team preferences are off.'));
        return;
    }
    for (const finding of findings){
        const card = el('article', 'policy-finding');
        const header = el('div', 'policy-finding-head');
        header.append(el('h4', '', finding.scope), el('span', 'policy-action', actionLabels[finding.action]));
        card.append(header, el('p', '', finding.guidance));
        root.append(card);
    }
}
function editorError(message) {
    $('playbook-editor-error').textContent = message instanceof Error ? message.message : String(message);
    $('playbook-editor-error').hidden = false;
}
function renderPlaybookEditor(playbook) {
    const container = $('playbook-rules');
    container.replaceChildren();
    for (const key of policyRules){
        const rule = playbook.snapshot.rules[key];
        const group = el('fieldset', 'policy-editor-rule');
        group.append(el('legend', '', playbook.scopes[key]));
        const actionLabel = el('label', '', 'Team response');
        const select = el('select');
        select.id = 'policy-action-' + key;
        actionLabel.htmlFor = select.id;
        for (const action of Object.keys(actionLabels)){
            const option = el('option', '', actionLabels[action]);
            option.value = action;
            select.append(option);
        }
        select.value = rule.action;
        const textLabel = el('label', '', 'Guidance');
        const input = el('textarea');
        input.id = 'policy-guidance-' + key;
        input.maxLength = 240;
        input.rows = 2;
        input.value = rule.guidance;
        textLabel.htmlFor = input.id;
        const updateInput = ()=>{
            input.disabled = select.value === 'off';
            input.required = !input.disabled;
            input.setCustomValidity('');
        };
        select.onchange = updateInput;
        input.oninput = ()=>input.setCustomValidity('');
        updateInput();
        group.append(actionLabel, select, textLabel, input);
        container.append(group);
    }
}
async function editPlaybook() {
    const load = ++editorLoad;
    playbookDraft = null;
    $('playbook-editor-error').hidden = true;
    $('playbook-rules').replaceChildren(el('p', '', 'Loading the local playbook…'));
    saveEditor.disabled = true;
    editor.showModal();
    try {
        const playbook = await api('/api/playbook');
        if (load !== editorLoad || !editor.open) return;
        playbookDraft = playbook.snapshot;
        renderPlaybookEditor(playbook);
        saveEditor.disabled = false;
        $('policy-action-disclosure').focus({
            preventScroll: true
        });
    } catch (error) {
        if (load !== editorLoad || !editor.open) return;
        $('playbook-rules').replaceChildren();
        editorError(error);
    }
}
async function savePlaybook(event) {
    event.preventDefault();
    if (!playbookDraft || savingPlaybook) return;
    const rules = {};
    for (const key of policyRules){
        const action = $('policy-action-' + key).value;
        const input = $('policy-guidance-' + key);
        const guidance = input.value.trim();
        if (action !== 'off' && !guidance) {
            input.setCustomValidity('Enter guidance or turn this preference off.');
            input.reportValidity();
            return;
        }
        rules[key] = {
            action,
            guidance
        };
    }
    savingPlaybook = true;
    saveEditor.disabled = true;
    cancelEditor.disabled = true;
    $('playbook-editor-error').hidden = true;
    try {
        const saved = await api('/api/playbook', {
            method: 'PUT',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({
                base_revision: playbookDraft.revision,
                base_snapshot_id: playbookDraft.snapshot_id,
                rules
            })
        });
        editor.close();
        $('playbook-notice').textContent = 'Saved playbook revision ' + saved.snapshot.revision + '.';
        void runWhatIf();
    } catch (error) {
        editorError(error);
    } finally{
        savingPlaybook = false;
        saveEditor.disabled = false;
        cancelEditor.disabled = false;
    }
}
$('playbook-edit').onclick = ()=>void editPlaybook();
cancelEditor.onclick = ()=>editor.close();
editor.addEventListener('close', ()=>{
    editorLoad++;
    $('playbook-edit').focus({
        preventScroll: true
    });
});
editor.addEventListener('cancel', (event)=>{
    if (savingPlaybook) event.preventDefault();
});
$('playbook-editor').onsubmit = (event)=>void savePlaybook(event);
if (new URLSearchParams(window.location.search).get('view') === 'what-if') changeDesk('what-if');
void init();
