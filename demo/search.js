// Ranking and file suggestions, the same as scripts/evaluate.py and
// scripts/confidence_levels.py. tests/test_demo.py compares them.

const TOP_BUGS = 5;
const TOP_FILES = 10;
const MAX_REPORT_FILES = 5;
const GOOD = 0.8;
const POSSIBLE = 0.7;
const OFF_TOPIC = 0.4;

const REPORT_PATH = /(?<![\w-])((?:airflow|providers|task-sdk)\/[\w/.-]+?\.py)\b/g;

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

export function level(named, similarity) {
  if (named.length || similarity >= GOOD) return 'good';
  if (similarity >= POSSIBLE) return 'possible';
  return similarity >= OFF_TOPIC ? 'unsure' : 'none';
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
  const named = reportFiles(text);
  const guessed = predictFiles(found.map(({ bug }) => bug)).filter((path) => !named.includes(path));
  return {
    scored,
    found,
    files: [...named, ...guessed].slice(0, TOP_FILES)
      .map((path) => ({ path, named: named.includes(path), from: found.filter(({ bug }) => bug.files.includes(path)).length })),
    level: level(named, found[0]?.similarity ?? 0),
  };
}
