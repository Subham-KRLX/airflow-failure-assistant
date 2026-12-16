import { env, pipeline } from 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2';
import { cleanReport, normalize } from './clean.js';
import { Field } from './field.js';
import { ownFrame, search } from './search.js';

// The rates come from scripts/confidence_levels.py on the test bugs.
const VERDICTS = {
  own: ['Your own code'],
  good: ['Good match', 'For test bugs like this, a right file was in the list 79% of the time.'],
  possible: ['Possible match', 'For test bugs like this, a right file was in the list 48% of the time.'],
  unsure: ['Not sure', 'Nothing very close was found. For test bugs like this, a right file was in the list only 33% of the time.'],
  none: ['No match', 'This does not look like any past Airflow bug. Try pasting the full error.'],
};

// File hit@10 on the 651 test bugs, from docs/experiments.md.
const METHODS = [
  ['Keyword search', 45.0],
  ['Language model, before training', 47.5],
  ['After training on Airflow bugs', 52.4],
  ['Plus files named in the error', 59.3],
];
// Long enough to see the needles turn before the page moves on.
const SWING = 2200;
const calm = matchMedia('(prefers-reduced-motion: reduce)');

const $ = (id) => document.getElementById(id);
const github = (kind, number) => `https://github.com/apache/airflow/${kind}/${number}`;
const day = (time) => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

let embed;
let bugs;
let vectors;
let example = null;
let field;
let last = null;

