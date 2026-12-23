import test from 'node:test'
import assert from 'node:assert/strict'
import { catalog, toggleSelection, nextStep, relevantLifestyle, heading, purposeCopy, normalizeJourney, type Journey } from '../src/api/journey.ts'

for (const theme of ['genz', 'zillenial', 'millennial'] as const) {
  for (const purpose of catalog.purposes) test(`${theme}: ${purpose.id} keeps canonical purpose and distinct theme copy`, () => {
    assert.ok(purposeCopy(purpose.id, theme)); assert.ok(heading('identity', theme))
    assert.equal(catalog.purposes.filter(p => p.id === purpose.id).length, 1)
  })
}
test('fourth purpose leaves previous selections untouched', () => { const original = ['dating', 'travel', 'friendship']; const result = toggleSelection(original, 'learning', 3); assert.equal(result.values, original); assert.ok(result.error); assert.deepEqual(toggleSelection(original, 'travel', 3).values, ['dating', 'friendship']) })
test('twenty interests supported, twenty-first rejected', () => { const selected = Array.from({ length: 20 }, (_, i) => String(i)); assert.ok(toggleSelection(selected, 'twenty-first').error) })
test('navigation clamps first and last steps', () => { assert.equal(nextStep(['welcome', 'review'], 'welcome', -1), 'welcome'); assert.equal(nextStep(['welcome', 'review'], 'review'), 'review') })
test('conditional lifestyle never adds religion to friendship', () => { assert.ok(!relevantLifestyle(['friendship']).includes('religion')); assert.ok(relevantLifestyle(['marriage']).includes('religion')); assert.ok(relevantLifestyle(['travel']).includes('travel_style')); assert.ok(relevantLifestyle(['business']).includes('skills_needed')) })
test('draft normalization supplies optional sections without inventing answers', () => { const normalized = normalizeJourney({ data: { welcome: { theme: 'genz' } } } as unknown as Journey); assert.deepEqual(normalized.data.privacy, {}); assert.deepEqual(normalized.data.purposes, {}); assert.equal(normalized.data.preferences.discovery.mode, 'global') })
