import { readFileSync } from 'node:fs'
const css = readFileSync(new URL('../src/styles/tokens.css', import.meta.url), 'utf8')
const tokens = Object.fromEntries([...css.matchAll(/--([\w-]+):\s*(#[\da-fA-F]{6})\s*;/g)].map(([, name, value]) => [name, value]))
function luminance(name) {
  const color = tokens[name]
  if (!color) throw new Error(`Missing token: ${name}`)
  const channels = [1, 3, 5].map(index => parseInt(color.slice(index, index + 2), 16) / 255).map(value => value <= .04045 ? value / 12.92 : ((value + .055) / 1.055) ** 2.4)
  return .2126 * channels[0] + .7152 * channels[1] + .0722 * channels[2]
}
const checks = [
  ['text', 'asphalt', 'paper'], ['text', 'asphalt', 'concrete'], ['text', 'ink', 'paper'], ['text', 'grey', 'paper'],
  ['text', 'asphalt', 'lane-yellow'], ['text', 'paper', 'sign-green'], ['text', 'paper', 'steel'], ['text', 'paper', 'brick'], ['text', 'paper', 'grey'],
  ['text', 'sign-green', 'paper'], ['text', 'brick', 'paper'], ['text', 'asphalt', 'risk-1'], ['text', 'asphalt', 'risk-2'], ['text', 'asphalt', 'risk-3'], ['text', 'asphalt', 'paper'], ['text', 'paper', 'risk-5'],
  ['edge', 'asphalt', 'paper'], ['edge', 'asphalt', 'lane-yellow'], ['edge', 'grey', 'paper'], ['edge', 'sign-green', 'paper'], ['edge', 'lane-yellow', 'asphalt'], ['edge', 'steel', 'concrete'], ['edge', 'brick', 'concrete'],
]
let failed = false
for (const [kind, foreground, background] of checks) {
  const values = [luminance(foreground), luminance(background)].sort((a, b) => b - a)
  const ratio = (values[0] + .05) / (values[1] + .05)
  const minimum = kind === 'text' ? 4.5 : 3
  const pass = ratio >= minimum
  if (!pass) failed = true
  console.log(`${pass ? 'PASS' : 'FAIL'} ${kind} ${foreground}/${background}: ${ratio.toFixed(2)}:1 (minimum ${minimum}:1)`)
}
if (failed) process.exitCode = 1
else console.log(`PASS ${checks.length} contrast checks`)
