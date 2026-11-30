
import React, { useState, useEffect, useRef } from 'react';
import { useParams } from 'react-router-dom';
import { authFetch } from '../utils/api';
import {
  MessageSquareText,
  Send,
  Bot,
  User,
  Sparkles,
  RefreshCw,
  AlertCircle,
  Trash2,
} from 'lucide-react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';

const AskVideoPage = ({ videoHistory = [] }) => {
  const { videoId: routeVideoId } = useParams();

  const [selectedId, setSelectedId] = useState(() => {
    if (routeVideoId) return routeVideoId;
    return videoHistory.length > 0
      ? videoHistory[videoHistory.length - 1]?.video_id || ''
      : '';
  });

  const [messages, setMessages] = useState([]);
  const [inputMessage, setInputMessage] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const messagesEndRef = useRef(null);

  // Synchronize route videoId if route parameter changes
  useEffect(() => {
    if (routeVideoId && routeVideoId !== selectedId) {
      setSelectedId(routeVideoId);
    }
  }, [routeVideoId]);

  // Keep the selected video valid when videoHistory updates
  useEffect(() => {
    if (!videoHistory.length) {
      setSelectedId('');
      return;
    }

    if (routeVideoId) {
      setSelectedId(routeVideoId);
      return;
    }

    const selectedExists = videoHistory.some(
      (video) => video.video_id === selectedId
    );

    if (!selectedId || !selectedExists) {
      setSelectedId(videoHistory[videoHistory.length - 1].video_id);
    }
  }, [videoHistory, selectedId, routeVideoId]);

  const selectedVideo =
    videoHistory.find((video) => video.video_id === selectedId) ||
    videoHistory[videoHistory.length - 1] ||
    null;

  const videoTitle =
    selectedVideo?.filename ||
    selectedVideo?.name ||
    selectedVideo?.title ||
    'Selected video';

  // Reset conversation when selected video changes
  useEffect(() => {
    if (!selectedVideo) {
      setMessages([]);
      return;
    }

    const title =
      selectedVideo.filename ||
      selectedVideo.name ||
      selectedVideo.title ||
      'this video';

    setMessages([
      {
        id: 'welcome',
        sender: 'assistant',
        text: `Hi! I'm your AI video study partner for **${title}**. Ask me any question about topics, definitions, or moments covered in this video.`,
        time: new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
        }),
      },
    ]);

    setError('');
  }, [selectedId]);

  // Scroll to latest message
  const scrollToBottom = () => {
    messagesEndRef.current?.scrollIntoView({ behavior: 'smooth' });
  };

  useEffect(() => {
    scrollToBottom();
  }, [messages, loading]);

  // Send message
  const handleSend = async (messageToSend) => {
    const text = (messageToSend || inputMessage).trim();

    if (!text || !selectedId || loading) return;

    const userMsg = {
      id: Date.now().toString(),
      sender: 'user',
      text,
      time: new Date().toLocaleTimeString([], {
        hour: '2-digit',
        minute: '2-digit',
      }),
    };

    setMessages((prev) => [...prev, userMsg]);
    setInputMessage('');
    setLoading(true);
    setError('');

    try {
      let transcriptText = '';

      if (typeof selectedVideo?.transcript === 'string') {
        transcriptText = selectedVideo.transcript;
      } else if (Array.isArray(selectedVideo?.transcript)) {
        transcriptText = selectedVideo.transcript
          .map((s) => s.text || '')
          .join(' ')
          .trim();
      }

      const response = await authFetch(`/chat`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify({
          video_id: selectedId,
          message: text,
          transcript: transcriptText,
        }),
      });

      let data;

      try {
        data = await response.json();
      } catch {
        throw new Error('Server returned an invalid response.');
      }

      if (!response.ok) {
        throw new Error(data?.detail || 'Failed to fetch AI response.');
      }

      const replyText =
        data?.reply ||
        data?.response ||
        data?.message ||
        data?.answer;

      if (!replyText || !replyText.trim()) {
        throw new Error('AI returned an empty response.');
      }

      const assistantMsg = {
        id: (Date.now() + 1).toString(),
        sender: 'assistant',
        text: replyText,
        time: new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
        }),
        rag_enabled: Boolean(data?.rag_enabled),
        sources: Array.isArray(data?.sources) ? data.sources : [],
        visual_sources: Array.isArray(data?.visual_sources)
          ? data.visual_sources
          : [],
      };

      setMessages((prev) => [...prev, assistantMsg]);
    } catch (err) {
      let message = err.message || 'Failed to send message.';

      if (err instanceof TypeError && /fetch/i.test(err.message)) {
        message =
          'Cannot connect to the backend server. Please check your internet connection or try again.';
      }

      setError(message);
    } finally {
      setLoading(false);
    }
  };

  const starterPrompts = [
    'What are the core concepts covered in this video?',
    'Summarize the key takeaways in 3 bullet points.',
    'Explain the most important term mentioned.',
    'Were any specific examples or case studies discussed?',
  ];

  // Clear conversation
  const clearChat = () => {
    if (!selectedVideo) return;

    setMessages([
      {
        id: 'welcome',
        sender: 'assistant',
        text: `Chat cleared. Ask me anything about **${videoTitle}**!`,
        time: new Date().toLocaleTimeString([], {
          hour: '2-digit',
          minute: '2-digit',
        }),
      },
    ]);

    setError('');
  };

  return (
    <div
      className="page-container"
      style={{
        maxWidth: '1100px',
        width: '100%',
        height: 'calc(100vh - 120px)',
        minHeight: '500px',
        display: 'flex',
        flexDirection: 'column',
        margin: '0 auto',
      }}
    >
      {/* Header */}
      <div
        style={{
          marginBottom: '1.25rem',
          flexShrink: 0,
        }}
      >
        <div
          style={{
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'flex-start',
            flexWrap: 'wrap',
            gap: '1rem',
          }}
        >
          {/* Page title */}
          <div style={{ minWidth: '220px' }}>
            <div
              className="lumio-badge lumio-badge-primary"
              style={{ marginBottom: '0.35rem' }}
            >
              <Sparkles size={12} />
              <span>Transcript-Anchored Q&amp;A</span>
            </div>

            <h1
              style={{
                fontSize: '1.85rem',
                fontWeight: 800,
                margin: 0,
              }}
            >
              Ask the Video
            </h1>
          </div>

          {/* Video Selector + Clear Chat */}
          {videoHistory.length > 0 && (
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.65rem',
                width: '100%',
                maxWidth: '440px',
                minWidth: '0',
                flex: '1 1 300px',
                marginLeft: 'auto',
              }}
            >
              <div
                style={{
                  flex: '1',
                  minWidth: '0',
                  position: 'relative',
                }}
              >
                <select
                  aria-label="Select video for chat"
                  value={selectedId}
                  onChange={(e) => setSelectedId(e.target.value)}
                  style={{
                    display: 'block',
                    width: '100%',
                    minWidth: '0',
                    boxSizing: 'border-box',
                    height: '46px',
                    background: 'var(--color-bg)',
                    color: 'var(--color-text-primary)',
                    borderRadius: '12px',
                    border: '1px solid var(--color-border)',
                    padding: '0.7rem 2.2rem 0.7rem 1rem',
                    fontSize: '0.9rem',
                    fontWeight: 600,
                    outline: 'none',
                    cursor: 'pointer',
                  }}
                >
                  {videoHistory.map((video) => (
                    <option
                      key={video.video_id}
                      value={video.video_id}
                    >
                      {video.filename ||
                        video.name ||
                        video.title ||
                        'Untitled video'}
                    </option>
                  ))}
                </select>
              </div>

              <button
                type="button"
                onClick={clearChat}
                title="Clear conversation"
                aria-label="Clear conversation"
                style={{
                  background: 'var(--color-surface)',
                  border: '1px solid var(--color-border)',
                  color: 'var(--color-text-secondary)',
                  width: '46px',
                  height: '46px',
                  minWidth: '46px',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  padding: '0',
                  borderRadius: '12px',
                  cursor: 'pointer',
                  flexShrink: 0,
                }}
              >
                <Trash2 size={18} />
              </button>
            </div>
          )}
        </div>
      </div>

      {/* No videos available */}
      {videoHistory.length === 0 ? (
        <div
          className="lumio-card"
          style={{
            padding: '3.5rem 1.5rem',
            textAlign: 'center',
            display: 'flex',
            flexDirection: 'column',
            alignItems: 'center',
            gap: '1rem',
            margin: 'auto',
          }}
        >
          <div
            style={{
              width: '60px',
              height: '60px',
              borderRadius: '50%',
              background: 'var(--color-primary-light)',
              color: 'var(--color-primary)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'center',
            }}
          >
            <MessageSquareText size={28} />
          </div>

          <div>
            <h3 style={{ fontSize: '1.25rem', marginBottom: '0.35rem' }}>
              No video selected for Q&amp;A
            </h3>

            <p
              style={{
                color: 'var(--color-text-secondary)',
                fontSize: '0.95rem',
                maxWidth: '420px',
              }}
            >
              Upload a video to ask questions directly to its transcript using AI.
            </p>
          </div>

          <button
            type="button"
            onClick={() => (window.location.href = '/upload')}
            className="lumio-btn-primary"
            style={{ marginTop: '0.5rem' }}
          >
            Upload Video
          </button>
        </div>
      ) : (
        /* Chat Workspace */
        <div
          className="lumio-card"
          style={{
            flex: 1,
            display: 'flex',
            flexDirection: 'column',
            overflow: 'hidden',
            minHeight: 0,
          }}
        >
          {/* Messages */}
          <div
            style={{
              flex: 1,
              padding: '1.5rem',
              overflowY: 'auto',
              display: 'flex',
              flexDirection: 'column',
              gap: '1.25rem',
            }}
          >
            {messages.map((msg) => {
              const isAssistant = msg.sender === 'assistant';

              return (
                <div
                  key={msg.id}
                  style={{
                    display: 'flex',
                    gap: '0.85rem',
                    alignItems: 'flex-start',
                    alignSelf: isAssistant ? 'flex-start' : 'flex-end',
                    maxWidth: '85%',
                  }}
                >
                  {/* Assistant avatar */}
                  {isAssistant && (
                    <div
                      style={{
                        width: '34px',
                        height: '34px',
                        borderRadius: '50%',
                        background: 'var(--gradient-primary)',
                        color: 'var(--color-primary-text, #12100C)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        flexShrink: 0,
                        boxShadow: '0 2px 10px -2px var(--color-primary-glow)',
                      }}
                    >
                      <Bot size={18} />
                    </div>
                  )}

                  <div style={{ minWidth: 0 }}>
                    {/* Message bubble */}
                    <div
                      style={{
                        padding: '1rem 1.25rem',
                        borderRadius: 'var(--radius)',
                        background: isAssistant
                          ? 'var(--color-bg)'
                          : 'var(--gradient-primary)',
                        border: isAssistant
                          ? '1px solid var(--color-border)'
                          : 'none',
                        lineHeight: 1.6,
                        fontSize: '0.96rem',
                        boxShadow: isAssistant
                          ? 'var(--shadow-sm)'
                          : '0 4px 16px -2px var(--color-primary-glow)',
                        overflowWrap: 'anywhere',
                      }}
                    >
                      {isAssistant ? (
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>
                          {msg.text}
                        </ReactMarkdown>
                      ) : (
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                          components={{
                            p: ({ children }) => (
                              <p style={{ color: '#FFFFFF', margin: 0 }}>
                                {children}
                              </p>
                            ),
                            li: ({ children }) => (
                              <li style={{ color: '#FFFFFF' }}>
                                {children}
                              </li>
                            ),
                            strong: ({ children }) => (
                              <strong style={{ color: '#FFFFFF' }}>
                                {children}
                              </strong>
                            ),
                            em: ({ children }) => (
                              <em style={{ color: '#FFFFFF' }}>
                                {children}
                              </em>
                            ),
                          }}
                        >
                          {msg.text}
                        </ReactMarkdown>
                      )}
                    </div>

                    {/* Timestamp & RAG Sources */}
                    <div
                      style={{
                        fontSize: '0.72rem',
                        color: 'var(--color-text-muted)',
                        marginTop: '0.25rem',
                        textAlign: isAssistant ? 'left' : 'right',
                        padding: '0 0.4rem',
                      }}
                    >
                      <span>{msg.time}</span>

                      {isAssistant && msg.rag_enabled && (
                        <span
                          style={{
                            marginLeft: '0.5rem',
                            display: 'inline-flex',
                            alignItems: 'center',
                            gap: '0.2rem',
                            color: 'var(--color-primary)',
                            fontWeight: 600,
                          }}
                        >
                          ⚡ RAG Grounded
                        </span>
                      )}
                    </div>

                    {/* Expandable Citations / Sources */}
                    {isAssistant &&
                      msg.sources &&
                      msg.sources.length > 0 && (
                        <details
                          style={{
                            marginTop: '0.35rem',
                            padding: '0.35rem 0.65rem',
                            borderRadius: '8px',
                            background: 'var(--color-surface)',
                            border: '1px solid var(--color-border)',
                            fontSize: '0.78rem',
                            color: 'var(--color-text-secondary)',
                            maxWidth: '100%',
                          }}
                        >
                          <summary
                            style={{
                              cursor: 'pointer',
                              fontWeight: 600,
                              color: 'var(--color-primary)',
                            }}
                          >
                            🔍 Cited {msg.sources.length} video{' '}
                            {msg.sources.length === 1
                              ? 'passage'
                              : 'passages'}
                            {msg.visual_sources &&
                              msg.visual_sources.length > 0 &&
                              ' • 🖼️ Visual Context'}
                          </summary>

                          <div
                            style={{
                              marginTop: '0.4rem',
                              display: 'flex',
                              flexDirection: 'column',
                              gap: '0.35rem',
                            }}
                          >
                            {msg.sources.map((s, sIdx) => (
                              <div
                                key={s.chunk_id || sIdx}
                                style={{
                                  padding: '0.35rem 0.5rem',
                                  background: 'var(--color-bg)',
                                  borderRadius: '6px',
                                  borderLeft:
                                    '3px solid var(--color-primary)',
                                }}
                              >
                                <div
                                  style={{
                                    fontWeight: 700,
                                    fontSize: '0.75rem',
                                    color: 'var(--color-text-primary)',
                                  }}
                                >
                                  [{s.start_timestamp}s - {s.end_timestamp}s]
                                  (relevance: {Math.round(
                                    (s.score || 0) * 100
                                  )}%)
                                </div>

                                <div
                                  style={{
                                    fontSize: '0.75rem',
                                    marginTop: '0.15rem',
                                    color: 'var(--color-text-muted)',
                                  }}
                                >
                                  {s.text}
                                </div>
                              </div>
                            ))}

                            {msg.visual_sources &&
                              msg.visual_sources.length > 0 && (
                                <div
                                  style={{
                                    marginTop: '0.25rem',
                                    paddingTop: '0.25rem',
                                    borderTop:
                                      '1px solid var(--color-border)',
                                  }}
                                >
                                  <div
                                    style={{
                                      fontWeight: 700,
                                      fontSize: '0.75rem',
                                      color: 'var(--color-primary)',
                                    }}
                                  >
                                    🖼️ Visual Frames Referenced:
                                  </div>

                                  {msg.visual_sources.map((vs, vsIdx) => (
                                    <div
                                      key={vsIdx}
                                      style={{
                                        fontSize: '0.75rem',
                                        marginTop: '0.15rem',
                                      }}
                                    >
                                      • {vs.timestamp}s: {vs.slide_title || vs.visual_type} -{' '}
                                      {vs.summary}
                                    </div>
                                  ))}
                                </div>
                              )}
                          </div>
                        </details>
                      )}
                  </div>

                  {/* User avatar */}
                  {!isAssistant && (
                    <div
                      style={{
                        width: '34px',
                        height: '34px',
                        borderRadius: '50%',
                        background: 'var(--color-surface)',
                        border: '1px solid var(--color-border)',
                        color: 'var(--color-lavender)',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                        flexShrink: 0,
                      }}
                    >
                      <User size={18} />
                    </div>
                  )}
                </div>
              );
            })}

            {/* Typing indicator */}
            {loading && (
              <div
                style={{
                  display: 'flex',
                  gap: '0.85rem',
                  alignItems: 'center',
                }}
              >
                <div
                  style={{
                    width: '34px',
                    height: '34px',
                    borderRadius: '50%',
                    background: 'var(--gradient-primary)',
                    color: 'var(--color-primary-text, #12100C)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Bot size={18} />
                </div>

                <div
                  style={{
                    padding: '0.75rem 1.25rem',
                    borderRadius: 'var(--radius)',
                    background: 'var(--color-bg)',
                    border: '1px solid var(--color-border)',
                    display: 'inline-flex',
                    alignItems: 'center',
                    gap: '0.5rem',
                    fontSize: '0.9rem',
                    color: 'var(--color-text-secondary)',
                  }}
                >
                  <RefreshCw
                    size={14}
                    style={{ animation: 'spin 1.2s linear infinite' }}
                  />
                  <span>Searching transcript and composing response…</span>
                </div>
              </div>
            )}

            {/* Error */}
            {error && (
              <div
                style={{
                  padding: '0.75rem 1rem',
                  borderRadius: 'var(--radius)',
                  background: 'rgba(239, 68, 68, 0.12)',
                  border: '1px solid rgba(239, 68, 68, 0.3)',
                  color: '#EF4444',
                  fontSize: '0.9rem',
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.5rem',
                }}
              >
                <AlertCircle size={16} />
                <span>{error}</span>
              </div>
            )}

            <div ref={messagesEndRef} />
          </div>

          {/* Starter prompts */}
          {messages.length <= 1 && (
            <div
              style={{
                padding: '0.75rem 1.25rem',
                background: 'var(--color-bg)',
                borderTop: '1px solid var(--color-border-subtle)',
                display: 'flex',
                gap: '0.5rem',
                overflowX: 'auto',
              }}
            >
              {starterPrompts.map((prompt, index) => (
                <button
                  key={index}
                  type="button"
                  onClick={() => handleSend(prompt)}
                  style={{
                    padding: '0.45rem 0.85rem',
                    borderRadius: '999px',
                    background: 'var(--color-surface)',
                    border: '1px solid var(--color-border)',
                    color: 'var(--color-text-secondary)',
                    fontSize: '0.8rem',
                    fontWeight: 600,
                    whiteSpace: 'nowrap',
                    cursor: 'pointer',
                    transition: 'all var(--transition-fast)',
                  }}
                  onMouseEnter={(e) =>
                    (e.currentTarget.style.borderColor =
                      'var(--color-primary)')
                  }
                  onMouseLeave={(e) =>
                    (e.currentTarget.style.borderColor =
                      'var(--color-border)')
                  }
                >
                  {prompt}
                </button>
              ))}
            </div>
          )}

          {/* Message composer */}
          <div
            style={{
              padding: '1.25rem',
              background: 'var(--color-surface)',
              borderTop: '1px solid var(--color-border)',
            }}
          >
            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              style={{
                display: 'flex',
                gap: '0.75rem',
                alignItems: 'center',
              }}
            >
              <input
                type="text"
                value={inputMessage}
                onChange={(e) => setInputMessage(e.target.value)}
                placeholder={`Ask anything about "${videoTitle}"…`}
                disabled={loading}
                style={{
                  flex: 1,
                  minWidth: 0,
                  padding: '0.75rem 1.25rem',
                  borderRadius: 'var(--radius)',
                  background: 'var(--color-bg)',
                  border: '1px solid var(--color-border)',
                  fontSize: '0.95rem',
                }}
              />

              <button
                type="submit"
                disabled={!inputMessage.trim() || loading}
                className="lumio-btn-primary"
                style={{
                  padding: '0.75rem 1.35rem',
                  opacity: !inputMessage.trim() || loading ? 0.6 : 1,
                  flexShrink: 0,
                }}
              >
                <Send size={16} />
                <span>Send</span>
              </button>
            </form>
          </div>
        </div>
      )}
    </div>
  );
};

export default AskVideoPage;