/** Make an element. Text is never read as HTML, so a title cannot add markup. */
function element(tag, text = '', attributes = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

const link = (text, href) => element('a', text, { href, target: '_blank', rel: 'noopener' });

/** A path with its file name in bold, so the list can be scanned. */
function pathCode(path) {
  const cut = path.lastIndexOf('/') + 1;
  const code = element('code');
  code.append(element('span', path.slice(0, cut)), element('b', path.slice(cut)));
  return code;
}

function fileItem({ path, named, from }) {
  const item = element('li', '', named ? { class: 'named' } : {});
  const reasons = [];
  if (named) reasons.push('named in your text');
  if (from) reasons.push(`changed by the fixes of ${from} of the 10 closest bugs`);
  item.append(pathCode(path), element('small', reasons.join(', ')));
  return item;
}

function bugItem({ bug, similarity }, place) {
  const item = element('li', '', { style: `--place: ${place + 1}` });
  const body = element('div');
  const fixes = bug.fixes.map((fix) => {
    const line = element('p', 'Fixed by: ', { class: 'fix' });
    line.append(link(fix.title, github('pull', fix.number)));
    return line;
  });
  body.append(link(bug.title, github('issues', bug.number)), ...fixes, element('small', `Closed ${day(bug.closed)}`));
  item.append(element('data', similarity.toFixed(2), { value: similarity.toFixed(2), title: 'Similarity, 1 is the same text' }), body);
  return item;
}

function truthItem(path, suggested) {
  const hit = suggested.has(path);
  const item = element('li');
  item.append(pathCode(path), element('span', hit ? 'in the list' : 'not in the list', { class: hit ? 'hit' : 'miss' }));
  return item;
}

/** True for an error pasted without any words about it. */
const isBare = (text) => /^Traceback \(/.test(text) || text.split(/\s+/).length < 25;

function show(result, text) {
  const { level, own } = result;
  const [title, rate] = VERDICTS[level];
  last = result;
  $('verdict').textContent = title;
  $('rate').textContent = own
    ? `The error was raised in ${own.path.split(/[\\/]/).at(-1)}, line ${own.line}. Check that line first. It is probably not a bug in Airflow.`
    : rate;
  $('bare').hidden = Boolean(example || own || level === 'none' || !isBare(text));
  $('lists').hidden = level === 'none';
  $('files-part').hidden = Boolean(own);
  $('bugs-title').textContent = own ? 'If that line is fine, see these bugs' : 'Similar bugs and their fixes';
  $('files').replaceChildren(...result.files.map(fileItem));
  $('copy').hidden = !result.files.length;
  $('copy').textContent = 'Copy the list';
  $('no-files').hidden = result.files.length > 0;
  $('bugs').replaceChildren(...result.found.map(bugItem));

  $('example-note').hidden = !example;
  $('truth').hidden = !example;
  if (example) {
    $('example-note').replaceChildren(
      'This is ', link(`bug #${example.number}`, github('issues', example.number)),
      `, opened ${day(example.opened)}. To be fair, only bugs closed before that day are searched.`);
    const suggested = new Set(result.files.map(({ path }) => path));
    $('truth-files').replaceChildren(...example.files.map((path) => truthItem(path, suggested)));
  }
  // The entrance plays once the page moves to the results. Reading the width
  // makes the browser see that the class is gone, so it can play again.
  $('results').classList.remove('enter');
  $('results').hidden = false;
  void $('results').offsetWidth;
}

async function run() {
  const report = $('report').value;
  // Keep the text when every part of it looks like form noise.
  const text = cleanReport(report) || normalize(report);
  if (!text) {
    $('status').textContent = 'Paste an error or a bug report first.';
    $('report').focus();
    return;
  }
  $('submit').disabled = true;
  $('status').textContent = 'Searching…';
  try {
    const query = (await embed(text, { pooling: 'mean', normalize: true })).data;
    const result = search(query, text, bugs, vectors, example?.opened);
    result.own = ownFrame(report);
    if (result.own) result.level = 'own';
    show(result, text);
    turn(result);
    $('status').textContent = `${VERDICTS[result.level][0]}. ${result.level === 'none' ? '' : 'The details are below.'}`.trim();
    if (field && !calm.matches) {
      // On a phone the needles are below the form.
      const { top, bottom } = $('field').getBoundingClientRect();
      if (top < 0 || bottom > innerHeight) $('field').scrollIntoView({ block: top < 0 ? 'start' : 'end' });
      await new Promise((done) => { setTimeout(done, SWING); });
      // The text was changed while the needles turned, so stay with the form.
      if ($('report').value !== report) return;
    }
    $('results').classList.add('enter');
    $('results').scrollIntoView({ block: 'start' });
    $('verdict').focus({ preventScroll: true });
  } catch (error) {
    console.error(error);
    $('status').textContent = 'The search failed. Reload the page and try again.';
  } finally {
    $('submit').disabled = false;
  }
}

function pick(chosen) {
  example = chosen;
  for (const button of $('examples').children) {
    button.setAttribute('aria-pressed', String(Number(button.dataset.number) === chosen?.number));
  }
}

/** Show a label beside a needle, or above or below it on a narrow screen. */
function tag(row, note) {
  const bug = bugs[row];
  const { x, y } = field.place(row);
  const label = $('tag');
  label.replaceChildren(element('small', note), bug.title);
  label.hidden = false;
  const box = $('field').getBoundingClientRect();
  const hero = document.querySelector('.hero').getBoundingClientRect();
  const left = box.left - hero.left + x;
  const top = box.top - hero.top + y;
  const { offsetWidth: width, offsetHeight: height } = label;
  const edge = 12;
  const gap = 18;
  let labelLeft = left + gap;
  let labelTop = Math.max(edge, Math.min(top - height / 2, hero.height - height - edge));
  if (labelLeft + width > hero.width - edge) labelLeft = left - width - gap;
  if (labelLeft < edge) {
    labelLeft = Math.max(edge, Math.min(left - width / 2, hero.width - width - edge));
    labelTop = y > height + 2 * gap ? top - height - 2 * gap : top + 2 * gap;
  }
  label.style.left = `${labelLeft}px`;
  label.style.top = `${labelTop}px`;
}

function tagMatch() {
  if (!field?.matches.length || !last) return;
  tag(field.matches[0], `Closest match, ${last.found[0].similarity.toFixed(2)} similar`);
}

function turn({ level, scored, found }) {
  $('tag').hidden = true;
  if (!field) return;
  if (level === 'none') {
    field.calm();
    return;
  }
  field.point(scored, found.length);
  setTimeout(tagMatch, calm.matches ? 0 : 700);
}

function fit() {
  const canvas = $('field');
  const box = canvas.getBoundingClientRect();
  const room = 12;
  const solids = [...document.querySelectorAll('[data-solid]')].map((node) => node.getBoundingClientRect())
    .map((solid) => ({ left: solid.left - box.left - room, right: solid.right - box.left + room, top: solid.top - box.top - room, bottom: solid.bottom - box.top + room }))
    .filter((solid) => solid.bottom > 0 && solid.top < box.height);
  field.resize(box.width, box.height, solids);
  tagMatch();
}

function paint() {
  const style = getComputedStyle(document.documentElement);
  field.colours(style.getPropertyValue('--ink').trim(), style.getPropertyValue('--mark').trim());
}

async function raiseField() {
  const points = new Uint16Array(await (await fetchFile('data/map.bin')).arrayBuffer());
  field = new Field($('field'), points, { still: calm.matches });
  paint();
  fit();
  const changed = new ResizeObserver(fit);
  for (const node of document.querySelectorAll('.hero, [data-solid]')) changed.observe(node);
  matchMedia('(prefers-color-scheme: dark)').addEventListener('change', paint);

  const canvas = $('field');
  const leave = () => {
    field.pointer = null;
    field.hovered = -1;
    canvas.classList.remove('over');
    $('tag').hidden = true;
    tagMatch();
    field.wake();
  };
  canvas.addEventListener('pointermove', (event) => {
    if (event.pointerType !== 'mouse') return;
    const box = canvas.getBoundingClientRect();
    field.pointer = { x: event.clientX - box.left, y: event.clientY - box.top };
    const row = bugs ? field.nearest(field.pointer.x, field.pointer.y) : -1;
    if (row === field.hovered) return;
    if (row < 0) {
      leave();
      return;
    }
    field.hovered = row;
    canvas.classList.add('over');
    tag(row, `Fixed ${day(bugs[row].closed)}`);
    field.wake();
  });
  canvas.addEventListener('pointerleave', leave);
  canvas.addEventListener('click', () => {
    if (field.hovered >= 0) open(github('issues', bugs[field.hovered].number), '_blank', 'noopener');
  });
}

/** Draw 100 needles for each method: upright for a hit, fallen for a miss. */
function drawScore() {
  const svg = 'http://www.w3.org/2000/svg';
  const rows = METHODS.map(([name, rate], i) => {
    const row = element('div', '', { class: i === METHODS.length - 1 ? 'method best' : 'method' });
    const hits = Math.round(rate);
    const chart = document.createElementNS(svg, 'svg');
    chart.setAttribute('viewBox', '0 0 1000 40');
    chart.setAttribute('preserveAspectRatio', 'none');
    chart.setAttribute('role', 'img');
    chart.setAttribute('aria-label', `${hits} of 100 needles stand upright`);
    for (let n = 0; n < 100; n += 1) {
      const needle = document.createElementNS(svg, 'path');
      const x = n * 10 + 5;
      needle.setAttribute('d', `M${x} 0 ${x + 2.6} 40H${x - 2.6}z`);
      needle.setAttribute('class', n < hits ? 'down' : 'off down');
      needle.style.transitionDelay = `${n * 7}ms`;
      chart.append(needle);
    }
    row.append(element('p', name), chart, element('strong', `${rate.toFixed(1)}%`));
    return row;
  });
  $('methods').replaceChildren(...rows);
  const seen = new IntersectionObserver((entries) => {
    for (const { isIntersecting, target } of entries) {
      if (!isIntersecting) continue;
      for (const needle of target.querySelectorAll('path:not(.off)')) needle.classList.remove('down');
      seen.unobserve(target);
    }
  }, { threshold: 0.4 });
  rows.forEach((row) => seen.observe(row));
}

async function fetchFile(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response;
}

function showProgress({ status, file, progress }) {
  if (status === 'progress' && file.endsWith('.onnx')) {
    $('status').textContent = `Loading the model (23 MB, only the first time)… ${Math.round(progress)}%`;
    field?.load(progress / 100);
  }
}

async function load() {
  env.allowRemoteModels = false;
  env.allowLocalModels = true;
  // A path, not a full URL: with a URL the library does not find the tokenizer.
  env.localModelPath = new URL('data/', import.meta.url).pathname;
  let examples;
  [embed, bugs, vectors, examples] = await Promise.all([
    pipeline('feature-extraction', 'model', { dtype: 'q8', device: 'wasm', progress_callback: showProgress }),
    fetchFile('data/bugs.json').then((response) => response.json()),
    fetchFile('data/vectors.bin').then((response) => response.arrayBuffer()).then((buffer) => new Int8Array(buffer)),
    fetchFile('data/examples.json').then((response) => response.json()),
  ]);

  $('count').textContent = bugs.length.toLocaleString('en');
  $('updated').textContent = `, up to ${day(bugs.reduce((latest, bug) => (bug.closed > latest ? bug.closed : latest), ''))}`;
  $('examples').replaceChildren(...examples.map((item) => {
    const button = element('button', item.label, { type: 'button', 'data-number': item.number, 'aria-pressed': 'false' });
    button.addEventListener('click', () => {
      $('report').value = item.text;
      pick(item);
      run();
    });
    return button;
  }));
  $('submit').disabled = false;
  $('status').textContent = 'Ready.';
  field?.load(1);
}

$('form').addEventListener('submit', (event) => {
  event.preventDefault();
  run();
});
$('report').addEventListener('input', () => {
  pick(null);
  field?.blow();
  $('tag').hidden = true;
  if (embed) $('status').textContent = '';
});
for (const id of ['again', 'paste']) {
  $(id).addEventListener('click', (event) => {
    event.preventDefault();
    scrollTo({ top: 0 });
    $('report').focus({ preventScroll: true });
    $('report').select();
  });
}
$('copy').addEventListener('click', async () => {
  try {
    await navigator.clipboard.writeText(last.files.map(({ path }) => path).join('\n'));
    $('copy').textContent = 'Copied';
  } catch {
    $('copy').textContent = 'Copy failed';
  }
});
$('report').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && !$('submit').disabled) {
    event.preventDefault();
    run();
  }
});

drawScore();
// The page works without the field, so a failure here must not stop the search.
raiseField().then(() => embed && field.load(1)).catch(console.error);
load().catch((error) => {
  console.error(error);
  $('status').textContent = 'The model could not be loaded. Check your connection and reload the page.';
});
