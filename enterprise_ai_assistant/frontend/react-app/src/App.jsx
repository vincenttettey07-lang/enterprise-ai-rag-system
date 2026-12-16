import { useEffect, useMemo, useRef, useState } from 'react';
import { useDispatch, useSelector } from 'react-redux';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import {
  ArrowUp,
  Activity,
  Bot,
  BookOpen,
  Building2,
  Check,
  ChevronDown,
  CircleHelp,
  FileText,
  FileUp,
  History,
  LockKeyhole,
  LogOut,
  Menu,
  MessageSquareText,
  Plus,
  Search,
  ShieldCheck,
  Sparkles,
  Trash2,
  UserPlus,
  Users,
  LayoutDashboard,
  Upload,
  X,
} from 'lucide-react';
import { apiRequest } from './api.js';
import {
  acceptInvitation,
  clearChatError,
  fetchConversations,
  fetchMessages,
  restoreSession,
  sendMessage,
  signIn,
  signOut,
  startConversation,
} from './store.js';

const starterQuestions = [
  'How do I request time off?',
  'What is our remote work policy?',
  'How do I report a workplace concern?',
];

function initials(name = 'Employee') {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join('')
    .toUpperCase();
}

function dateGroup(value) {
  const date = new Date(value);
  const today = new Date();
  const yesterday = new Date();
  yesterday.setDate(today.getDate() - 1);
  if (date.toDateString() === today.toDateString()) return 'Today';
  if (date.toDateString() === yesterday.toDateString()) return 'Yesterday';
  return 'Earlier';
}

