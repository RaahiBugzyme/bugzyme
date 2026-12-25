import test from 'node:test'
import assert from 'node:assert/strict'
import { catalog, toggleSelection, nextStep, relevantLifestyle, heading, purposeCopy, normalizeJourney, type Journey } from '../src/api/journey.ts'

for (const theme of ['genz', 'zillenial', 'millennial'] as const) {
  for (const purpose of catalog.purposes) test(`${theme}: ${purpose.id} keeps canonical purpose and distinct theme copy`, () => {
    assert.ok(purposeCopy(purpose.id, theme)); assert.ok(heading('identity', theme))
    assert.equal(catalog.purposes.filter(p => p.id === purpose.id).length, 1)
  })
}
test('fourth purpose leaves previous selections untouched', () => { const original = ['dating', 'marriage', 'friendship']; const result = toggleSelection(original, 'long_term', 3); assert.equal(result.values, original); assert.ok(result.error); assert.deepEqual(toggleSelection(original, 'marriage', 3).values, ['dating', 'friendship']) })
test('twenty interests supported, twenty-first rejected', () => { const selected = Array.from({ length: 20 }, (_, i) => String(i)); assert.ok(toggleSelection(selected, 'twenty-first').error) })
test('navigation clamps first and last steps', () => { assert.equal(nextStep(['welcome', 'review'], 'welcome', -1), 'welcome'); assert.equal(nextStep(['welcome', 'review'], 'review'), 'review') })
test('seven purposes separate outgoing and online friendship from travel without professional fields', () => { assert.ok(!relevantLifestyle(['friendship']).includes('religion')); assert.ok(relevantLifestyle(['marriage']).includes('religion')); assert.ok(relevantLifestyle(['travel']).includes('travel_style')); assert.ok(!relevantLifestyle(['friendship']).includes('travel_style')); assert.ok(relevantLifestyle(['friendship_online']).includes('skills')); assert.ok(!relevantLifestyle(['travel']).includes('skills')); assert.ok(!relevantLifestyle(['friendship']).includes('skills_needed')); assert.deepEqual(catalog.purposes.map(p => p.id), ['dating', 'long_term', 'marriage', 'friendship', 'friendship_online', 'travel', 'exploring']); assert.ok(!('business' in catalog.catalog)); assert.ok(!('business_goals' in catalog.options)) })
test('draft normalization supplies optional sections without inventing answers', () => { const normalized = normalizeJourney({ data: { welcome: { theme: 'genz' } } } as unknown as Journey); assert.deepEqual(normalized.data.privacy, {}); assert.deepEqual(normalized.data.purposes, {}); assert.equal(normalized.data.preferences.discovery.mode, 'global') })

test('seven grouped choices retain familiar names without online or offline labels', () => {
  assert.deepEqual(catalog.purposes.map(p => p.label), ['Dating', 'Long-term relationship', 'Marriage', 'Friendship & companionship', 'Conversation & learning', 'Travel, activities & partner in crime', 'Exploring'])
  assert.ok(catalog.purposes.every(p => !/online|offline|outgoing/i.test(p.label)))
  assert.ok(!relevantLifestyle(['friendship']).includes('skills'))
  assert.ok(relevantLifestyle(['friendship_online']).includes('skills'))
  assert.ok(!relevantLifestyle(['friendship_online']).includes('travel_style'))
})
