import assert from 'node:assert/strict';
import test from 'node:test';

import {conversationIdForSend, releaseInvalidConversation} from '../frontend/vida-ui/conversation-state.js';

test('an empty account does not keep a stored id that is absent from its list', () => {
  assert.equal(conversationIdForSend({
    storedId: 'old-conversation',
    conversations: [],
    listReady: true,
    createdId: '',
  }), '');
});

test('a listed conversation survives refresh', () => {
  assert.equal(conversationIdForSend({
    storedId: 'mine',
    conversations: [{id: 'mine'}],
    listReady: true,
  }), 'mine');
});

test('a conversation created in this session can be used before the list refreshes', () => {
  assert.equal(conversationIdForSend({
    storedId: 'fresh',
    conversations: [],
    listReady: true,
    createdId: 'fresh',
  }), 'fresh');
});

test('new chat sends no previous id', () => {
  assert.equal(conversationIdForSend({
    storedId: '',
    conversations: [{id: 'mine'}],
    listReady: true,
    createdId: '',
  }), '');
});

test('a missing conversation is not replaced with another listed chat', () => {
  assert.equal(conversationIdForSend({
    storedId: 'deleted-or-foreign',
    conversations: [{id: 'someone-else-not-really'}],
    listReady: true,
  }), '');
});

test('retry releases only a missing conversation and keeps the attempt for other errors', () => {
  assert.equal(releaseInvalidConversation('CONVERSATION_NOT_FOUND'), true);
  assert.equal(releaseInvalidConversation('LLM_REQUEST_REJECTED'), false);
  assert.equal(releaseInvalidConversation('QUOTA_EXHAUSTED'), false);
});
