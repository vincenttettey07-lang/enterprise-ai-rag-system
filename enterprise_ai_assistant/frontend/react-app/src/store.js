import { configureStore, createAsyncThunk, createSlice } from '@reduxjs/toolkit';
import { apiRequest } from './api.js';

const savedToken = sessionStorage.getItem('enterprise_access_token');

export const restoreSession = createAsyncThunk('workspace/restoreSession', async (_, { getState }) => {
  const token = getState().workspace.token;
  if (!token) return null;
  return apiRequest('/auth/me', { token });
});

export const signIn = createAsyncThunk('workspace/signIn', async ({ email, password }) => {
  const form = new URLSearchParams({ username: email.trim().toLowerCase(), password });
  const result = await apiRequest('/auth/login', {
    method: 'POST',
    headers: { 'Content-Type': 'application/x-www-form-urlencoded' },
    body: form,
  });
  const user = await apiRequest('/auth/me', { token: result.access_token });
  sessionStorage.setItem('enterprise_access_token', result.access_token);
  return { token: result.access_token, user };
});

export const acceptInvitation = createAsyncThunk('workspace/acceptInvitation', async ({ token, password }) => {
  return apiRequest('/auth/invitations/accept', {
    method: 'POST',
    body: JSON.stringify({ token, password }),
  });
});

export const fetchConversations = createAsyncThunk('workspace/fetchConversations', async (_, { getState }) => {
  return apiRequest('/chat/conversations', { token: getState().workspace.token });
});

export const fetchMessages = createAsyncThunk('workspace/fetchMessages', async (conversationId, { getState }) => {
  return apiRequest(`/chat/conversations/${conversationId}/messages`, {
    token: getState().workspace.token,
  });
});

export const sendMessage = createAsyncThunk('workspace/sendMessage', async (message, { getState }) => {
  const { token, activeConversationId } = getState().workspace;
  return apiRequest('/chat', {
    method: 'POST',
    token,
    body: JSON.stringify({ message, conversation_id: activeConversationId }),
  });
});

const workspaceSlice = createSlice({
  name: 'workspace',
  initialState: {
    token: savedToken,
    user: null,
    authStatus: savedToken ? 'loading' : 'ready',
    authError: null,
    invitationStatus: 'idle',
    invitationError: null,
    conversations: [],
    conversationsStatus: 'idle',
    activeConversationId: null,
    messages: [],
    messagesStatus: 'idle',
    sending: false,
    chatError: null,
  },
  reducers: {
    startConversation(state) {
      state.activeConversationId = null;
      state.messages = [];
      state.messagesStatus = 'idle';
      state.chatError = null;
    },
    signOut(state) {
      sessionStorage.removeItem('enterprise_access_token');
      state.token = null;
      state.user = null;
      state.authStatus = 'ready';
      state.authError = null;
      state.conversations = [];
      state.activeConversationId = null;
      state.messages = [];
      state.chatError = null;
    },
    clearChatError(state) {
      state.chatError = null;
    },
  },
  extraReducers(builder) {
    builder
      .addCase(restoreSession.pending, (state) => {
        state.authStatus = 'loading';
      })
      .addCase(restoreSession.fulfilled, (state, action) => {
        state.authStatus = 'ready';
        state.user = action.payload;
        if (!action.payload) state.token = null;
      })
      .addCase(restoreSession.rejected, (state) => {
        sessionStorage.removeItem('enterprise_access_token');
        state.token = null;
        state.user = null;
        state.authStatus = 'ready';
      })
      .addCase(signIn.pending, (state) => {
        state.authStatus = 'loading';
        state.authError = null;
      })
      .addCase(signIn.fulfilled, (state, action) => {
        state.token = action.payload.token;
        state.user = action.payload.user;
        state.authStatus = 'ready';
        state.authError = null;
      })
      .addCase(signIn.rejected, (state, action) => {
        state.authStatus = 'ready';
        state.authError = action.error.message || 'Sign in failed.';
      })
      .addCase(acceptInvitation.pending, (state) => {
        state.invitationStatus = 'loading';
        state.invitationError = null;
      })
      .addCase(acceptInvitation.fulfilled, (state) => {
        state.invitationStatus = 'succeeded';
      })
      .addCase(acceptInvitation.rejected, (state, action) => {
        state.invitationStatus = 'failed';
        state.invitationError = action.error.message || 'Could not activate this account.';
      })
      .addCase(fetchConversations.pending, (state) => {
        state.conversationsStatus = 'loading';
      })
      .addCase(fetchConversations.fulfilled, (state, action) => {
        state.conversations = action.payload;
        state.conversationsStatus = 'ready';
      })
      .addCase(fetchConversations.rejected, (state) => {
        state.conversationsStatus = 'failed';
      })
      .addCase(fetchMessages.pending, (state, action) => {
        state.activeConversationId = action.meta.arg;
        state.messages = [];
        state.messagesStatus = 'loading';
        state.chatError = null;
      })
      .addCase(fetchMessages.fulfilled, (state, action) => {
        if (state.activeConversationId !== action.payload.conversation_id) return;
        state.messages = action.payload.messages;
        state.messagesStatus = 'ready';
      })
      .addCase(fetchMessages.rejected, (state, action) => {
        if (state.activeConversationId !== action.meta.arg) return;
        state.messagesStatus = 'failed';
        state.chatError = action.error.message || 'Could not load this conversation.';
      })
      .addCase(sendMessage.pending, (state, action) => {
        state.sending = true;
        state.chatError = null;
        state.messagesStatus = 'ready';
        state.messages.push({ role: 'user', content: action.meta.arg });
      })
      .addCase(sendMessage.fulfilled, (state, action) => {
        state.sending = false;
        state.activeConversationId = action.payload.conversation_id;
        state.messages.push({
          role: 'assistant',
          content: action.payload.answer,
          sources: action.payload.sources,
        });
      })
      .addCase(sendMessage.rejected, (state, action) => {
        state.sending = false;
        state.chatError = action.error.message || 'The assistant could not respond.';
      });
  },
});

export const { startConversation, signOut, clearChatError } = workspaceSlice.actions;

export const store = configureStore({
  reducer: { workspace: workspaceSlice.reducer },
});