// Ranking and file suggestions, the same as scripts/evaluate.py and
// scripts/confidence_levels.py. tests/test_demo.py compares them.

const TOP_BUGS = 5;
const FILE_BUGS = 10;
const TOP_FILES = 10;
const MAX_REPORT_FILES = 5;
const GOOD = 0.8;
const POSSIBLE = 0.7;
const OFF_TOPIC = 0.4;

const FRAME = /File "([^"\n]+)", line (\d+)/g;
const DAG_FILE = /(?:^|[\\/])dags[\\/]/;
const REPORT_PATH = /(?<![\w-])((?:airflow|providers|task-sdk)\/[\w/.-]+?\.py)\b/g;

/** Return the last traceback line as { path, line } when it is in the user's own DAG, or null. */
export function ownFrame(report) {
  const [, path, line] = [...report.matchAll(FRAME)].at(-1) ?? [];
  if (!path || !DAG_FILE.test(path) || path.includes('-packages')) return null;
  return { path, line };
}

/** Return Airflow files the report names, the last one named first. */
export function reportFiles(text) {
  const paths = Array.from(text.matchAll(REPORT_PATH), (match) => match[1]).reverse();
  return [...new Set(paths)].slice(0, MAX_REPORT_FILES);
}

/** Return files changed by the fixes of the found bugs, most changed first. */
export function predictFiles(found) {
  const counts = new Map();
  for (const bug of found) {
    for (const path of bug.files) counts.set(path, (counts.get(path) ?? 0) + 1);
  }
  // Sorting is stable, so ties go to the file of the better-ranked bug.
  return [...counts.keys()].sort((a, b) => counts.get(b) - counts.get(a));
}

/** named holds only files that a past fix changed, so a made-up path does not count. */
export function level(named, similarity) {
  if (similarity < OFF_TOPIC) return 'none';
  if (named.length || similarity >= GOOD) return 'good';
  return similarity >= POSSIBLE ? 'possible' : 'unsure';
}

/**
 * Find similar past bugs and the files to check first.
 *
 * vectors holds one 8-bit vector per bug. With before, only bugs closed
 * before that time count, so an old report cannot find itself. scored has
 * every bug that counted, the most similar first.
 */
export function search(query, text, bugs, vectors, before = null) {
  const size = query.length;
  const scored = [];
  bugs.forEach((bug, row) => {
    if (before && bug.closed >= before) return;
    let score = 0;
    for (let i = 0; i < size; i += 1) score += query[i] * vectors[row * size + i];
    scored.push({ bug, row, similarity: score / 127 });
  });
  scored.sort((a, b) => b.similarity - a.similarity || a.bug.number - b.bug.number);

  const found = scored.slice(0, TOP_BUGS);
  const near = scored.slice(0, FILE_BUGS).map(({ bug }) => bug);
  const named = reportFiles(text);
  const known = named.filter((path) => scored.some(({ bug }) => bug.files.includes(path)));
  const guessed = predictFiles(near).filter((path) => !named.includes(path));
  return {
    scored,
    found,
    files: [...named, ...guessed].slice(0, TOP_FILES)
      .map((path) => ({ path, named: named.includes(path), from: near.filter((bug) => bug.files.includes(path)).length })),
    level: level(known, found[0]?.similarity ?? 0),
  };
}
