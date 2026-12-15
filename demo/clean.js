// The same cleaning as scripts/clean_text.py, so a pasted report looks like
// the reports the model was trained on. Keep the two in step:
// tests/test_demo.py compares them.

const NOISE_SECTIONS = [
  'apache airflow version', 'if "other airflow', 'kubernetes version', 'official helm chart version',
  'operating system', 'versions of apache airflow providers', 'apache airflow provider versions',
  'environment', 'deployment', 'are you willing to submit', 'code of conduct', 'committer',
  'under which category',
];
const USEFUL_SECTIONS = [
  'what happened', 'what you think should happen', 'what you expected to happen', 'how to reproduce',
  'anything else', 'deployment details', 'apache airflow provider(s)', 'helm chart configuration',
  'docker image customi', 'what do you see as an issue', 'solving the problem', 'body',
];

const HEADING = /^(?:#{2,4}\s+(?<form>.+)|\*\*(?<bold>[^*]+)\*\*(?<rest>.*))$/;

const EXCEPTION_LINE = /^[ \t>]*(?:[A-Za-z_]\w*\.)*[A-Z]\w*(?:Error|Exception)(?::\s*\S|$)/m;
const LOG_ERROR_LINE = /\}\s+(?:ERROR|CRITICAL)\s+-|\[(?:error|ERROR|CRITICAL)\s*\]|\bERROR\s+-\s/;

// Applied in order.
const REPLACEMENTS = [
  [/<!--[\s\S]*?-->/g, ''],
  [/!\[[^\]]*\]\([^)]*\)|<\/?(?:img|details|summary|br|p)\b[^>]*>/gi, ''],
  [/https:\/\/github\.com\/apache\/airflow\/blob\/[^/\s]+\/([^\s#)\]]+)(?:#[\w-]*)?/g, '$1'],
  [/\[([^\]\n]*)\]\([^)\s]*\)/g, '$1'],
  [/https:\/\/github\.com\/apache\/airflow\/(?:issues|pull|discussions)\/\d+\S*/g, ''],
  [/(?:apache\/airflow)?#\d+\b|\bGH-\d+\b/g, ''],
  [/https?:\/\/[^\s)>\]"']+/g, '<url>'],
  [/\d{4}-\d\d-\d\d[T ,]+\d\d:\d\d(?::\d\d)?(?:[.,]\d+)?\s*(?:Z\b|UTC\b|[+-]\d\d:?\d\d\b)?/g, '<time>'],
  [/\b[0-9a-f]{8}(?:-[0-9a-f]{4}){3}-[0-9a-f]{12}\b/gi, '<id>'],
  [/\b0x[0-9a-f]+\b/gi, '<address>'],
  [/\b(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{12,}\b/g, '<id>'],
  [/\b(?:\d{1,3}\.){3}\d{1,3}\b/g, '<ip>'],
  [/(?:[A-Za-z]:)?[^\s"'(]*\/(?:site|dist)-packages\//g, ''],
  [/(?<![\w/.])\/(?:home|usr|opt|root|var|tmp|mnt|Users|private)\/(?:[^\s"'():,]+\/)*([^\s"'():,/]+)/g, '$1'],
  [/, line \d+|(?<=\.py):\d+/g, ''],
  [/^\s*(?:_No response_|-\s*\[[ xX]\] (?:Yes,? I am willing|I agree to follow).*)\s*$/gm, ''],
  [/[ \t]+$/gm, ''],
  [/\n{3,}/g, '\n\n'],
];

const startsWithAny = (text, starts) => starts.some((start) => text.startsWith(start));
const isNoise = (section) => startsWithAny(section, NOISE_SECTIONS) && !startsWithAny(section, USEFUL_SECTIONS);
const unixLines = (text) => text.replaceAll('\r\n', '\n');

export function normalize(text) {
  return REPLACEMENTS.reduce((result, [pattern, to]) => result.replace(pattern, to), unixLines(text)).trim();
}

function hasError(text) {
  return text.includes('Traceback (most recent call last)') || EXCEPTION_LINE.test(text) || LOG_ERROR_LINE.test(text);
}

/** Return the report as [section name, lines] pairs. Text outside a section has an empty name. */
function splitSections(body) {
  const sections = [['', []]];
  let inOldNoise = false;
  for (const line of unixLines(body).replace(/<!--[\s\S]*?-->/g, '').split('\n')) {
    const groups = line.trim().match(HEADING)?.groups;
    const title = groups ? (groups.form || groups.bold).replace(/^[ *:?]+|[ *:?]+$/g, '').toLowerCase() : '';
    const last = sections.at(-1)[1];
    if (startsWithAny(title, NOISE_SECTIONS) || startsWithAny(title, USEFUL_SECTIONS)) {
      sections.push([title, [(groups.rest || '').replace(/^[ :]+/, '')]]);
      // The old form (2020-2021) has bold headings, and its noise ends with the first paragraph.
      inOldNoise = Boolean(groups.bold) && isNoise(title);
    } else if (groups?.form) {
      sections.push(['', [line]]);
      inOldNoise = false;
    } else if (inOldNoise && !line.trim() && last.some((text) => text.trim())) {
      sections.push(['', []]);
      inOldNoise = false;
    } else {
      last.push(line);
    }
  }
  return sections;
}

/** Return the parts of a bug report that describe the bug. */
export function cleanReport(body) {
  const useful = splitSections(body)
    .map(([name, lines]) => [name, lines.join('\n')])
    .filter(([name, text]) => !isNoise(name) || hasError(text))
    .map(([, text]) => text);
  return normalize(useful.join('\n'));
}
