const test = require('node:test')
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { spawnSync } = require('node:child_process')
const { zstdCompressSync } = require('node:zlib')
const script = path.resolve(__dirname, '../skills/repair-deepseek-harness/scripts/trace-plugin.cjs')
const call = (target, seq = 1) => ({ type: 'tool/call', time: 1000, seq,
  data: { name: 'plugin_manager', callId: String(seq), arguments:
    JSON.stringify({ action: 'set_plugin', target, enabled: false, secret: 'hidden-text' }) } })
const reply = { type: 'tool/result', seq: 2,
  data: { message: { toolCallId: '1', isError: true, content: 'hidden-text' } } }
function run(rows, extra = [], truncate = 0) {
  const dir = fs.mkdtempSync(path.join(require('node:os').tmpdir(), 'trace-test-'))
  try {
    const log = path.join(dir, 'fixture')
    const raw = Buffer.concat(rows.map(x => zstdCompressSync(JSON.stringify(x) + '\n')))
    fs.writeFileSync(log, raw.subarray(0, raw.length - truncate))
    const result = spawnSync(process.execPath, [script, log, ...extra], { encoding: 'utf8' })
    assert(!result.stdout.includes('hidden-text') && !result.stderr.includes('hidden-text'))
    return result
  } finally { fs.rmSync(dir, { recursive: true }) }
}
test('matches result by call ID, preserves an interrupted last operation', () => {
  const r = JSON.parse(run([call('include:file-upload'), reply, call('include:commands', 3)]).stdout)
  assert.equal(r.last_event_seq, 3)
  assert.deepEqual(r.switches.map(x => x.result), ['error', 'not_recorded'])
})
test('unknown targets remain private unless requested', () => {
  const rows = [call('include:custom')]
  const r = run(rows)
  assert.equal(JSON.parse(r.stdout).other_switches, 1)
  assert(!r.stdout.includes('custom'))
  assert.equal(JSON.parse(run(rows, ['include:custom']).stdout).switches.length, 1)
})
test('partial last frame must not be reported as a missing result', () => {
  const r = run([call('include:commands'), reply], [], 3)
  assert.equal(r.status, 1)
  assert.equal(r.stdout, '')
})
