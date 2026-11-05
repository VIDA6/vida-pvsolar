// Decide which conversation id a chat request may send.
// The server list is already limited to the signed-in user. An id that is
// not in that list is dropped. Nothing here picks a different existing chat.

export function conversationIdForSend({storedId = '', conversations = [], listReady = false, createdId = ''} = {}) {
  const stored = storedId || '';
  if (createdId && stored === createdId) return stored;
  if (!listReady) return stored;
  if (stored && conversations.some((item) => item && item.id === stored)) return stored;
  return '';
}

export function releaseInvalidConversation(errorCode) {
  return errorCode === 'CONVERSATION_NOT_FOUND';
}
