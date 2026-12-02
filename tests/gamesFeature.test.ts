import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = (path: string) => readFileSync(new URL(`../src/${path}`, import.meta.url), 'utf8')

const app = read('App.tsx')
const gamesApi = read('api/games.ts')
const gamePage = read('pages/GamePage.tsx')
const launcher = read('components/GameLauncher.tsx')
const matchesPage = read('pages/MatchesPages.tsx')
const discoverPage = read('pages/DiscoverPages.tsx')
const settingsPage = read('pages/SettingsPage.tsx')
const gamesCss = read('styles/games.css')

test('Games: immersive game route is registered behind auth', () => {
  assert.match(app, /path="\/games\/:gameId"/)
  assert.match(app, /<GamePage \/>/)
})

test('Games: both tap-only game types are available in the launcher', () => {
  assert.match(gamesApi, /'this_or_that' \| 'emoji_battle'/)
  assert.match(launcher, /gameLabels/)
  assert.match(launcher, /createGameChallenge/)
  assert.match(launcher, /Challenge/)
})

test('Games: gameplay stores taps only and submits the full answer set', () => {
  assert.match(gamePage, /submitGameAnswers/)
  assert.match(gamePage, /question_id: question\.id/)
  assert.match(gamePage, /answer: finalAnswers\[question\.id\]/)
  assert.doesNotMatch(gamePage, /<input/)
  assert.doesNotMatch(gamePage, /<textarea/)
  assert.doesNotMatch(gamePage, /contentEditable/)
})

test('Games: result comparison and one-tap icebreakers are rendered', () => {
  assert.match(gamePage, /game\.result\.map/)
  assert.match(gamePage, /game\.icebreakers\.map/)
  assert.match(gamePage, /sendTextMessage\(game\.chat_id, text\)/)
  assert.match(gamePage, /score_percent/)
  assert.match(gamePage, /declineGame/)
  assert.match(gamePage, /Not now/)
})

test('Games: entry points exist in chat, match celebration, matches and settings', () => {
  assert.match(matchesPage, /className="chat-circle-btn chat-game-btn"/)
  assert.match(matchesPage, /<GameLauncher/)
  assert.match(matchesPage, /game-pending-card/)
  assert.match(discoverPage, /Play a game/)
  assert.match(discoverPage, /<GameLauncher/)
  assert.match(settingsPage, /Games & Play/)
  assert.match(settingsPage, /toggleGameInvites/)
  assert.match(settingsPage, /toggleGameSounds/)
})

test('Games: UI ships a themed, responsive stylesheet', () => {
  assert.match(gamesCss, /\.game-launcher-sheet/)
  assert.match(gamesCss, /\.game-screen/)
  assert.match(gamesCss, /data-color-scheme='light'/)
  assert.match(gamesCss, /prefers-reduced-motion/)
  assert.match(gamesCss, /@media \(max-width: 620px\)/)
})
