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
      <section className="auth-story" aria-label="Enterprise knowledge workspace">
        <div className="auth-brand">
          <span className="brand-symbol"><BookOpen size={19} strokeWidth={2.2} /></span>
          <span>Northstar <span className="brand-light">/ Knowledge</span></span>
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
          <span>Northstar <span className="brand-light">/ Knowledge</span></span>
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
        <footer className="auth-footer"><span>Northstar Knowledge Workspace</span><span>Support <CircleHelp size={13} /></span></footer>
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
          <a className="app-brand" href="#workspace" aria-label="Northstar Knowledge home">
            <span className="brand-symbol"><BookOpen size={18} strokeWidth={2.2} /></span>
            <span>Northstar <span className="brand-light">/ Knowledge</span></span>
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
        <div className="message-author">{assistant ? 'Northstar' : 'You'}{assistant && <span>AI assistant</span>}</div>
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
          <span className="topbar-kicker">KNOWLEDGE WORKSPACE</span>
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
  const [replacingDocumentId, setReplacingDocumentId] = useState(null);

  async function refreshDocuments() {
    setDocuments(await apiRequest('/admin/documents', { token }));
  }

  async function refreshDocumentList() {
    setError('');
    setRefreshing(true);
    try {
      await refreshDocuments();
    } catch (refreshError) {
      setError(refreshError.message);
    } finally {
      setRefreshing(false);
    }
  }

  useEffect(() => {
    let active = true;
    apiRequest('/admin/documents', { token })
      .then((items) => {
        if (active) setDocuments(items);
      })
      .catch((loadError) => {
        if (active) setError(loadError.message);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => { active = false; };
  }, [token, setError]);

  function toggleSelection(selected, setSelected, id) {
    setSelected(selected.includes(id)
      ? selected.filter((item) => item !== id)
      : [...selected, id]);
  }

  async function uploadDocument(event) {
    event.preventDefault();
    if (!uploadFile) return;
    const form = event.currentTarget;
    setError('');
    setNotice('');
    setUploading(true);
    const formData = new FormData();
    formData.append('file', uploadFile);
    formData.append('visibility', visibility);
    if (['selected_departments', 'departments_and_roles'].includes(visibility)) {
      departmentIds.forEach((id) => formData.append('department_ids', String(id)));
    }
    if (['selected_roles', 'departments_and_roles'].includes(visibility)) {
      roleIds.forEach((id) => formData.append('role_ids', String(id)));
    }

    try {
      const document = await apiRequest('/admin/documents', {
        token,
        method: 'POST',
        body: formData,
      });
      try {
        await apiRequest(`/admin/documents/${document.id}/process`, { token, method: 'POST' });
        setNotice('Document uploaded. Indexing has been queued.');
      } catch (queueError) {
        setError(`Document uploaded, but indexing could not be queued: ${queueError.message}`);
      }
      setUploadFile(null);
      form.reset();
      await refreshDocuments();
    } catch (uploadError) {
      setError(uploadError.message);
    } finally {
      setUploading(false);
    }
  }

  async function processDocument(document) {
    setError('');
    setNotice('');
    setBusyDocumentId(document.id);
    try {
      await apiRequest(`/admin/documents/${document.id}/process`, { token, method: 'POST' });
      setNotice(`Indexing queued for ${document.original_filename}.`);
      await refreshDocuments();
    } catch (processError) {
      setError(processError.message);
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function deleteDocument(document) {
    if (!window.confirm(`Delete "${document.original_filename}" and remove all its versions from the knowledge base?`)) return;
    setError('');
    setNotice('');
    setBusyDocumentId(document.id);
    try {
      await apiRequest(`/admin/documents/${document.id}/delete`, { token, method: 'POST' });
      setNotice(`${document.original_filename} was removed from the knowledge base.`);
      await refreshDocuments();
    } catch (deleteError) {
      setError(deleteError.message);
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function replaceDocument(event, document) {
    event.preventDefault();
    const file = new FormData(event.currentTarget).get('file');
    if (!(file instanceof File) || !file.size) return;
    setError('');
    setNotice('');
    setBusyDocumentId(document.id);
    const formData = new FormData();
    formData.append('file', file);
    try {
      await apiRequest(`/admin/documents/${document.id}/replace`, {
        token,
        method: 'POST',
        body: formData,
      });
      setNotice(`A replacement version of ${document.original_filename} is queued. The current version stays active until processing succeeds.`);
      setReplacingDocumentId(null);
      await refreshDocuments();
    } catch (replaceError) {
      setError(replaceError.message);
    } finally {
      setBusyDocumentId(null);
    }
  }

  async function loadVersions(document) {
    setError('');
    try {
      const history = await apiRequest(`/admin/documents/${document.id}/versions`, { token });
      setVersions((current) => ({ ...current, [document.id]: history.versions }));
    } catch (versionError) {
      setError(versionError.message);
    }
  }

  async function editPermissions(document) {
    setError('');
    try {
      const current = await apiRequest(`/admin/documents/${document.id}/permissions`, { token });
      setPermissions(current);
      setEditingPermissionsId(document.id);
    } catch (permissionError) {
      setError(permissionError.message);
    }
  }

  async function savePermissions(event, document) {
    event.preventDefault();
    setError('');
    setNotice('');
    setBusyDocumentId(document.id);
    try {
      const result = await apiRequest(`/admin/documents/${document.id}/permissions`, {
        token,
        method: 'PATCH',
        body: JSON.stringify(permissions),
      });
      setNotice(result.vector_metadata_synchronized
        ? `Access settings updated for ${document.original_filename}.`
        : 'Access settings saved, but vector metadata synchronization failed. Check backend logs.');
      setEditingPermissionsId(null);
      setPermissions(null);
      await refreshDocuments();
    } catch (permissionError) {
      setError(permissionError.message);
    } finally {
      setBusyDocumentId(null);
    }
  }

  function permissionOptions(value, onChange, selectedDepartmentIds, setDepartmentIds, selectedRoleIds, setRoleIds, label) {
    return (
      <>
        <label className="document-visibility-field">{label}
          <select value={value} onChange={(event) => onChange(event.target.value)}>
            <option value="all_employees">All employees</option>
            <option value="admin_only">Administrators only</option>
            <option value="selected_departments">Selected departments</option>
            <option value="selected_roles">Selected roles</option>
            <option value="departments_and_roles">Selected departments and roles</option>
          </select>
        </label>
        {['selected_departments', 'departments_and_roles'].includes(value) && (
          <fieldset className="document-access-options"><legend>Departments</legend>
            {departments.filter((item) => item.is_active).map((item) => (
              <label key={item.id}><input type="checkbox" checked={selectedDepartmentIds.includes(item.id)} onChange={() => toggleSelection(selectedDepartmentIds, setDepartmentIds, item.id)} />{item.name}</label>
            ))}
            {!departments.some((item) => item.is_active) && <small>Create an active department before selecting department access.</small>}
          </fieldset>
        )}
        {['selected_roles', 'departments_and_roles'].includes(value) && (
          <fieldset className="document-access-options"><legend>Roles</legend>
            {roles.filter((item) => item.is_active).map((item) => (
              <label key={item.id}><input type="checkbox" checked={selectedRoleIds.includes(item.id)} onChange={() => toggleSelection(selectedRoleIds, setRoleIds, item.id)} />{item.name}</label>
            ))}
            {!roles.some((item) => item.is_active) && <small>Create an active role before selecting role access.</small>}
          </fieldset>
        )}
        <span className="document-access-note">
          {value === 'departments_and_roles' ? 'Users must match a selected department and a selected role.' : ''}
        </span>
      </>
    );
  }

  return (
    <>
      <section className="admin-panel">
        <div className="panel-heading"><div><span className="topbar-kicker">KNOWLEDGE BASE</span><h2>Add a company document</h2></div><span className="panel-count">20 MB maximum</span></div>
        <form className="document-upload-form" onSubmit={uploadDocument}>
          <label className="document-file-field">Document file
            <input type="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,.tif,.tiff" onChange={(event) => setUploadFile(event.target.files?.[0] || null)} required />
            <small>PDF, DOCX, TXT, PNG, JPG, WEBP, or TIFF</small>
          </label>
          {permissionOptions(
            visibility,
            (value) => {
              setVisibility(value);
              if (!['selected_departments', 'departments_and_roles'].includes(value)) setDepartmentIds([]);
              if (!['selected_roles', 'departments_and_roles'].includes(value)) setRoleIds([]);
            },
            departmentIds,
            setDepartmentIds,
            roleIds,
            setRoleIds,
            'Who can access this document?',
          )}
          <div className="document-upload-actions">
            <button className="admin-primary" type="submit" disabled={uploading || !uploadFile}>
              <Upload size={15} />{uploading ? 'Uploading…' : 'Upload and index'}
            </button>
            <span>Uploads are checked for duplicates and queued for indexing.</span>
          </div>
        </form>
      </section>

      <section className="admin-panel">
        <div className="panel-heading"><div><span className="topbar-kicker">DOCUMENT LIBRARY</span><h2>Company documents</h2></div><div className="document-library-tools"><span className="panel-count">{documents.length} current</span><button className="admin-refresh" onClick={refreshDocumentList} disabled={refreshing}>{refreshing ? 'Refreshing…' : 'Refresh'}</button></div></div>
        {loading ? <p className="empty-state">Loading documents…</p> : documents.length === 0 ? (
          <p className="empty-state document-empty">No company documents yet. Upload a file above to add it to the knowledge base.</p>
        ) : (
          <div className="document-list">
            {documents.map((document) => (
              <article className="document-card" key={document.id}>
                <div className="document-card-main">
                  <span className="document-icon"><FileText size={17} /></span>
                  <div className="document-card-copy">
                    <strong>{document.original_filename}</strong>
                    <small>{document.file_type.toUpperCase()} · {(document.file_size_bytes / (1024 * 1024)).toFixed(2)} MB · Added {new Date(document.created_at).toLocaleDateString()}</small>
                  </div>
                  <span className={`status-badge document-status status-${document.status}`}>{document.status}</span>
                  <span className="document-visibility-label">{document.visibility.replaceAll('_', ' ')}</span>
                </div>
                <div className="document-actions">
                  {document.status !== 'ready' && (
                    <button className="table-action" onClick={() => processDocument(document)} disabled={busyDocumentId === document.id || ['queued', 'processing'].includes(document.status)}>
                      <FileUp size={13} />{['queued', 'processing'].includes(document.status) ? 'Indexing' : 'Process'}
                    </button>
                  )}
                  <button className="table-action" onClick={() => editPermissions(document)} disabled={busyDocumentId === document.id}><ShieldCheck size={13} />Access</button>
                  <button className="table-action" onClick={() => loadVersions(document)}><History size={13} />Versions</button>
                  <button className="table-action" onClick={() => setReplacingDocumentId(replacingDocumentId === document.id ? null : document.id)} disabled={busyDocumentId === document.id}><Upload size={13} />Replace</button>
                  <button className="table-action document-delete-action" onClick={() => deleteDocument(document)} disabled={busyDocumentId === document.id}><Trash2 size={13} />Delete</button>
                </div>

                {editingPermissionsId === document.id && permissions && (
                  <form className="document-inline-panel" onSubmit={(event) => savePermissions(event, document)}>
                    <div className="document-permission-grid">
                      <label className="document-visibility-field">Document access
                        <select
                          value={permissions.visibility}
                          onChange={(event) => {
                            const value = event.target.value;
                            setPermissions((current) => ({
                              ...current,
                              visibility: value,
                              department_ids: ['selected_departments', 'departments_and_roles'].includes(value) ? current.department_ids : [],
                              role_ids: ['selected_roles', 'departments_and_roles'].includes(value) ? current.role_ids : [],
                            }));
                          }}
                        >
                          <option value="all_employees">All employees</option>
                          <option value="admin_only">Administrators only</option>
                          <option value="selected_departments">Selected departments</option>
                          <option value="selected_roles">Selected roles</option>
                          <option value="departments_and_roles">Selected departments and roles</option>
                        </select>
                      </label>
                      {['selected_roles', 'departments_and_roles'].includes(permissions.visibility) && (
                        <fieldset className="document-access-options"><legend>Roles</legend>
                          {roles.filter((item) => item.is_active).map((item) => (
                            <label key={item.id}><input type="checkbox" checked={permissions.role_ids.includes(item.id)} onChange={() => toggleSelection(permissions.role_ids, (next) => setPermissions((current) => ({ ...current, role_ids: next })), item.id)} />{item.name}</label>
                          ))}
                        </fieldset>
                      )}
                      {['selected_departments', 'departments_and_roles'].includes(permissions.visibility) && (
                        <fieldset className="document-access-options"><legend>Departments</legend>
                          {departments.filter((item) => item.is_active).map((item) => (
                            <label key={item.id}><input type="checkbox" checked={permissions.department_ids.includes(item.id)} onChange={() => toggleSelection(permissions.department_ids, (next) => setPermissions((current) => ({ ...current, department_ids: next })), item.id)} />{item.name}</label>
                          ))}
                        </fieldset>
                      )}
                    </div>
                    <div className="document-inline-actions">
                      <button className="admin-primary" type="submit" disabled={busyDocumentId === document.id}>Save access settings</button>
                      <button className="table-action" type="button" onClick={() => { setEditingPermissionsId(null); setPermissions(null); }}>Cancel</button>
                    </div>
                  </form>
                )}

                {replacingDocumentId === document.id && (
                  <form className="document-inline-panel document-replace-form" onSubmit={(event) => replaceDocument(event, document)}>
                    <label>Replacement file<input type="file" name="file" accept=".pdf,.docx,.txt,.png,.jpg,.jpeg,.webp,.tif,.tiff" required /></label>
                    <button className="admin-primary" type="submit" disabled={busyDocumentId === document.id}>{busyDocumentId === document.id ? 'Uploading…' : 'Upload new version'}</button>
                    <small>The current version remains active until the replacement finishes indexing.</small>
                  </form>
                )}

                {versions[document.id] && (
                  <div className="document-version-list">
                    <strong>Version history</strong>
                    {versions[document.id].map((version) => (
                      <div key={version.id}><span>v{version.version_number} · {version.original_filename}</span><span>{version.status}{version.is_current ? ' · current' : ''}{version.is_deleted ? ' · deleted' : ''}</span></div>
                    ))}
                  </div>
                )}
              </article>
            ))}
          </div>
        )}
      </section>
    </>
  );
}

function AdminWorkspace({ user, token, onSignOut }) {
  const dispatch = useDispatch();
  const [view, setView] = useState('overview');
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [overview, setOverview] = useState(null);
  const [users, setUsers] = useState([]);
  const [departments, setDepartments] = useState([]);
  const [roles, setRoles] = useState([]);
  const [jobs, setJobs] = useState([]);
  const [invite, setInvite] = useState({ full_name: '', email: '', department_id: '', custom_role_id: '' });
  const [department, setDepartment] = useState({ name: '', code: '', description: '' });
  const [notice, setNotice] = useState('');

  async function loadAdminData() {
    setLoading(true);
    setError('');
    try {
      const [overviewData, usersData, departmentsData, rolesData, jobsData] = await Promise.all([
        apiRequest('/admin/analytics/overview', { token }),
        apiRequest('/admin/users?limit=100', { token }),
        apiRequest('/admin/departments', { token }),
        apiRequest('/admin/roles', { token }),
        apiRequest('/admin/jobs?limit=50', { token }),
      ]);
      setOverview(overviewData);
      setUsers(usersData);
      setDepartments(departmentsData);
      setRoles(rolesData);
      setJobs(jobsData);
    } catch (loadError) {
      setError(loadError.message);
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    loadAdminData();
  }, [token]);

  async function refreshUsers() {
    setUsers(await apiRequest('/admin/users?limit=100', { token }));
  }

  async function createInvitation(event) {
    event.preventDefault();
    setError('');
    setNotice('');
    try {
      await apiRequest('/admin/users/invitations', {
        token,
        method: 'POST',
        body: JSON.stringify({
          full_name: invite.full_name,
          email: invite.email,
          department_id: invite.department_id ? Number(invite.department_id) : null,
          custom_role_id: invite.custom_role_id ? Number(invite.custom_role_id) : null,
        }),
      });
      setInvite({ full_name: '', email: '', department_id: '', custom_role_id: '' });
      setNotice('Invitation created successfully.');
      await refreshUsers();
    } catch (inviteError) {
      setError(inviteError.message);
    }
  }

  async function toggleUserStatus(targetUser) {
    try {
      await apiRequest(`/admin/users/${targetUser.id}`, {
        token,
        method: 'PATCH',
        body: JSON.stringify({ is_active: !targetUser.is_active }),
      });
      await refreshUsers();
    } catch (statusError) {
      setError(statusError.message);
    }
  }

  async function createDepartment(event) {
    event.preventDefault();
    setError('');
    setNotice('');
    try {
      await apiRequest('/admin/departments', {
        token,
        method: 'POST',
        body: JSON.stringify(department),
      });
      setDepartment({ name: '', code: '', description: '' });
      setNotice('Department created successfully.');
      setDepartments(await apiRequest('/admin/departments', { token }));
    } catch (departmentError) {
      setError(departmentError.message);
    }
  }

  async function updateJob(jobId, action) {
    try {
      await apiRequest(`/admin/jobs/${jobId}/${action}`, { token, method: 'POST' });
      setJobs(await apiRequest('/admin/jobs?limit=50', { token }));
    } catch (jobError) {
      setError(jobError.message);
    }
  }

  const navigation = [
    ['overview', LayoutDashboard, 'Overview'],
    ['users', Users, 'People'],
    ['departments', Building2, 'Departments'],
    ['documents', FileText, 'Documents'],
    ['roles', ShieldCheck, 'Roles'],
    ['jobs', Activity, 'Jobs'],
    ['chat', Bot, 'AI Assistant'],
  ];

  return (
    <div className="app-shell admin-shell">
      <aside className="admin-sidebar">
        <a className="app-brand admin-brand" href="#workspace">
          <span className="brand-symbol"><BookOpen size={18} /></span>
          <span>Northstar <span className="brand-light">/ Admin</span></span>
        </a>
        <nav className="admin-navigation" aria-label="Administrator navigation">
          {navigation.map(([id, Icon, label]) => (
            <button key={id} className={view === id ? 'active' : ''} onClick={() => setView(id)}>
              <Icon size={16} /> <span>{label}</span>
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="profile-row">
            <span className="avatar">{initials(user.full_name)}</span>
            <span className="profile-copy"><strong>{user.full_name}</strong><small>Administrator</small></span>
            <button className="icon-button signout-button" onClick={onSignOut} aria-label="Sign out" title="Sign out"><LogOut size={17} /></button>
          </div>
        </div>
      </aside>

      {view === 'chat' ? (
        <ChatWorkspace />
      ) : (
        <main className="admin-main">
          <header className="admin-topbar">
            <div><span className="topbar-kicker">ADMINISTRATOR CONSOLE</span><h1>{navigation.find(([id]) => id === view)?.[2]}</h1></div>
            <button className="admin-refresh" onClick={loadAdminData} disabled={loading}><Activity size={14} /> Refresh</button>
          </header>

          <div className="admin-content">
            {error && <div className="admin-alert error" role="alert">{error}</div>}
            {notice && <div className="admin-alert success"><Check size={16} /> {notice}</div>}

            {view === 'overview' && (
              <>
                <section className="metric-grid">
                  <article><span>Model calls</span><strong>{overview?.model_usage?.total_calls ?? '—'}</strong><small>Across the workspace</small></article>
                  <article><span>Tokens used</span><strong>{Number(overview?.model_usage?.total_tokens || 0).toLocaleString()}</strong><small>Total model volume</small></article>
                  <article><span>Active people</span><strong>{users.filter((item) => item.is_active).length}</strong><small>{users.length} total accounts</small></article>
                  <article><span>Failed actions</span><strong>{overview?.failed_audit_actions ?? 0}</strong><small>Recent audit failures</small></article>
                </section>
                <section className="admin-panel"><div className="panel-heading"><div><span className="topbar-kicker">ACTIVITY</span><h2>Recent audit events</h2></div></div>
                  <div className="activity-list">
                    {(overview?.recent_audit_events || []).slice(0, 8).map((event) => (
                      <div className="activity-row" key={event.id}><span className={`activity-outcome ${event.outcome}`} /><div><strong>{event.action}</strong><small>{event.resource_type} · {event.resource_id || 'workspace'}</small></div><time>{new Date(event.created_at).toLocaleString()}</time></div>
                    ))}
                    {!overview?.recent_audit_events?.length && <p className="empty-state">No audit activity has been recorded.</p>}
                  </div>
                </section>
              </>
            )}

            {view === 'users' && (
              <section className="admin-panel">
                <div className="panel-heading"><div><span className="topbar-kicker">ACCESS MANAGEMENT</span><h2>People and accounts</h2></div><span className="panel-count">{users.length} accounts</span></div>
                <form className="invite-row" onSubmit={createInvitation}>
                  <input aria-label="Full name" placeholder="Full name" value={invite.full_name} onChange={(event) => setInvite({ ...invite, full_name: event.target.value })} required />
                  <input aria-label="Work email" type="email" placeholder="Work email" value={invite.email} onChange={(event) => setInvite({ ...invite, email: event.target.value })} required />
                  <select aria-label="Department" value={invite.department_id} onChange={(event) => setInvite({ ...invite, department_id: event.target.value })}><option value="">Department</option>{departments.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
                  <select aria-label="Role" value={invite.custom_role_id} onChange={(event) => setInvite({ ...invite, custom_role_id: event.target.value })}><option value="">Role</option>{roles.filter((item) => item.is_active).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select>
                  <button className="admin-primary" type="submit"><UserPlus size={15} /> Invite</button>
                </form>
                <div className="data-table-wrap"><table className="data-table"><thead><tr><th>Person</th><th>Role</th><th>Department</th><th>Status</th><th /></tr></thead><tbody>{users.map((item) => (
                  <tr key={item.id}><td><strong>{item.full_name}</strong><small>{item.email}</small></td><td>{item.role}</td><td>{departments.find((departmentItem) => departmentItem.id === item.department_id)?.name || '—'}</td><td><span className={`status-badge ${item.is_active ? 'active' : 'inactive'}`}>{item.is_active ? 'Active' : 'Inactive'}</span></td><td><button className="table-action" onClick={() => toggleUserStatus(item)} disabled={item.id === user.id}>{item.is_active ? 'Deactivate' : 'Activate'}</button></td></tr>
                ))}</tbody></table></div>
              </section>
            )}

            {view === 'documents' && (
              <DocumentManager
                token={token}
                departments={departments}
                roles={roles}
                setError={setError}
                setNotice={setNotice}
              />
            )}

            {view === 'departments' && (
              <div className="admin-columns">
                <section className="admin-panel"><div className="panel-heading"><div><span className="topbar-kicker">STRUCTURE</span><h2>Departments</h2></div></div><div className="department-list">{departments.map((item) => <article key={item.id}><span className="department-icon"><Building2 size={17} /></span><div><strong>{item.name}</strong><small>{item.code} · {item.description || 'No description'}</small></div><span className={`status-badge ${item.is_active ? 'active' : 'inactive'}`}>{item.is_active ? 'Active' : 'Inactive'}</span></article>)}</div></section>
                <section className="admin-panel"><div className="panel-heading"><div><span className="topbar-kicker">CREATE</span><h2>New department</h2></div></div><form className="admin-form" onSubmit={createDepartment}><label>Name<input value={department.name} onChange={(event) => setDepartment({ ...department, name: event.target.value })} required /></label><label>Code<input value={department.code} onChange={(event) => setDepartment({ ...department, code: event.target.value.toUpperCase() })} required /></label><label>Description<textarea value={department.description} onChange={(event) => setDepartment({ ...department, description: event.target.value })} /></label><button className="admin-primary" type="submit">Create department</button></form></section>
              </div>
            )}

            {view === 'roles' && (
              <section className="admin-panel"><div className="panel-heading"><div><span className="topbar-kicker">PERMISSIONS</span><h2>Custom roles</h2></div></div><div className="role-grid">{roles.map((item) => <article key={item.id}><ShieldCheck size={18} /><div><strong>{item.name}</strong><p>{item.description || 'No description'}</p></div><span className={`status-badge ${item.is_active ? 'active' : 'inactive'}`}>{item.is_system_role ? 'System' : item.is_active ? 'Active' : 'Inactive'}</span></article>)}</div></section>
            )}

            {view === 'jobs' && (
              <section className="admin-panel"><div className="panel-heading"><div><span className="topbar-kicker">OPERATIONS</span><h2>Background jobs</h2></div><span className="panel-count">{jobs.length} recent</span></div><div className="job-list">{jobs.map((item) => <article key={item.id}><div><strong>{item.job_type}</strong><small>{item.resource_type} · {item.resource_id || '—'} · {item.stage || 'Queued'}</small></div><span className={`status-badge job-${item.status}`}>{item.status}</span><div className="job-actions">{item.status === 'failed' && <button onClick={() => updateJob(item.id, 'retry')}>Retry</button>}{['queued', 'running'].includes(item.status) && <button onClick={() => updateJob(item.id, 'cancel')}>Cancel</button>}</div></article>)}{!jobs.length && <p className="empty-state">No background jobs found.</p>}</div></section>
            )}
          </div>
        </main>
      )}
    </div>
  );
}

export default function App() {
  const dispatch = useDispatch();
  const { authStatus, token, user } = useSelector((state) => state.workspace);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [search, setSearch] = useState('');
  const [invitationToken, setInvitationToken] = useState(() => new URLSearchParams(window.location.search).get('invite'));
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);
  const didRestore = useRef(false);

  useEffect(() => {
    if (didRestore.current) return;
    didRestore.current = true;
    dispatch(restoreSession());
  }, [dispatch]);

  useEffect(() => {
    if (token && user) dispatch(fetchConversations());
  }, [dispatch, token, user]);

  const profileInitials = useMemo(() => initials(user?.full_name), [user?.full_name]);

  function completeInvitation() {
    setInvitationToken(null);
    window.history.replaceState({}, '', window.location.pathname);
  }

  if (authStatus === 'loading' && token) {
    return <main className="boot-screen"><span className="spinner" /><span>Opening your workspace…</span></main>;
  }

  if (!token || !user) {
    return <SignInScreen invitationToken={invitationToken} onInvitationComplete={completeInvitation} />;
  }

  if (user.role === 'admin') {
    return <AdminWorkspace user={user} token={token} onSignOut={() => dispatch(signOut())} />;
  }

  return (
    <div className="app-shell" id="workspace">
      <ConversationSidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} search={search} setSearch={setSearch} />
      <button className="mobile-menu-button" aria-label="Open navigation" onClick={() => setSidebarOpen(true)}><Menu size={19} /></button>
      <ChatWorkspace key={profileInitials} />
      {mobileMenuOpen && <button className="mobile-user-scrim" aria-label="Close account menu" onClick={() => setMobileMenuOpen(false)} />}
    </div>
  );
}