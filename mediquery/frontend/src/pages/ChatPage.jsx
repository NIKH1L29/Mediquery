import React, { useState, useEffect, useRef } from 'react';
import ReactMarkdown from 'react-markdown';
import {
  getConversations, getMessages, sendQuery,
  createConversation, deleteConversation
} from '../api';
import { useAuth } from '../hooks/useAuth';

export default function ChatPage() {
  const { user, logout }               = useAuth();
  const [conversations, setConversations] = useState([]);
  const [activeConvId, setActiveConvId]   = useState(null);
  const [messages, setMessages]           = useState([]);
  const [input, setInput]                 = useState('');
  const [loading, setLoading]             = useState(false);
  const [sidebarOpen, setSidebarOpen]     = useState(true);
  const bottomRef = useRef(null);

  useEffect(() => { fetchConversations(); }, []);
  useEffect(() => { if (activeConvId) fetchMessages(activeConvId); }, [activeConvId]);
  useEffect(() => { bottomRef.current?.scrollIntoView({ behavior: 'smooth' }); }, [messages]);

  const fetchConversations = async () => {
    try {
      const res = await getConversations();
      setConversations(res.data.conversations);
    } catch {}
  };

  const fetchMessages = async (id) => {
    try {
      const res = await getMessages(id);
      setMessages(res.data.messages);
    } catch {}
  };

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const question = input.trim();
    setInput('');
    setLoading(true);

    // Optimistically add user message
    setMessages(prev => [...prev, {
      id: Date.now(), role: 'user', content: question, created_at: new Date()
    }]);

    try {
      const res = await sendQuery({ question, conversationId: activeConvId });
      const { conversationId, message } = res.data;
      if (!activeConvId) {
        setActiveConvId(conversationId);
        fetchConversations();
      }
      setMessages(prev => [...prev.filter(m => typeof m.id === 'number' ? true : true), message]);
      fetchConversations();
    } catch (err) {
      setMessages(prev => [...prev, {
        id: Date.now() + 1, role: 'assistant',
        content: '⚠️ Something went wrong. Please try again.',
        created_at: new Date()
      }]);
    } finally {
      setLoading(false);
    }
  };

  const handleNewChat = () => {
    setActiveConvId(null);
    setMessages([]);
  };

  const handleDeleteConv = async (e, id) => {
    e.stopPropagation();
    try {
      await deleteConversation(id);
      setConversations(prev => prev.filter(c => c.id !== id));
      if (activeConvId === id) handleNewChat();
    } catch {}
  };

  return (
    <div style={s.app}>
      {/* Sidebar */}
      <div style={{ ...s.sidebar, width: sidebarOpen ? 260 : 0, overflow: 'hidden' }}>
        <div style={s.sidebarHeader}>
          <span style={s.logoText}>🏥 MediQuery AI</span>
          <button style={s.newChatBtn} onClick={handleNewChat}>+ New Chat</button>
        </div>
        <div style={s.convList}>
          {conversations.map(c => (
            <div
              key={c.id}
              style={{ ...s.convItem, ...(activeConvId === c.id ? s.convActive : {}) }}
              onClick={() => setActiveConvId(c.id)}
            >
              <span style={s.convTitle}>{c.title || 'Conversation'}</span>
              <button style={s.delBtn} onClick={(e) => handleDeleteConv(e, c.id)}>✕</button>
            </div>
          ))}
        </div>
        <div style={s.sidebarFooter}>
          <div style={s.userInfo}>
            <span style={s.userAvatar}>{user?.name?.[0]?.toUpperCase()}</span>
            <div>
              <div style={s.userName}>{user?.name}</div>
              <div style={s.userRole}>{user?.role}</div>
            </div>
          </div>
          <button style={s.logoutBtn} onClick={logout}>Logout</button>
        </div>
      </div>

      {/* Main chat area */}
      <div style={s.main}>
        <div style={s.topbar}>
          <button style={s.toggleBtn} onClick={() => setSidebarOpen(o => !o)}>☰</button>
          <span style={s.topbarTitle}>
            {activeConvId
              ? conversations.find(c => c.id === activeConvId)?.title || 'Conversation'
              : 'New Conversation'}
          </span>
          <a href="/documents" style={s.docsLink}>📄 Documents</a>
        </div>

        <div style={s.messages}>
          {messages.length === 0 && (
            <div style={s.empty}>
              <div style={s.emptyIcon}>🩺</div>
              <h2 style={s.emptyTitle}>How can I help you today?</h2>
              <p style={s.emptyText}>
                Ask me about clinical guidelines, patient records,<br />
                drug interactions, or insurance policies.
              </p>
              {['What is the dosage protocol for amoxicillin?',
                'Summarise the discharge summary for patient ID 1042',
                'Does ibuprofen interact with warfarin?'].map(q => (
                <button key={q} style={s.suggestion} onClick={() => setInput(q)}>{q}</button>
              ))}
            </div>
          )}

          {messages.map((msg) => (
            <div key={msg.id} style={{ ...s.msgRow, justifyContent: msg.role === 'user' ? 'flex-end' : 'flex-start' }}>
              {msg.role === 'assistant' && <div style={s.avatar}>🤖</div>}
              <div style={{ ...s.bubble, ...(msg.role === 'user' ? s.userBubble : s.aiBubble) }}>
                {msg.role === 'assistant'
                  ? <ReactMarkdown>{msg.content}</ReactMarkdown>
                  : <p style={{ margin: 0 }}>{msg.content}</p>
                }
                {msg.sources?.length > 0 && (
                  <div style={s.sources}>
                    <div style={s.sourcesTitle}>📚 Sources</div>
                    {msg.sources.map((src, i) => (
                      <div key={i} style={s.sourceItem}>
                        <strong>[{src.index}] {src.documentName}</strong>
                        {src.pageNumber && ` · Page ${src.pageNumber}`}
                        <div style={s.snippet}>{src.snippet}</div>
                      </div>
                    ))}
                  </div>
                )}
                {msg.confidence !== undefined && msg.confidence !== null && (
                  <div style={s.confidence}>
                    Confidence: {(msg.confidence * 100).toFixed(0)}%
                  </div>
                )}
              </div>
            </div>
          ))}

          {loading && (
            <div style={{ ...s.msgRow, justifyContent: 'flex-start' }}>
              <div style={s.avatar}>🤖</div>
              <div style={{ ...s.bubble, ...s.aiBubble, ...s.typing }}>
                <span>●</span><span>●</span><span>●</span>
              </div>
            </div>
          )}
          <div ref={bottomRef} />
        </div>

        <div style={s.inputArea}>
          <textarea
            style={s.textarea}
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); handleSend(); }}}
            placeholder="Ask about clinical guidelines, drug interactions, patient records..."
            rows={2}
          />
          <button style={{ ...s.sendBtn, opacity: loading || !input.trim() ? 0.5 : 1 }}
            onClick={handleSend} disabled={loading || !input.trim()}>
            ➤
          </button>
        </div>
      </div>
    </div>
  );
}