function SignInScreen({ invitationToken, onInvitationComplete }) {
  const dispatch = useDispatch();
  const { authError, authStatus, invitationError, invitationStatus } = useSelector((state) => state.workspace);
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [formError, setFormError] = useState('');
  const [activated, setActivated] = useState(false);
  const [accountKind, setAccountKind] = useState('employee');

  async function submitSignIn(event) {
    event.preventDefault();
    setFormError('');
    const result = await dispatch(signIn({ email, password }));
    if (signIn.fulfilled.match(result)) {
      const signedInAsAdmin = result.payload.user.role === 'admin';
      if ((accountKind === 'admin') !== signedInAsAdmin) {
        dispatch(signOut());
        setFormError(accountKind === 'admin'
          ? 'This account does not have administrator access.'
          : 'This is an administrator account. Choose Administrator to continue.');
      }
    }
  }

  async function submitInvitation(event) {
    event.preventDefault();
    setFormError('');
    if (password.length < 12) {
      setFormError('Use a password with at least 12 characters.');
      return;
    }
    if (password !== confirmPassword) {
      setFormError('The passwords do not match.');
      return;
    }
    const result = await dispatch(acceptInvitation({ token: invitationToken, password }));
    if (acceptInvitation.fulfilled.match(result)) {
      setActivated(true);
      onInvitationComplete();
    }
  }

  return (
    <main className="auth-page">
      <section className="auth-story" aria-label="VinBase knowledge workspace">
        <div className="auth-brand">
          <span className="brand-symbol"><BookOpen size={19} strokeWidth={2.2} /></span>
          <span>VinBase <span className="brand-light">/ Knowledge</span></span>
        </div>
        <div className="story-copy">
          <div className="eyebrow"><span /> YOUR COMPANY, IN CONTEXT</div>
          <h1>Good work starts with knowing where to look.</h1>
          <p>One trusted place for the policies, processes, and answers that help your team move forward.</p>
        </div>
        <div className="auth-assurance"><ShieldCheck size={17} /> Private to your organization</div>
        <div className="story-index" aria-hidden="true">01 <span /> 03</div>
      </section>

      <section className="auth-panel">
        <div className="mobile-brand">
          <span className="brand-symbol"><BookOpen size={19} /></span>
          <span>VinBase <span className="brand-light">/ Knowledge</span></span>
        </div>
        <div className="auth-form-wrap">
          <div className="eyebrow auth-eyebrow">{accountKind === 'admin' ? 'ADMINISTRATION' : 'EMPLOYEE WORKSPACE'}</div>
          {!invitationToken && (
            <div className="account-kind-picker" role="tablist" aria-label="Sign-in account type">
              <button type="button" role="tab" aria-selected={accountKind === 'employee'} className={accountKind === 'employee' ? 'active' : ''} onClick={() => setAccountKind('employee')}><MessageSquareText size={15} /> Employee</button>
              <button type="button" role="tab" aria-selected={accountKind === 'admin'} className={accountKind === 'admin' ? 'active' : ''} onClick={() => setAccountKind('admin')}><ShieldCheck size={15} /> Administrator</button>
            </div>
          )}
          <h2>{invitationToken ? 'Set up your account' : 'Welcome back'}</h2>
          <p className="auth-intro">
            {invitationToken
              ? 'Create a password to activate your company account.'
              : accountKind === 'admin'
                ? 'Sign in to manage people, access, documents, and the AI workspace.'
                : 'Sign in with your company account to continue.'}
          </p>

          {activated && <div className="notice success-notice"><Check size={17} /> Account activated. You can sign in now.</div>}
          {(formError || authError || invitationError) && (
            <div className="notice error-notice" role="alert">{formError || invitationError || authError}</div>
          )}

          <form className="auth-form" onSubmit={invitationToken ? submitInvitation : submitSignIn}>
            {invitationToken && (
              <div className="field-label">Invitation verified <span className="verified-tag"><ShieldCheck size={13} /> Secure link</span></div>
            )}
            {!invitationToken && (
              <label className="form-field">
                <span>Work email</span>
                <input
                  autoComplete="username"
                  autoFocus
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="you@company.com"
                  required
                />
              </label>
            )}
            <label className="form-field">
              <span>{invitationToken ? 'Create password' : 'Password'}</span>
              <input
                autoComplete={invitationToken ? 'new-password' : 'current-password'}
                autoFocus={Boolean(invitationToken)}
                minLength={invitationToken ? 12 : undefined}
                type="password"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder={invitationToken ? 'At least 12 characters' : 'Enter your password'}
                required
              />
            </label>
            {invitationToken && (
              <label className="form-field">
                <span>Confirm password</span>
                <input
                  autoComplete="new-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(event) => setConfirmPassword(event.target.value)}
                  placeholder="Enter your password again"
                  required
                />
              </label>
            )}
            <button className="button button-primary auth-submit" type="submit" disabled={authStatus === 'loading' || invitationStatus === 'loading'}>
              {authStatus === 'loading' || invitationStatus === 'loading'
                ? 'Please wait…'
                : invitationToken ? 'Activate account' : 'Sign in'}
              <ArrowUp className="button-arrow" size={17} />
            </button>
          </form>
          <div className="auth-footnote"><LockKeyhole size={14} /> Access is managed by your organization</div>
        </div>
        <footer className="auth-footer"><span>VinBase Knowledge Workspace</span><span>Support <CircleHelp size={13} /></span></footer>
      </section>
    </main>
  );
}

