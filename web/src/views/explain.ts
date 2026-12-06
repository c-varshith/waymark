import type { ExplainContribution } from '../api/contracts'

/** Top contributors by direction for the compact view; all contributions stay available. */
export function visibleContributions(all: ExplainContribution[], showAll: boolean): ExplainContribution[] {
  if (showAll) return all
  const positive = all.filter(item => item.contribution > 0).sort((a, b) => b.contribution - a.contribution).slice(0, 6)
  const negative = all.filter(item => item.contribution < 0).sort((a, b) => a.contribution - b.contribution).slice(0, 3)
  return [...positive, ...negative].sort((a, b) => Math.abs(b.contribution) - Math.abs(a.contribution))
}

export function contributionWidth(value: number, maximum: number): number {
  return maximum > 0 ? Math.min(100, Math.abs(value) / maximum * 100) : 0
}

export function explanationChanged(before: ExplainContribution[], after: ExplainContribution[]): boolean {
  if (before.length !== after.length) return true
  const byFeature = new Map(before.map(item => [item.feature, item.contribution]))
  return after.some(item => byFeature.get(item.feature) !== item.contribution)
}