const s = {
  app:          { display: 'flex', height: '100vh', background: '#f8fafc', fontFamily: 'system-ui, sans-serif' },
  sidebar:      { background: '#0d2137', display: 'flex', flexDirection: 'column', transition: 'width 0.2s', flexShrink: 0 },
  sidebarHeader:{ padding: '20px 16px 12px', borderBottom: '1px solid rgba(255,255,255,0.1)' },
  logoText:     { color: '#fff', fontWeight: 700, fontSize: 15, display: 'block', marginBottom: 12 },
  newChatBtn:   { width: '100%', padding: '8px', background: 'rgba(255,255,255,0.1)', color: '#fff',
                  border: '1px solid rgba(255,255,255,0.2)', borderRadius: 6, cursor: 'pointer', fontSize: 13 },
  convList:     { flex: 1, overflowY: 'auto', padding: '8px' },
  convItem:     { padding: '10px 12px', borderRadius: 6, cursor: 'pointer', display: 'flex',
                  justifyContent: 'space-between', alignItems: 'center', marginBottom: 2,
                  color: 'rgba(255,255,255,0.75)', fontSize: 13 },
  convActive:   { background: 'rgba(255,255,255,0.12)', color: '#fff' },
  convTitle:    { flex: 1, overflow: 'hidden', textOverflow: 'ellipsis', whiteSpace: 'nowrap' },
  delBtn:       { background: 'none', border: 'none', color: 'rgba(255,255,255,0.4)',
                  cursor: 'pointer', fontSize: 11, padding: '0 0 0 8px' },
  sidebarFooter:{ padding: '12px 16px', borderTop: '1px solid rgba(255,255,255,0.1)' },
  userInfo:     { display: 'flex', alignItems: 'center', gap: 10, marginBottom: 10 },
  userAvatar:   { width: 32, height: 32, borderRadius: '50%', background: '#1e88e5',
                  display: 'flex', alignItems: 'center', justifyContent: 'center',
                  color: '#fff', fontWeight: 700, fontSize: 14, flexShrink: 0 },
  userName:     { color: '#fff', fontSize: 13, fontWeight: 600 },
  userRole:     { color: 'rgba(255,255,255,0.5)', fontSize: 11, textTransform: 'capitalize' },
  logoutBtn:    { width: '100%', padding: '7px', background: 'transparent',
                  color: 'rgba(255,255,255,0.5)', border: '1px solid rgba(255,255,255,0.15)',
                  borderRadius: 6, cursor: 'pointer', fontSize: 12 },
  main:         { flex: 1, display: 'flex', flexDirection: 'column', minWidth: 0 },
  topbar:       { padding: '14px 20px', background: '#fff', borderBottom: '1px solid #e5e7eb',
                  display: 'flex', alignItems: 'center', gap: 14, boxShadow: '0 1px 3px rgba(0,0,0,0.05)' },
  toggleBtn:    { background: 'none', border: 'none', fontSize: 18, cursor: 'pointer', color: '#374151' },
  topbarTitle:  { flex: 1, fontWeight: 600, color: '#0d2137', fontSize: 15 },
  docsLink:     { color: '#1e88e5', fontSize: 13, textDecoration: 'none', fontWeight: 500 },
  messages:     { flex: 1, overflowY: 'auto', padding: '24px 20px', display: 'flex', flexDirection: 'column', gap: 16 },
  empty:        { display: 'flex', flexDirection: 'column', alignItems: 'center',
                  justifyContent: 'center', height: '100%', textAlign: 'center' },
  emptyIcon:    { fontSize: 52, marginBottom: 12 },
  emptyTitle:   { fontSize: 22, color: '#0d2137', fontWeight: 700, margin: '0 0 8px' },
  emptyText:    { color: '#6b7280', fontSize: 14, marginBottom: 20, lineHeight: 1.6 },
  suggestion:   { margin: '4px', padding: '8px 14px', background: '#f0f4f8',
                  border: '1px solid #d1d5db', borderRadius: 20, cursor: 'pointer',
                  fontSize: 13, color: '#374151' },
  msgRow:       { display: 'flex', gap: 10, alignItems: 'flex-start' },
  avatar:       { fontSize: 24, flexShrink: 0, marginTop: 2 },
  bubble:       { maxWidth: '72%', padding: '12px 16px', borderRadius: 12, fontSize: 14, lineHeight: 1.6 },
  userBubble:   { background: '#0d2137', color: '#fff', borderBottomRightRadius: 2 },
  aiBubble:     { background: '#fff', color: '#1a1a1a', border: '1px solid #e5e7eb', borderBottomLeftRadius: 2 },
  typing:       { display: 'flex', gap: 4, alignItems: 'center', padding: '14px 18px' },
  sources:      { marginTop: 12, paddingTop: 10, borderTop: '1px solid #e5e7eb' },
  sourcesTitle: { fontWeight: 700, fontSize: 12, color: '#374151', marginBottom: 6 },
  sourceItem:   { fontSize: 12, color: '#555', marginBottom: 6, padding: '6px 8px',
                  background: '#f9fafb', borderRadius: 4, borderLeft: '3px solid #1e88e5' },
  snippet:      { color: '#6b7280', marginTop: 3, fontStyle: 'italic' },
  confidence:   { marginTop: 8, fontSize: 11, color: '#9ca3af', textAlign: 'right' },
  inputArea:    { padding: '16px 20px', background: '#fff', borderTop: '1px solid #e5e7eb',
                  display: 'flex', gap: 10, alignItems: 'flex-end' },
  textarea:     { flex: 1, padding: '10px 14px', borderRadius: 10, border: '1.5px solid #d1d5db',
                  fontSize: 14, resize: 'none', outline: 'none', fontFamily: 'inherit', lineHeight: 1.5 },
  sendBtn:      { padding: '10px 18px', background: '#0d2137', color: '#fff', border: 'none',
                  borderRadius: 10, cursor: 'pointer', fontSize: 18 },
};
