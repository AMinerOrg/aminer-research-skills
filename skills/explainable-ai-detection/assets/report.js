// The report is self-contained. Only reviewed cards have source coordinates.
const source = document.getElementById('passage');
const cards = [...document.querySelectorAll('.feature')];
const tabs = [...document.querySelectorAll('[data-side]')];
const clear = document.getElementById('clear');
const locationLabel = document.getElementById('location');
const steps = document.getElementById('steps');
const overview = document.getElementById('overview');
const chars = Array.from(source.textContent); // Python offsets count Unicode code points.
const features = cards.map(card => ({
  card, side: card.closest('section').className,
  spans: JSON.parse(card.dataset.spans), focus: Number(card.dataset.focus),
  weight: Math.abs(Number(card.dataset.weight)),
}));

// Split overlapping hits at their boundaries so each character appears just once.
const edges = new Set([0, chars.length]);
for (const f of features) for (const [start, end] of f.spans) {
  edges.add(start);
  edges.add(end);
}
const offsets = [...edges].sort((a, b) => a - b);
const pieces = [];
const fragment = document.createDocumentFragment();
for (let i = 1; i < offsets.length; i++) {
  const start = offsets[i - 1], end = offsets[i];
  const text = chars.slice(start, end).join('');
  const hits = [];
  for (const f of features) {
    const index = f.spans.findIndex(([a, b]) => a <= start && end <= b);
    if (index >= 0) hits.push({f, index});
  }
  if (!hits.length) {
    fragment.append(text);
    continue;
  }
  const node = document.createElement('span');
  // Keep a word's leading space outside the highlight when it wraps to a new line.
  const word = text.trimStart();
  if (word) fragment.append(text.slice(0, text.length - word.length));
  else node.dataset.space = /[\n\r]/.test(text) ? '↵' : text.includes('\t') ? '⇥' : '␣';
  node.textContent = word || text;
  hits.sort((a, b) => b.f.weight - a.f.weight);
  node.onclick = () => {
    const hit = selected ? hits.find(h => h.f === selected) : hits[0];
    if (!hit) return;
    switchSide(hit.f.side);
    choose(hit.f, hit.index);
    reveal(hit.f.card.closest('.lists'), hit.f.card);
  };
  pieces.push({node, hits});
  fragment.append(node);
}
source.replaceChildren(fragment);

let selected = null, cursor = 0, savedScroll = null;
function reveal(box, node) {
  const top = node.getBoundingClientRect().top - box.getBoundingClientRect().top;
  if (top < 8 || top + node.offsetHeight > box.clientHeight - 8)
    box.scrollTop += top - box.clientHeight / 3;
}

function paint(feature, index) {
  let current;
  for (const {node, hits} of pieces) {
    const hit = feature ? hits.find(h => h.f === feature) : hits[0];
    node.className = hit ? 'hit ' + hit.f.side : '';
    if (feature && hit?.index === index) {
      node.classList.add('current');
      current ??= node;
    }
  }
  overview.hidden = !!feature;
  locationLabel.hidden = !feature;
  locationLabel.className = feature?.side || '';
  if (feature) {
    document.getElementById('position').textContent =
      '#' + feature.card.dataset.id + ' · ' + (index + 1) + ' / ' + feature.spans.length;
    document.getElementById('reviewed').hidden = index !== feature.focus;
  }
  if (current) reveal(source, current);
}

function choose(feature, index = feature?.focus) {
  savedScroll = null;
  selected = feature;
  cursor = index;
  for (const f of features) f.card.setAttribute('aria-pressed', f === feature);
  clear.hidden = !feature;
  steps.hidden = !feature || feature.spans.length < 2;
  paint(feature, index);
  if (feature && matchMedia('(max-width: 760px)').matches)
    source.closest('article').scrollIntoView({block: 'nearest'});
}

function switchSide(side) {
  for (const tab of tabs) tab.setAttribute('aria-pressed', tab.dataset.side === side);
  for (const list of document.querySelectorAll('.lists section')) list.hidden = list.className !== side;
}

for (const tab of tabs) tab.onclick = () => {
  if (tab.getAttribute('aria-pressed') === 'true') return;
  choose(null);
  switchSide(tab.dataset.side);
  document.querySelector('.lists').scrollTop = 0;
};
for (const f of features) {
  f.card.onclick = () => choose(selected === f ? null : f);
  f.card.onpointerenter = event => {
    if (selected || event.pointerType !== 'mouse') return;
    savedScroll = source.scrollTop;
    paint(f, f.focus);
  };
  f.card.onpointerleave = event => {
    if (savedScroll === null || event.pointerType !== 'mouse') return;
    paint(null);
    source.scrollTop = savedScroll;
    savedScroll = null;
  };
}
for (const button of steps.children) button.onclick = () => {
  const n = selected.spans.length;
  choose(selected, (cursor + Number(button.dataset.step) + n) % n);
};
clear.onclick = () => choose(null);
document.addEventListener('keydown', event => {
  if (event.key === 'Escape') choose(null);
});
if (features.length) {
  switchSide(features[0].side);
  choose(null);
  document.body.classList.add('linked');
}

// Swap only text labels, leaving the passage, selection and hit cursor intact.
const languages = document.getElementById('languages');
const root = document.documentElement;
for (const button of languages.children) {
  button.setAttribute('aria-pressed', button.dataset.lang === root.lang);
  button.onclick = () => {
    if (root.lang === button.dataset.lang) return;
    root.lang = button.dataset.lang;
    for (const label of document.querySelectorAll('[data-other]')) {
      const text = label.textContent;
      label.textContent = label.dataset.other;
      label.dataset.other = text;
    }
    document.title = document.querySelector('h1').textContent + ' · DetectorScope';
    for (const option of languages.children) option.setAttribute('aria-pressed', option === button);
    if (selected) reveal(selected.card.closest('.lists'), selected.card);
  };
}
languages.hidden = false;
