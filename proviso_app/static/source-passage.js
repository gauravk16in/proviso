export function renderSourcePassage(container, spans, node) {
  const nodes = Array.isArray(node) ? node : [node];
  const pending = new Map(nodes.map(item => [item.span_id, item]));
  const fragment = document.createDocumentFragment();
  let jump;
  for (const span of spans) {
    const cited = pending.get(span.id);
    const row = document.createElement('div');
    row.className = 'ask-source-span';
    if (cited) {
      const points = Array.from(span.text);
      const start = cited.start - span.start;
      const end = cited.end - span.start;
      if (start < 0 || end <= start || end > points.length || points.slice(start, end).join('') !== cited.text) {
        throw new Error('The exact clause range could not be verified.');
      }
      row.classList.add('is-cited');
      row.tabIndex = -1;
      const mark = document.createElement('mark');
      mark.textContent = cited.text;
      row.append(points.slice(0, start).join(''), mark, points.slice(end).join(''));
      jump ??= row;
      pending.delete(span.id);
    } else {
      row.textContent = span.text;
    }
    fragment.append(row);
  }
  if (!jump || pending.size) throw new Error('The cited passage is unavailable.');
  container.replaceChildren(fragment);
  jump.scrollIntoView({block: 'center'});
  jump.focus({preventScroll: true});
}
