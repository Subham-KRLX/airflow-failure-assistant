import { env, pipeline } from 'https://cdn.jsdelivr.net/npm/@huggingface/transformers@4.3.2';
import { cleanReport, normalize } from './clean.js';
import { search } from './search.js';

// The rates come from scripts/confidence_levels.py on the test bugs.
const VERDICTS = {
  good: ['Good match.', 'For test bugs like this, a right file was in the list 73% of the time.'],
  possible: ['Possible match.', 'For test bugs like this, a right file was in the list 42% of the time.'],
  unsure: ['Not sure.', 'Nothing very close was found. For test bugs like this, a right file was in the list only 29% of the time.'],
  none: ['No match.', 'This does not look like any past Airflow bug. Try pasting the full error.'],
};

const $ = (id) => document.getElementById(id);
const github = (kind, number) => `https://github.com/apache/airflow/${kind}/${number}`;
const day = (time) => new Date(time).toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' });

let embed;
let bugs;
let vectors;
let example = null;

/** Make an element. Text is never read as HTML, so a title cannot add markup. */
function element(tag, text = '', attributes = {}) {
  const node = document.createElement(tag);
  node.textContent = text;
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

const link = (text, href) => element('a', text, { href, target: '_blank', rel: 'noopener' });

function fileItem({ path, named, from }) {
  const item = element('li');
  const reasons = [];
  if (named) reasons.push('named in your text');
  if (from) reasons.push(`changed by the fix of ${from} of the 5 bugs`);
  item.append(element('code', path), element('small', reasons.join(', ')));
  return item;
}

function bugItem({ bug, similarity }) {
  const item = element('li');
  const details = element('small', `similarity ${similarity.toFixed(2)}, closed ${day(bug.closed)}, fixed by `);
  bug.fixes.forEach((fix, i) => {
    if (i) details.append(', ');
    details.append(link(`#${fix.number}`, github('pull', fix.number)));
  });
  item.append(link(bug.title, github('issues', bug.number)), details);
  return item;
}

function truthItem(path, suggested) {
  const hit = suggested.has(path);
  const item = element('li');
  item.append(element('code', path), ' ', element('span', hit ? 'in the list' : 'not in the list', { class: hit ? 'hit' : 'miss' }));
  return item;
}

function show(result) {
  const [title, rate] = VERDICTS[result.level];
  $('verdict').dataset.level = result.level;
  $('verdict').replaceChildren(element('strong', title), ` ${rate}`);
  $('lists').hidden = result.level === 'none';
  $('files').replaceChildren(...result.files.map(fileItem));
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
  $('results').hidden = false;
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
    show(search(query, text, bugs, vectors, example?.opened));
    $('status').textContent = '';
    $('results').scrollIntoView({ block: 'start', behavior: matchMedia('(prefers-reduced-motion: reduce)').matches ? 'auto' : 'smooth' });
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

async function fetchFile(path) {
  const response = await fetch(path);
  if (!response.ok) throw new Error(`${path}: ${response.status}`);
  return response;
}

function showProgress({ status, file, progress }) {
  if (status === 'progress' && file.endsWith('.onnx')) {
    $('status').textContent = `Loading the model (23 MB, only the first time)… ${Math.round(progress)}%`;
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
}

$('form').addEventListener('submit', (event) => {
  event.preventDefault();
  run();
});
$('report').addEventListener('input', () => pick(null));
$('report').addEventListener('keydown', (event) => {
  if (event.key === 'Enter' && (event.metaKey || event.ctrlKey) && !$('submit').disabled) {
    event.preventDefault();
    run();
  }
});

load().catch((error) => {
  console.error(error);
  $('status').textContent = 'The model could not be loaded. Check your connection and reload the page.';
});
