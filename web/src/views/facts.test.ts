/// <reference types="node" />
import { readFileSync } from 'node:fs'
import { expect, it } from 'vitest'
import limits from '../api/limits.json'
it('keeps offline limits identical to the saved backend card', () => {
  const card = JSON.parse(readFileSync(new URL('../../../docs/contract/model_card.json', import.meta.url), 'utf8'))
  expect(limits).toEqual(card.limits)
})
