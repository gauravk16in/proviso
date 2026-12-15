import { renderSourcePassage } from './source-passage.js';

const $ = id => document.getElementById(id);
const locationParams = new URLSearchParams(location.search);
const matterId = locationParams.get('matter');
const documentId = locationParams.get('document');
const revisionNumber = locationParams.get('revision');
const reader = $('contract-reader');
const matterForm = $('new-matter');
const uploadForm = $('upload-form');
const statusLine = $('contract-status');
let sourceButton;
let mayManage = false;

function matterLink(id, version) {
  const params = new URLSearchParams({view: 'contracts', matter: id});
  if (version) {
    params.set('document', version.document_id);
    params.set('revision', version.revision);
  }
  return '/?' + params;
}

function status(message, error = false) {
  statusLine.textContent = message;
  statusLine.classList.toggle('is-error', error);
}

function element(tag, text) {
  const item = document.createElement(tag);
  if (text !== undefined) item.textContent = text;
  return item;
}

async function api(path, init) {
  const response = await fetch('/api/private' + path, init);
  if (response.status === 204) return;
  const payload = await response.json();
  if (!response.ok) {
    throw new Error(typeof payload.detail === 'string' ? payload.detail : 'Check the fields and try again.');
  }
  return payload;
}

function renderMatters(matters) {
  for (const matter of matters) {
    const link = element('a', matter.name);
    link.href = matterLink(matter.id);
    link.className = 'ask-light';
    if (matter.id === matterId) link.setAttribute('aria-current', 'page');
    $('matters').append(link);
  }
}

function renderDocuments(matter) {
  $('matter-title').textContent = matter.name;
  $('empty-matter').hidden = true;
  mayManage = matter.access === 'owner';
  uploadForm.hidden = !mayManage;
  const seen = new Set();
  for (const version of matter.versions) {
    const link = element('a', version.name + ' · Revision ' + version.revision);
    link.href = matterLink(matter.id, version);
    link.className = 'ask-light';
    if (version.document_id === documentId && String(version.revision) === revisionNumber) {
      link.setAttribute('aria-current', 'page');
    }
    $('documents').append(link);
    if (!seen.has(version.document_id)) {
      const option = element('option', version.name + ' · New revision');
      option.value = version.document_id;
      $('revision-target').append(option);
      seen.add(version.document_id);
    }
  }
}

function openPassage(version, page, span, trigger) {
  sourceButton = trigger;
  $('contract-source-title').textContent = version.name;
  const pageLabel = version.pdf ? 'Page ' + page.number + ' · ' : '';
  $('contract-source-meta').textContent = pageLabel + 'Revision ' + version.revision + ' · ' + version.digest.slice(0, 12);
  const url = new URL(location.href);
  url.searchParams.set('page', page.number);
  url.searchParams.set('span', span.id);
  history.replaceState(null, '', url);
  reader.showModal();
  try {
    renderSourcePassage($('contract-source-body'), page.spans, {...span, span_id: span.id});
  } catch (error) {
    $('contract-source-body').textContent = error.message;
    $('contract-reader-close').focus();
  }
}

function renderSavedReviews(entries) {
  $('saved-reviews').hidden = !entries.length;
  for (const review of entries) {
    const link = element('a', review.question);
    link.className = 'ask-light';
    link.href = '/?' + new URLSearchParams({matter: matterId, review: review.id});
    const row = element('li');
    const description = element('p', review.document_title + ' · Revision ' + review.document_revision);
    description.className = 'contract-note';
    row.append(link, description);
    $('saved-review-list').append(row);
  }
}

function renderPassages(version, endpoint) {
  const fingerprint = locationParams.get('digest');
  if (fingerprint && version.digest !== fingerprint) {
    status('The source revision does not match this citation.', true);
    return;
  }
  $('passages').hidden = false;
  $('delete-document').hidden = !mayManage;
  $('passages-title').textContent = version.name + ' · Revision ' + version.revision;
  $('original-file').href = '/api/private' + endpoint + '/original';
  $('ask-document').href = '/?' + new URLSearchParams({
    matter: matterId, document: version.document_id, revision: version.revision,
  });
  let requestedPassage;
  for (const page of version.pages) {
    const section = element('section');
    section.className = 'contract-page';
    if (version.pdf) section.append(element('h4', 'Page ' + page.number));
    if (!page.spans.length) section.append(element('p', 'No selectable text on this page.'));
    for (const span of page.spans) {
      const trigger = element('button', span.text);
      trigger.type = 'button';
      trigger.className = 'ask-light contract-span';
      trigger.addEventListener('click', () => openPassage(version, page, span, trigger));
      section.append(trigger);
      if (String(page.number) === locationParams.get('page') && String(span.id) === locationParams.get('span')) {
        requestedPassage = trigger;
      }
    }
    $('page-passages').append(section);
  }
  if (requestedPassage) requestedPassage.click();
  else if (locationParams.has('span')) status('The cited passage is unavailable.', true);
}