function ConversationSidebar({ open, onClose, search, setSearch }) {
  const dispatch = useDispatch();
  const { conversations, conversationsStatus, activeConversationId, user } = useSelector((state) => state.workspace);
  const filtered = conversations.filter((conversation) =>
    (conversation.title || 'New conversation').toLowerCase().includes(search.toLowerCase()),
  );
  const grouped = ['Today', 'Yesterday', 'Earlier'].map((group) => ({
    group,
    items: filtered.filter((conversation) => dateGroup(conversation.updated_at) === group),
  }));

  function chooseConversation(id) {
    dispatch(fetchMessages(id));
    onClose();
  }

  return (
    <>
      {open && <button className="sidebar-scrim" aria-label="Close navigation" onClick={onClose} />}
      <aside className={`sidebar ${open ? 'sidebar-open' : ''}`}>
        <div className="sidebar-head">
          <a className="app-brand" href="#workspace" aria-label="VinBase Knowledge home">
            <span className="brand-symbol"><BookOpen size={18} strokeWidth={2.2} /></span>
            <span>VinBase <span className="brand-light">/ Knowledge</span></span>
          </a>
          <button className="icon-button sidebar-close" aria-label="Close navigation" onClick={onClose}><X size={18} /></button>
        </div>

        <button className="button new-chat-button" onClick={() => { dispatch(startConversation()); onClose(); }}>
          <Plus size={17} /> New conversation <span className="new-chat-shortcut">N</span>
        </button>

        <div className="history-heading">
          <span>YOUR HISTORY</span>
          <span className="history-count">{conversations.length}</span>
        </div>
        <label className="history-search">
          <Search size={15} />
          <input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Find a conversation" aria-label="Find a conversation" />
          {search && <button type="button" className="search-clear" aria-label="Clear search" onClick={() => setSearch('')}><X size={14} /></button>}
        </label>

        <nav className="conversation-list" aria-label="Recent conversations">
          {conversationsStatus === 'loading' && <p className="sidebar-message">Loading history…</p>}
          {conversationsStatus === 'failed' && <p className="sidebar-message">History could not be loaded.</p>}
          {grouped.map(({ group, items }) => items.length > 0 && (
            <div className="history-group" key={group}>
              <div className="history-group-label">{group}</div>
              {items.map((conversation) => (
                <button
                  key={conversation.id}
                  className={`conversation-item ${activeConversationId === conversation.id ? 'conversation-active' : ''}`}
                  onClick={() => chooseConversation(conversation.id)}
                  title={conversation.title}
                >
                  <MessageSquareText size={15} />
                  <span>{conversation.title || 'New conversation'}</span>
                </button>
              ))}
            </div>
            ))}
          {conversationsStatus === 'ready' && filtered.length === 0 && (
            <p className="sidebar-message">{search ? 'No matching conversations.' : 'Your conversations will appear here.'}</p>
          )}
        </nav>

        <div className="sidebar-bottom">
          <div className="sidebar-security"><ShieldCheck size={16} /><span><strong>Private workspace</strong><small>Protected by company access</small></span></div>
          <div className="profile-row">
            <span className="avatar">{initials(user?.full_name)}</span>
            <span className="profile-copy"><strong>{user?.full_name || 'Employee'}</strong><small>{user?.email}</small></span>
            <button className="icon-button signout-button" onClick={() => dispatch(signOut())} aria-label="Sign out" title="Sign out"><LogOut size={17} /></button>
          </div>
        </div>
      </aside>
    </>
  );
}

function SourceList({ sources }) {
  const [expanded, setExpanded] = useState(false);
  if (!sources?.length) return null;

  return (
    <div className="sources-block">
      <button className="sources-toggle" onClick={() => setExpanded(!expanded)} aria-expanded={expanded}>
        <span className="sources-icon"><BookOpen size={14} /></span>
        {sources.length} {sources.length === 1 ? 'source' : 'sources'}
        <ChevronDown className={expanded ? 'chevron-open' : ''} size={15} />
      </button>
      {expanded && (
        <div className="source-list">
          {sources.map((source, index) => (
            <article className="source-item" key={`${source.source_id || source.document_name}-${index}`}>
              <div className="source-file-icon"><FileText size={16} /></div>
              <div className="source-copy">
                <strong>{source.document_name || 'Company document'}</strong>
                <span>{source.page_number != null ? `Page ${source.page_number}` : source.source_label || `Reference ${source.source_id || index + 1}`}</span>
                {source.excerpt && <p>{source.excerpt}</p>}
              </div>
            </article>
          ))}
        </div>
      )}
    </div>
  );
}

function Message({ message }) {
  const [copied, setCopied] = useState(false);
  const assistant = message.role === 'assistant';
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(message.content);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1600);
    } catch {
      setCopied(false);
    }
  }

  return (
    <article className={`message-row ${assistant ? 'assistant-row' : 'user-row'}`}>
      {assistant && <div className="assistant-mark"><Sparkles size={16} /></div>}
      <div className="message-content-wrap">
        <div className="message-author">{assistant ? 'VinBase' : 'You'}{assistant && <span>AI assistant</span>}</div>
        <div className={`message-bubble ${assistant ? 'assistant-bubble' : 'user-bubble'}`}>
          <ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content || ''}</ReactMarkdown>
        </div>
        {assistant && <SourceList sources={message.sources} />}
        {assistant && (
          <button className="copy-answer" onClick={copyAnswer} aria-label="Copy answer">
            {copied ? <Check size={14} /> : <span className="copy-glyph">▢</span>}{copied ? 'Copied' : 'Copy'}
          </button>
        )}
      </div>
    </article>
  );
}

