import { useEffect, useState } from 'react'
import { fetchMessages, type ChatMessage } from '../api/chat'
import { messagePreview } from '../api/chatState'

export function ReplyPreview({ chatId, messageId, messages }: {
  chatId: number; messageId: number; messages: ChatMessage[]
}) {
  const loaded = messages.find(message => message.id === messageId)
  const [original, setOriginal] = useState<ChatMessage | null>(null)
  useEffect(() => {
    setOriginal(null)
    if (loaded) return
    let alive = true
    // Fetch the original even when it is older than the current history page.
    void fetchMessages(chatId, 1, messageId + 1).then(history => {
      if (alive) setOriginal(history.find(message => message.id === messageId) ?? null)
    }).catch(() => undefined)
    return () => { alive = false }
  }, [chatId, messageId, loaded])
  return <span className="reply-indicator">↳ {messagePreview(loaded || original)}</span>
}
