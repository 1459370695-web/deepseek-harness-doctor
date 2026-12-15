// Offline, opt-in inspection of one Harness v4 log. Never print arbitrary payloads.
const fs = require('node:fs')
const { zstdDecompressSync } = require('node:zlib')

// A partial last frame could hide the tool result. Check block boundaries first.
function frameEnd(raw, start) {
  if (raw.readUInt32LE(start) !== 0xfd2fb528) throw Error()
  const flags = raw.readUInt8(start + 4)
  const single = Boolean(flags & 32)
  let pos = start + 5 + (single ? 0 : 1) + [0, 1, 2, 4][flags & 3]
  pos += [single ? 1 : 0, 2, 4, 8][flags >>> 6]
  for (;;) {
    const block = raw.readUIntLE(pos, 3)
    const kind = (block >>> 1) & 3
    if (kind === 3) throw Error()
    pos += 3 + (kind === 1 ? 1 : block >>> 3)
    if (block & 1) break
  }
  if (flags & 4) pos += 4
  if (pos > raw.length) throw Error()
  return pos
}

function inspect(path, extra) {
  const limit = 64 * 1024 * 1024
  const stat = fs.statSync(path)
  if (!stat.isFile() || !stat.size || stat.size > limit) throw Error()
  const raw = fs.readFileSync(path)
  const targets = new Set(['include:commands', 'include:dsh-prompt-commands',
    'include:dsh-memory', 'include:dsh-cmdlist-probe', 'include:session',
    'include:session-controller', 'include:file-upload', 'include:ui-workspace',
    'include:ui-conversation', ...extra])
  const calls = new Map()
  let last = null, decoded = 0, otherSwitches = 0
  for (let offset = 0; offset < raw.length;) {
    const end = frameEnd(raw, offset)
    const buffer = zstdDecompressSync(raw.subarray(offset, end), {
      maxOutputLength: 16 * 1024 * 1024
    })
    decoded += buffer.length
    if (decoded > limit * 4) throw Error()
    offset = end
    for (const line of buffer.toString('utf8').split('\n')) {
      if (!line.trim()) continue
      const { type, seq, time, data } = JSON.parse(line)
      if (!Number.isSafeInteger(seq)) {
        if (type === 'session') continue
        throw Error()
      }
      last = seq
      if (type === 'tool/result') {
        const call = calls.get(data?.message?.toolCallId)
        if (call) call.result = data.message.isError ? 'error' : 'recorded'
      }
      if (type !== 'tool/call' || data?.name !== 'plugin_manager') continue
      const args = typeof data.arguments === 'string' ? JSON.parse(data.arguments) : data.arguments
      if (args?.action !== 'set_plugin') continue
      if (!targets.has(args.target)) { otherSwitches++; continue }
      if (calls.has(data.callId)) throw Error()
      if (typeof args.enabled !== 'boolean' || !data.callId || !Number.isSafeInteger(time)) throw Error()
      calls.set(data.callId, { seq, utc: new Date(time).toISOString(),
        target: args.target, enabled: args.enabled, result: 'not_recorded' })
    }
  }
  if (last === null) throw Error()
  return { last_event_seq: last, other_switches: otherSwitches, switches: [...calls.values()] }
}

const extra = process.argv.slice(3)
if (!process.argv[2] || !zstdDecompressSync ||
    extra.some(id => !/^include:[a-zA-Z0-9._-]{1,128}$/.test(id))) {
  console.error('Usage: node trace-plugin.cjs /path/to/session.v4.jsonl.zstd [include:plugin-id ...] (Node 24 with Zstd)')
  process.exitCode = 2
} else {
  try { console.log(JSON.stringify(inspect(process.argv[2], extra), null, 2)) }
  catch {
    console.error('Cannot verify this log. Check the file, format, size and Node Zstd support.')
    process.exitCode = 1
  }
}
