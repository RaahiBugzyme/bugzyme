import { apiRequest } from './client.ts'

export type GameType = 'this_or_that' | 'emoji_battle'
export type GameStatus = 'active' | 'completed' | 'declined' | 'expired'

export interface GameOption {
  value: string
  label: string
  emoji: string
}

export interface GameQuestion {
  id: string
  prompt: string
  options: GameOption[]
}

export interface GamePartner {
  user_id: number
  name: string
  photo_url: string | null
}

export interface GameSummary {
  id: number
  match_id: number
  chat_id: number
  game_type: GameType
  status: GameStatus
  role: 'creator' | 'invitee'
  partner: GamePartner
  created_at: string
  expires_at: string
  completed_at: string | null
  score: number | null
  total: number | null
  score_percent: number | null
  my_answered: boolean
  partner_answered: boolean
  awaiting_me: boolean
}

export interface GameResultRow {
  question_id: string
  prompt: string
  my_answer: string
  partner_answer: string
  my_label: string
  partner_label: string
  same: boolean
}

export interface GameDetail extends GameSummary {
  questions: GameQuestion[]
  my_answers: Record<string, string>
  result: GameResultRow[]
  icebreakers: string[]
}

export interface GameListResponse {
  games: GameSummary[]
  incoming_count: number
}

export interface GamePreferences {
  invites_enabled: boolean
  sounds_enabled: boolean
}

export interface GameAnswerInput {
  question_id: string
  answer: string
}

export function fetchGames(params: { matchId?: number; chatId?: number } = {}) {
  const query = new URLSearchParams()
  if (params.matchId) query.set('match_id', String(params.matchId))
  if (params.chatId) query.set('chat_id', String(params.chatId))
  const suffix = query.toString() ? `?${query.toString()}` : ''
  return apiRequest<GameListResponse>(`/api/v1/games${suffix}`)
}

export function fetchGame(gameId: number) {
  return apiRequest<GameDetail>(`/api/v1/games/${gameId}`)
}

export function createGameChallenge(matchId: number, gameType: GameType) {
  return apiRequest<GameDetail>('/api/v1/games/challenges', {
    method: 'POST',
    body: JSON.stringify({ match_id: matchId, game_type: gameType }),
  })
}

export function submitGameAnswers(gameId: number, answers: GameAnswerInput[]) {
  return apiRequest<GameDetail>(`/api/v1/games/${gameId}/answers`, {
    method: 'POST',
    body: JSON.stringify({ answers }),
  })
}

export function declineGame(gameId: number) {
  return apiRequest<GameDetail>(`/api/v1/games/${gameId}/decline`, { method: 'POST' })
}

export function fetchGameSettings() {
  return apiRequest<GamePreferences>('/api/v1/games/settings')
}

export function updateGameSettings(input: Partial<GamePreferences>) {
  return apiRequest<GamePreferences>('/api/v1/games/settings', {
    method: 'PATCH',
    body: JSON.stringify(input),
  })
}

export function clearGameHistory() {
  return apiRequest<{ deleted: number }>('/api/v1/games/history', { method: 'DELETE' })
}

export const gameLabels: Record<GameType, { title: string; emoji: string; tagline: string; description: string }> = {
  this_or_that: {
    title: 'This or That',
    emoji: '🎯',
    tagline: '10 quick taps',
    description: 'Same questions, different choices. See how alike you two are.',
  },
  emoji_battle: {
    title: 'Emoji Battle',
    emoji: '😍',
    tagline: '6 emoji, 10 rounds',
    description: 'Pick one emoji for each situation. Same energy = point.',
  },
}