function ChatWorkspace() {
  const dispatch = useDispatch();
  const { activeConversationId, chatError, messages, messagesStatus, sending, user } = useSelector((state) => state.workspace);
  const [draft, setDraft] = useState('');
  const bottomRef = useRef(null);
  const hasMessages = messages.length > 0;

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' });
  }, [messages, sending]);

  async function submitMessage(event) {
    event.preventDefault();
    const message = draft.trim();
    if (!message || sending) return;
    setDraft('');
    const result = await dispatch(sendMessage(message));
    if (sendMessage.fulfilled.match(result)) dispatch(fetchConversations());
  }

  function useStarter(question) {
    setDraft(question);
    dispatch(clearChatError());
  }

  return (
    <main className="chat-main">
      <header className="workspace-topbar">
        <div className="topbar-title">
          <span className="topbar-kicker">VINBASE KNOWLEDGE</span>
          <h1>Company knowledge</h1>
        </div>
        <div className="topbar-status"><span className="status-dot" /> Internal sources <LockKeyhole size={13} /></div>
      </header>

      <section className={`chat-scroll-area ${hasMessages ? 'has-messages' : ''}`} aria-label="Conversation">
        {!hasMessages && messagesStatus !== 'loading' && (
          <div className="welcome-panel">
            <div className="welcome-spark"><Sparkles size={20} /></div>
            <p className="welcome-kicker">YOUR KNOWLEDGE DESK</p>
            <h2>What would you like<br />to know, {user?.full_name?.split(' ')[0] || 'today'}?</h2>
            <p className="welcome-description">Ask a question and get a clear answer grounded in your company's approved documents.</p>
            <div className="starter-list" aria-label="Suggested questions">
              {starterQuestions.map((question) => (
                <button className="starter-question" key={question} onClick={() => useStarter(question)}>
                  <span>{question}</span><ArrowUp size={15} />
                </button>
              ))}
            </div>
          </div>
        )}
        {messagesStatus === 'loading' && (
          <div className="loading-history"><span className="spinner" /> Loading conversation…</div>
        )}
        {hasMessages && (
          <div className="message-list">
            {messages.map((message, index) => <Message key={message.id || `${message.role}-${index}`} message={message} />)}
            {sending && <div className="thinking-state"><span className="assistant-mark"><Sparkles size={15} /></span><span className="thinking-dots"><i /><i /><i /></span><span>Finding a grounded answer</span></div>}
            <div ref={bottomRef} />
          </div>
        )}
        {!hasMessages && messagesStatus === 'loading' && <div ref={bottomRef} />}
      </section>

      <div className="composer-area">
        {chatError && <div className="chat-error" role="alert"><span>{chatError}</span><button onClick={() => dispatch(clearChatError())} aria-label="Dismiss error"><X size={15} /></button></div>}
        <form className="composer" onSubmit={submitMessage}>
          <textarea
            aria-label="Ask a question"
            value={draft}
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === 'Enter' && !event.shiftKey) {
                event.preventDefault();
                event.currentTarget.form.requestSubmit();
              }
            }}
            placeholder="Ask a question about your company…"
            maxLength={4000}
            rows={1}
          />
          <div className="composer-footer">
            <span><LockKeyhole size={13} /> Your questions stay within your workspace</span>
            <div className="composer-actions">
              <span className="character-count">{draft.length > 0 ? `${draft.length}/4000` : 'Shift + Enter for a new line'}</span>
              <button className="send-button" type="submit" disabled={!draft.trim() || sending} aria-label="Send message" title="Send message">
                <ArrowUp size={19} />
              </button>
            </div>
          </div>
        </form>
        <p className="answer-disclaimer">Answers are generated from company documents. Verify critical information with its source.</p>
      </div>
    </main>
  );
}

function DocumentManager({ token, departments, roles, setError, setNotice }) {
  const [documents, setDocuments] = useState([]);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [busyDocumentId, setBusyDocumentId] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const [visibility, setVisibility] = useState('all_employees');
  const [departmentIds, setDepartmentIds] = useState([]);
  const [roleIds, setRoleIds] = useState([]);
  const [editingPermissionsId, setEditingPermissionsId] = useState(null);
  const [permissions, setPermissions] = useState(null);
  const [versions, setVersions] = useState({});
  const [replacingDocument}