function submit(form, action) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button[type=submit]');
    button.disabled = true;
    try {
      await action();
    } catch (error) {
      status(error.message, true);
      button.disabled = false;
    }
  });
}

submit(matterForm, async () => {
  const result = await api('/matters', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({name: $('matter-name').value}),
  });
  location.assign(matterLink(result.id));
});

submit(uploadForm, async () => {
  const file = $('contract-file').files[0];
  if (!file) throw new Error('Choose a contract file.');
  const query = new URLSearchParams({name: file.name});
  const target = $('revision-target').value;
  if (target) query.set('document_id', target);
  status('Extracting text from the document…');
  const version = await api('/matters/' + matterId + '/documents?' + query, {
    method: 'POST',
    headers: {'Content-Type': 'application/octet-stream'},
    body: file,
  });
  location.assign(matterLink(matterId, version));
});

$('contract-reader-close').addEventListener('click', () => reader.close());
reader.addEventListener('close', () => {
  const url = new URL(location.href);
  url.searchParams.delete('page');
  url.searchParams.delete('span');
  history.replaceState(null, '', url);
  sourceButton?.focus({preventScroll: true});
});

submit($('pilot-sign-in'), async () => {
  await api('/account/login', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({
      username: $('pilot-username').value.trim().toLowerCase(),
      password: $('pilot-password').value,
    }),
  });
  location.reload();
});

$('pilot-sign-out').addEventListener('click', async () => {
  try {
    await api('/account/logout', {method: 'POST'});
    location.replace('/?view=contracts');
  } catch (error) { status(error.message, true); }
});

const matterPath = '/matters/' + encodeURIComponent(matterId ?? '');

async function renderReviewers() {
  const reviewers = await api(matterPath + '/reviewers');
  $('reviewer-list').replaceChildren(...reviewers.map(name => {
    const row = element('li', name);
    const revoke = element('button', 'Revoke access');
    revoke.type = 'button';
    revoke.className = 'ask-light';
    revoke.setAttribute('aria-label', 'Revoke access for ' + name);
    revoke.onclick = async () => {
      revoke.disabled = true;
      try {
        await api(matterPath + '/reviewers/' + encodeURIComponent(name), {method: 'DELETE'});
        await renderReviewers();
        status('Access revoked.');
      } catch (error) { status(error.message, true); revoke.disabled = false; }
    };
    row.append(revoke);
    return row;
  }));
}

submit($('add-reviewer'), async () => {
  await api(matterPath + '/reviewers', {
    method: 'POST', headers: {'Content-Type': 'application/json'},
    body: JSON.stringify({username: $('reviewer-username').value.trim().toLowerCase()}),
  });
  await renderReviewers();
  $('reviewer-username').value = '';
  $('add-reviewer').querySelector('button').disabled = false;
  status('Reviewer access granted.');
});

const deletion = $('delete-confirmation');
$('delete-document').onclick = () => deletion.showModal();
$('cancel-delete').onclick = () => deletion.close();
submit($('delete-document-form'), async () => {
  try {
    await api(matterPath + '/documents/' + encodeURIComponent(documentId), {method: 'DELETE'});
    location.replace(matterLink(matterId));
  } catch (error) {
    deletion.close();
    throw error;
  }
});

async function init() {
  const account = await api('/account');
  if (account.pilot && !account.username) {
    $('pilot-sign-in').hidden = false;
    $('new-matter').hidden = true;
    $('matter-account').textContent = 'Sign in with your pilot account to open private matters.';
    $('empty-matter').textContent = 'Your matters appear here after sign-in.';
    return;
  }
  if (account.pilot) {
    $('pilot-sign-out').hidden = false;
    $('matter-account').textContent = 'Signed in as ' + account.username;
  } else await api('/session', {method: 'POST'});
  renderMatters(await api('/matters'));
  matterForm.querySelector('button').disabled = false;
  if (!matterId) return;
  const id = encodeURIComponent(matterId);
  const [matter, reviews] = await Promise.all([
    api('/matters/' + id), api('/matters/' + id + '/reviews'),
  ]);
  renderDocuments(matter);
  renderSavedReviews(reviews);
  if (account.pilot && mayManage) {
    $('matter-reviewers').hidden = false;
    await renderReviewers();
  }
  if (documentId && revisionNumber) {
    const path = '/matters/' + id + '/documents/' + encodeURIComponent(documentId)
      + '/versions/' + encodeURIComponent(revisionNumber);
    renderPassages(await api(path), path);
  }
}
init().catch(error => status(error.message, true));
