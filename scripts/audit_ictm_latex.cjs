// Run from the repo with Node and the backend Python environment available.
// An optional first argument selects the Python executable.
const { execFileSync } = require('node:child_process')
const { writeFileSync } = require('node:fs')
const { resolve } = require('node:path')
const { render } = require('../ictm-reader/tests/render-math.cjs')

const root = resolve(__dirname, '..')
const exportRows = `
import hashlib, json
from pathlib import Path
import queries
from serializers import serialize_problem

conn = queries.get_connection(Path("data/problems.db"), ("ICTM",))
rows = conn.execute(f"""
    SELECT {queries._PROBLEM_COLUMNS} FROM problems p
    JOIN competitions c USING (competition_id)
    WHERE c.short_name = 'ICTM' AND p.review_status = 'approved'
    ORDER BY p.problem_id
""")
print(json.dumps([
    (r["problem_id"], hashlib.sha256(r["problem_text"].encode()).hexdigest(),
     serialize_problem(conn, r)["problem_text"]) for r in rows
]))
`
const rows = JSON.parse(execFileSync(process.argv[2] || 'python', ['-c', exportRows],
  { cwd: root, encoding: 'utf8', maxBuffer: 64 * 1024 * 1024 }))

const excluded = {}
for (const [id, digest, prompt] of rows) {
  const html = render(prompt)
  const visible = html.replace(/<math\b[^>]*>[\s\S]*?<\/math>/g, '').replace(/<[^>]+>/g, '')
  // Some imports decoded TeX backslashes as control characters (e.g. tab + "heta").
  // Count these only if the damaged command name survives the renderer's repairs.
  const damaged = prompt.matchAll(/(?:[\x08\x0c]([a-z]+)|\t(ext(?:it|bf|less)?|heta|riangle|imes|hinspace|an)|\r(oot)|\n(abla|olinebreak))\b/g)
  const showsDamagedName = Array.from(damaged).some(match => {
    const name = match.slice(1).find(Boolean)
    return new RegExp('(?:^|[^a-z])' + name + '(?![a-z])').test(visible)
  })
  if (/katex-error|katex-fallback|color:#cc0000/.test(html) ||
      /\\(?:[a-zA-Z]{2,}|[[\]()])/.test(visible) || showsDamagedName) {
    excluded[id] = digest
  }
}
writeFileSync(resolve(root, 'data/ictm_bad_latex_prompts.json'), JSON.stringify(excluded, null, 2) + '\n')
console.log('Flagged %d of %d ICTM prompts.', Object.keys(excluded).length, rows.length)
