import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import {
  Sparkles,
  FileText,
  Layers,
  HelpCircle,
  CheckSquare,
  Film,
  MessageSquareText,
  Eye,
  UploadCloud,
  Cpu,
  GraduationCap,
  ArrowRight,
  CheckCircle2,
  Clock,
  Menu,
  X,
  Play,
  ShieldCheck,
  Zap,
} from 'lucide-react';
import { useAuth } from '../context/AuthContext';

export default function LandingPage() {
  const { user } = useAuth();
  const [mobileMenuOpen, setMobileMenuOpen] = useState(false);

  const features = [
    {
      icon: Sparkles,
      title: 'AI Video Summaries',
      description:
        'Distill hour-long lectures and tutorials into structured executive overviews and key takeaways in seconds.',
    },
    {
      icon: FileText,
      title: 'Smart Study Notes',
      description:
        'Generate organized Markdown notes complete with headings, definitions, and clear concept breakdowns.',
    },
    {
      icon: Layers,
      title: 'Interactive Flashcards',
      description:
        'Master terminology and core concepts with 3D-flip flashcards, shuffle mode, and spaced review tracking.',
    },
    {
      icon: HelpCircle,
      title: 'AI Quiz Generation',
      description:
        'Test your comprehension with auto-generated multiple-choice quizzes, instant grading, and explanations.',
    },
    {
      icon: CheckSquare,
      title: 'Revision Sheets',
      description:
        'Get exam-ready cheat sheets highlighting high-yield concepts, common pitfalls, and rapid self-checks.',
    },
    {
      icon: Film,
      title: 'Smart Highlights',
      description:
        'Jump straight to the most important moments with timestamp-bounded clip playback and topic labels.',
    },
    {
      icon: MessageSquareText,
      title: 'Ask the Video (RAG)',
      description:
        'Ask any question and get accurate answers grounded in semantic transcript retrieval with exact timestamp citations.',
    },
    {
      icon: Eye,
      title: 'Visual Understanding',
      description:
        'Analyze presentation slides, diagrams, charts, and on-screen text to capture knowledge beyond spoken audio.',
    },
  ];

  const steps = [
    {
      num: '01',
      icon: UploadCloud,
      title: 'Upload Your Video',
      description:
        'Drop in any MP4, MOV, MKV, or WebM lecture, workshop, or tutorial into your private workspace.',
    },
    {
      num: '02',
      icon: Cpu,
      title: 'AI Processes & Understands',
      description:
        'Lumio AI extracts audio, transcribes speech with Faster-Whisper, indexes chunks for RAG, and analyzes visual frames.',
    },
    {
      num: '03',
      icon: GraduationCap,
      title: 'Learn Smarter & Faster',
      description:
        'Study with tailored notes, flashcards, quizzes, smart highlights, and interactive Q&A all in one place.',
    },
  ];

  const benefits = [
    'Save hours of manual note-taking on long technical lectures',
    'Verify answers with exact video timestamp citations via RAG',
    'Never miss visual diagrams, slides, or charts shown on screen',
    'Private, user-isolated workspace secured with Firebase Auth',
  ];

  return (
    <div style={{ minHeight: '100vh', background: 'var(--color-bg)', color: 'var(--color-text-primary)' }}>
      {/* Responsive Navbar */}
      <header
        style={{
          position: 'sticky',
          top: 0,
          zIndex: 50,
          background: 'rgba(255, 255, 255, 0.88)',
          backdropFilter: 'blur(12px)',
          borderBottom: '1px solid var(--color-border)',
        }}
      >
        <div
          style={{
            maxWidth: '1200px',
            margin: '0 auto',
            padding: '0.9rem 1.5rem',
            display: 'flex',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '1rem',
          }}
        >
          {/* Brand Logo */}
          <Link
            to="/"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '0.65rem',
              textDecoration: 'none',
            }}
          >
            <div
              style={{
                width: '36px',
                height: '36px',
                borderRadius: '10px',
                background: 'var(--gradient-primary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
                color: '#FFFFFF',
                boxShadow: '0 4px 14px -2px var(--color-primary-glow)',
              }}
            >
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
                <path d="M5 4L19 12L5 20V4Z" fill="currentColor" fillOpacity="0.95" />
                <circle cx="17" cy="7" r="3" fill="#93C5FD" />
              </svg>
            </div>
            <span
              style={{
                fontWeight: 800,
                fontSize: '1.25rem',
                letterSpacing: '-0.03em',
                color: 'var(--color-text-primary)',
              }}
            >
              Lumio <span style={{ color: 'var(--color-primary)' }}>AI</span>
            </span>
          </Link>

          {/* Desktop Navigation */}
          <nav
            className="landing-desktop-nav"
            style={{
              display: 'flex',
              alignItems: 'center',
              gap: '2rem',
            }}
          >
            <a href="#features" style={{ color: 'var(--color-text-secondary)', fontWeight: 600, fontSize: '0.92rem' }}>
              Features
            </a>
            <a href="#how-it-works" style={{ color: 'var(--color-text-secondary)', fontWeight: 600, fontSize: '0.92rem' }}>
              How It Works
            </a>
            <a href="#about" style={{ color: 'var(--color-text-secondary)', fontWeight: 600, fontSize: '0.92rem' }}>
              About
            </a>
          </nav>

          {/* Desktop Auth CTAs */}
          <div className="landing-desktop-nav" style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
            {user ? (
              <Link to="/dashboard" className="lumio-btn-primary" style={{ padding: '0.55rem 1.2rem', fontSize: '0.9rem' }}>
                <span>Go to Workspace</span>
                <ArrowRight size={16} />
              </Link>
            ) : (
              <>
                <Link
                  to="/login"
                  style={{
                    color: 'var(--color-text-primary)',
                    fontWeight: 600,
                    fontSize: '0.92rem',
                    padding: '0.5rem 0.9rem',
                  }}
                >
                  Login
                </Link>
                <Link
                  to="/signup"
                  className="lumio-btn-primary"
                  style={{ padding: '0.55rem 1.2rem', fontSize: '0.9rem' }}
                >
                  <span>Get Started</span>
                  <ArrowRight size={16} />
                </Link>
              </>
            )}
          </div>

          {/* Mobile Hamburger */}
          <button
            type="button"
            className="landing-mobile-toggle"
            onClick={() => setMobileMenuOpen((prev) => !prev)}
            aria-label="Toggle menu"
            style={{
              display: 'none',
              background: 'transparent',
              color: 'var(--color-text-primary)',
              padding: '0.4rem',
            }}
          >
            {mobileMenuOpen ? <X size={24} /> : <Menu size={24} />}
          </button>
        </div>

        {/* Mobile Dropdown Menu */}
        {mobileMenuOpen && (
          <div
            style={{
              padding: '1rem 1.5rem 1.5rem',
              borderTop: '1px solid var(--color-border)',
              background: 'var(--color-surface)',
              display: 'flex',
              flexDirection: 'column',
              gap: '0.85rem',
            }}
          >
            <a href="#features" onClick={() => setMobileMenuOpen(false)} style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
              Features
            </a>
            <a href="#how-it-works" onClick={() => setMobileMenuOpen(false)} style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
              How It Works
            </a>
            <a href="#about" onClick={() => setMobileMenuOpen(false)} style={{ fontWeight: 600, color: 'var(--color-text-primary)' }}>
              About
            </a>
            <div style={{ display: 'flex', gap: '0.75rem', paddingTop: '0.5rem' }}>
              {user ? (
                <Link to="/dashboard" className="lumio-btn-primary" style={{ flex: 1 }}>
                  Go to Workspace
                </Link>
              ) : (
                <>
                  <Link
                    to="/login"
                    style={{
                      flex: 1,
                      textAlign: 'center',
                      padding: '0.65rem',
                      borderRadius: 'var(--radius)',
                      border: '1px solid var(--color-border)',
                      fontWeight: 600,
                      color: 'var(--color-text-primary)',
                    }}
                  >
                    Login
                  </Link>
                  <Link to="/signup" className="lumio-btn-primary" style={{ flex: 1 }}>
                    Get Started
                  </Link>
                </>
              )}
            </div>
          </div>
        )}
      </header>

      {/* Hero Section */}
      <section
        style={{
          maxWidth: '1200px',
          margin: '0 auto',
          padding: '4.5rem 1.5rem 4rem',
          textAlign: 'center',
        }}
      >
        <div
          style={{
            display: 'inline-flex',
            alignItems: 'center',
            gap: '0.45rem',
            padding: '0.38rem 0.9rem',
            borderRadius: 'var(--radius-full)',
            background: 'var(--color-primary-surface)',
            border: '1px solid rgba(37, 99, 235, 0.2)',
            color: 'var(--color-primary)',
            fontSize: '0.82rem',
            fontWeight: 700,
            marginBottom: '1.5rem',
          }}
        >
          <Sparkles size={14} />
          <span>Multimodal AI Video Learning Platform</span>
        </div>

        <h1
          style={{
            fontSize: 'clamp(2.35rem, 5vw, 3.75rem)',
            fontWeight: 800,
            letterSpacing: '-0.03em',
            lineHeight: 1.12,
            maxWidth: '820px',
            margin: '0 auto 1.25rem',
            color: 'var(--color-text-primary)',
          }}
        >
          Turn Long Videos Into{' '}
          <span style={{ color: 'var(--color-primary)' }}>Smarter Learning.</span>
        </h1>

        <p
          style={{
            fontSize: 'clamp(1.05rem, 2vw, 1.2rem)',
            color: 'var(--color-text-secondary)',
            maxWidth: '660px',
            margin: '0 auto 2.25rem',
            lineHeight: 1.65,
          }}
        >
          Transform educational videos into concise summaries, smart notes, flashcards,
          quizzes, and interactive insights with AI.
        </p>

        <div
          style={{
            display: 'flex',
            justifyContent: 'center',
            alignItems: 'center',
            gap: '1rem',
            flexWrap: 'wrap',
            marginBottom: '4rem',
          }}
        >
          <Link
            to={user ? '/dashboard' : '/signup'}
            className="lumio-btn-primary"
            style={{ padding: '0.85rem 1.85rem', fontSize: '1rem' }}
          >
            <span>{user ? 'Open My Workspace' : 'Get Started for Free'}</span>
            <ArrowRight size={18} />
          </Link>
          <a
            href="#features"
            style={{
              padding: '0.85rem 1.75rem',
              borderRadius: 'var(--radius)',
              background: 'var(--color-surface)',
              border: '1px solid var(--color-border)',
              color: 'var(--color-text-primary)',
              fontWeight: 700,
              fontSize: '1rem',
              boxShadow: 'var(--shadow-sm)',
            }}
          >
            Explore Features
          </a>
        </div>

        {/* Product UI Preview */}
        <div
          className="lumio-card"
          style={{
            maxWidth: '1040px',
            margin: '0 auto',
            borderRadius: '20px',
            border: '1px solid var(--color-border)',
            boxShadow: 'var(--shadow-lg)',
            background: 'var(--color-surface)',
            overflow: 'hidden',
            textAlign: 'left',
          }}
        >
          {/* Mock Window Chrome */}
          <div
            style={{
              padding: '0.75rem 1.25rem',
              borderBottom: '1px solid var(--color-border)',
              background: 'var(--color-bg)',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
            }}
          >
            <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem' }}>
              <span style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#EF4444' }} />
              <span style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#F59E0B' }} />
              <span style={{ width: '10px', height: '10px', borderRadius: '50%', background: '#10B981' }} />
            </div>
            <div
              style={{
                fontSize: '0.75rem',
                fontFamily: 'var(--font-mono)',
                color: 'var(--color-text-muted)',
                background: 'var(--color-surface)',
                padding: '0.2rem 0.85rem',
                borderRadius: '999px',
                border: '1px solid var(--color-border)',
              }}
            >
              lumio.ai/workspace/study-space
            </div>
            <div style={{ width: '48px' }} />
          </div>

          {/* Preview Body */}
          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
              gap: '1.5rem',
              padding: '1.75rem',
            }}
          >
            {/* Left: Video + Smart Highlights */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div
                style={{
                  borderRadius: '12px',
                  background: '#0F172A',
                  padding: '1.25rem',
                  color: '#FFFFFF',
                  position: 'relative',
                  minHeight: '190px',
                  display: 'flex',
                  flexDirection: 'column',
                  justifyContent: 'space-between',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                  <span
                    style={{
                      fontSize: '0.72rem',
                      fontWeight: 700,
                      padding: '0.22rem 0.6rem',
                      borderRadius: '999px',
                      background: 'rgba(37, 99, 235, 0.3)',
                      color: '#93C5FD',
                    }}
                  >
                    Visual Frame Detected • Slide 04
                  </span>
                  <span style={{ fontSize: '0.75rem', fontFamily: 'var(--font-mono)', color: '#94A3B8' }}>
                    04:12 / 18:45
                  </span>
                </div>

                <div style={{ textAlign: 'center', padding: '1rem 0' }}>
                  <div
                    style={{
                      width: '48px',
                      height: '48px',
                      borderRadius: '50%',
                      background: 'var(--color-primary)',
                      display: 'inline-flex',
                      alignItems: 'center',
                      justifyContent: 'center',
                      marginBottom: '0.5rem',
                      boxShadow: '0 0 24px rgba(37,99,235,0.6)',
                    }}
                  >
                    <Play size={20} fill="#FFFFFF" color="#FFFFFF" />
                  </div>
                  <div style={{ fontSize: '0.92rem', fontWeight: 700 }}>
                    System Design: Event-Driven Architecture
                  </div>
                </div>

                <div style={{ height: '4px', background: 'rgba(255,255,255,0.15)', borderRadius: '999px', overflow: 'hidden' }}>
                  <div style={{ width: '38%', height: '100%', background: '#3B82F6' }} />
                </div>
              </div>

              {/* Highlights Strip */}
              <div
                style={{
                  padding: '1rem',
                  borderRadius: '12px',
                  background: 'var(--color-bg)',
                  border: '1px solid var(--color-border)',
                }}
              >
                <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--color-primary)', marginBottom: '0.6rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  <Clock size={14} />
                  <span>SMART HIGHLIGHTS</span>
                </div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: '0.45rem' }}>
                  {[
                    { time: '01:24 – 02:50', label: 'Producer-Consumer Decoupling' },
                    { time: '04:10 – 06:05', label: 'Diagram: Message Broker Topology' },
                  ].map((hl, i) => (
                    <div
                      key={i}
                      style={{
                        display: 'flex',
                        justifyContent: 'space-between',
                        alignItems: 'center',
                        padding: '0.45rem 0.65rem',
                        borderRadius: '8px',
                        background: 'var(--color-surface)',
                        border: '1px solid var(--color-border-subtle)',
                        fontSize: '0.82rem',
                      }}
                    >
                      <span style={{ fontWeight: 600 }}>{hl.label}</span>
                      <span style={{ fontFamily: 'var(--font-mono)', fontSize: '0.74rem', color: 'var(--color-primary)' }}>
                        {hl.time}
                      </span>
                    </div>
                  ))}
                </div>
              </div>
            </div>

            {/* Right: Study Space & RAG Q&A */}
            <div style={{ display: 'flex', flexDirection: 'column', gap: '1rem' }}>
              <div
                style={{
                  padding: '1.1rem',
                  borderRadius: '12px',
                  background: 'var(--color-primary-surface)',
                  border: '1px solid rgba(37, 99, 235, 0.18)',
                }}
              >
                <div style={{ display: 'flex', gap: '0.45rem', marginBottom: '0.75rem', flexWrap: 'wrap' }}>
                  {['Study Notes', 'Flashcards', 'AI Quiz', 'Revision Sheet'].map((tab, idx) => (
                    <span
                      key={tab}
                      style={{
                        padding: '0.25rem 0.65rem',
                        borderRadius: '6px',
                        fontSize: '0.75rem',
                        fontWeight: 700,
                        background: idx === 0 ? 'var(--color-primary)' : 'var(--color-surface)',
                        color: idx === 0 ? '#FFFFFF' : 'var(--color-text-secondary)',
                      }}
                    >
                      {tab}
                    </span>
                  ))}
                </div>
                <div style={{ fontSize: '0.88rem', fontWeight: 700, marginBottom: '0.35rem' }}>
                  Core Concept: Asynchronous Queuing
                </div>
                <p style={{ fontSize: '0.82rem', lineHeight: 1.55, margin: 0 }}>
                  Message queues buffer spikes in traffic and prevent downstream service overload by decoupling producers from consumers.
                </p>
              </div>

              <div
                style={{
                  padding: '1.1rem',
                  borderRadius: '12px',
                  background: 'var(--color-bg)',
                  border: '1px solid var(--color-border)',
                  flex: 1,
                }}
              >
                <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--color-text-secondary)', marginBottom: '0.6rem', display: 'flex', alignItems: 'center', gap: '0.35rem' }}>
                  <MessageSquareText size={14} color="var(--color-primary)" />
                  <span>ASK THE VIDEO (RAG GROUNDED)</span>
                </div>
                <div
                  style={{
                    background: 'var(--color-primary)',
                    color: '#FFFFFF',
                    padding: '0.5rem 0.85rem',
                    borderRadius: '10px',
                    fontSize: '0.82rem',
                    fontWeight: 500,
                    marginBottom: '0.65rem',
                    marginLeft: 'auto',
                    maxWidth: '85%',
                  }}
                >
                  Why does the diagram use a dead-letter queue?
                </div>
                <div
                  style={{
                    background: 'var(--color-surface)',
                    border: '1px solid var(--color-border)',
                    padding: '0.65rem 0.85rem',
                    borderRadius: '10px',
                    fontSize: '0.82rem',
                    lineHeight: 1.5,
                  }}
                >
                  At <strong>[04:10s – 04:45s]</strong>, failed messages are routed to a dead-letter queue after 3 retries so they can be inspected without blocking active consumers.
                  <div style={{ marginTop: '0.4rem', fontSize: '0.74rem', color: 'var(--color-primary)', fontWeight: 700 }}>
                    ⚡ RAG Grounded • 🖼️ Slide Frame Referenced
                  </div>
                </div>
              </div>
            </div>
          </div>
        </div>
      </section>

      {/* Features Section */}
      <section
        id="features"
        style={{
          maxWidth: '1200px',
          margin: '0 auto',
          padding: '4.5rem 1.5rem',
        }}
      >
        <div style={{ textAlign: 'center', maxWidth: '640px', margin: '0 auto 3rem' }}>
          <div
            style={{
              fontSize: '0.8rem',
              fontWeight: 700,
              color: 'var(--color-primary)',
              textTransform: 'uppercase',
              letterSpacing: '0.08em',
              marginBottom: '0.5rem',
            }}
          >
            Platform Capabilities
          </div>
          <h2 style={{ fontSize: 'clamp(1.75rem, 3.5vw, 2.4rem)', fontWeight: 800, marginBottom: '0.75rem' }}>
            Everything You Need to Master Video Content
          </h2>
          <p style={{ fontSize: '1rem', color: 'var(--color-text-secondary)' }}>
            Powered by Faster-Whisper, Grok AI, and semantic RAG retrieval.
          </p>
        </div>

        <div
          style={{
            display: 'grid',
            gridTemplateColumns: 'repeat(auto-fill, minmax(260px, 1fr))',
            gap: '1.35rem',
          }}
        >
          {features.map((feat) => {
            const Icon = feat.icon;
            return (
              <div
                key={feat.title}
                className="lumio-card"
                style={{
                  padding: '1.5rem',
                  display: 'flex',
                  flexDirection: 'column',
                  gap: '0.85rem',
                  transition: 'transform 0.2s ease, box-shadow 0.2s ease',
                }}
              >
                <div
                  style={{
                    width: '44px',
                    height: '44px',
                    borderRadius: '12px',
                    background: 'var(--color-primary-surface)',
                    color: 'var(--color-primary)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                  }}
                >
                  <Icon size={22} />
                </div>
                <h3 style={{ fontSize: '1.1rem', fontWeight: 700 }}>{feat.title}</h3>
                <p style={{ fontSize: '0.9rem', lineHeight: 1.55, margin: 0 }}>{feat.description}</p>
              </div>
            );
          })}
        </div>
      </section>

      {/* How It Works Section */}
      <section
        id="how-it-works"
        style={{
          background: 'var(--color-surface)',
          borderTop: '1px solid var(--color-border)',
          borderBottom: '1px solid var(--color-border)',
          padding: '4.5rem 1.5rem',
        }}
      >
        <div style={{ maxWidth: '1100px', margin: '0 auto' }}>
          <div style={{ textAlign: 'center', maxWidth: '600px', margin: '0 auto 3rem' }}>
            <div
              style={{
                fontSize: '0.8rem',
                fontWeight: 700,
                color: 'var(--color-primary)',
                textTransform: 'uppercase',
                letterSpacing: '0.08em',
                marginBottom: '0.5rem',
              }}
            >
              Simple Workflow
            </div>
            <h2 style={{ fontSize: 'clamp(1.75rem, 3.5vw, 2.35rem)', fontWeight: 800 }}>
              From Raw Video to Study Mastery in 3 Steps
            </h2>
          </div>

          <div
            style={{
              display: 'grid',
              gridTemplateColumns: 'repeat(auto-fit, minmax(260px, 1fr))',
              gap: '1.75rem',
            }}
          >
            {steps.map((step) => {
              const Icon = step.icon;
              return (
                <div
                  key={step.num}
                  style={{
                    padding: '1.75rem',
                    borderRadius: 'var(--radius)',
                    background: 'var(--color-bg)',
                    border: '1px solid var(--color-border)',
                    position: 'relative',
                  }}
                >
                  <div
                    style={{
                      display: 'flex',
                      alignItems: 'center',
                      justifyContent: 'space-between',
                      marginBottom: '1rem',
                    }}
                  >
                    <div
                      style={{
                        width: '46px',
                        height: '46px',
                        borderRadius: '12px',
                        background: 'var(--gradient-primary)',
                        color: '#FFFFFF',
                        display: 'flex',
                        alignItems: 'center',
                        justifyContent: 'center',
                      }}
                    >
                      <Icon size={22} />
                    </div>
                    <span
                      style={{
                        fontFamily: 'var(--font-mono)',
                        fontSize: '1.5rem',
                        fontWeight: 800,
                        color: 'var(--color-border)',
                      }}
                    >
                      {step.num}
                    </span>
                  </div>
                  <h3 style={{ fontSize: '1.15rem', fontWeight: 700, marginBottom: '0.5rem' }}>
                    {step.title}
                  </h3>
                  <p style={{ fontSize: '0.92rem', lineHeight: 1.6, margin: 0 }}>{step.description}</p>
                </div>
              );
            })}
          </div>
        </div>
      </section>

      {/* Benefits / About Section */}
      <section
        id="about"
        style={{
          maxWidth: '1100px',
          margin: '0 auto',
          padding: '4.5rem 1.5rem',
          display: 'grid',
          gridTemplateColumns: 'repeat(auto-fit, minmax(300px, 1fr))',
          gap: '2.5rem',
          alignItems: 'center',
        }}
      >
        <div>
          <div
            style={{
              fontSize: '0.8rem',
              fontWeight: 700,
              color: 'var(--color-primary)',
              textTransform: 'uppercase',
              letterSpacing: '0.08em',
              marginBottom: '0.5rem',
            }}
          >
            Why Lumio AI
          </div>
          <h2 style={{ fontSize: 'clamp(1.75rem, 3.5vw, 2.3rem)', fontWeight: 800, marginBottom: '1rem' }}>
            Built for Deep Understanding, Not Passive Watching
          </h2>
          <p style={{ fontSize: '0.98rem', lineHeight: 1.65, marginBottom: '1.5rem' }}>
            Students, engineers, and lifelong learners spend countless hours scrubbing through
            recorded lectures. Lumio AI combines speech transcription, semantic RAG retrieval,
            and visual frame analysis into your personal learning workspace.
          </p>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '0.85rem' }}>
            {benefits.map((b) => (
              <div key={b} style={{ display: 'flex', alignItems: 'center', gap: '0.65rem' }}>
                <CheckCircle2 size={19} color="var(--color-primary)" style={{ flexShrink: 0 }} />
                <span style={{ fontSize: '0.95rem', fontWeight: 600, color: 'var(--color-text-primary)' }}>
                  {b}
                </span>
              </div>
            ))}
          </div>
        </div>

        <div
          className="lumio-card"
          style={{
            padding: '2rem',
            background: 'var(--color-surface)',
            display: 'flex',
            flexDirection: 'column',
            gap: '1.25rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
            <div
              style={{
                width: '44px',
                height: '44px',
                borderRadius: '12px',
                background: 'var(--color-primary-surface)',
                color: 'var(--color-primary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <ShieldCheck size={22} />
            </div>
            <div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700 }}>Private Personal Workspace</h3>
              <p style={{ fontSize: '0.85rem', margin: 0 }}>
                Every user gets an isolated video library &amp; AI index secured by Firebase Auth.
              </p>
            </div>
          </div>

          <div style={{ display: 'flex', alignItems: 'center', gap: '0.85rem' }}>
            <div
              style={{
                width: '44px',
                height: '44px',
                borderRadius: '12px',
                background: 'var(--color-primary-surface)',
                color: 'var(--color-primary)',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'center',
              }}
            >
              <Zap size={22} />
            </div>
            <div>
              <h3 style={{ fontSize: '1.05rem', fontWeight: 700 }}>Multimodal Intelligence</h3>
              <p style={{ fontSize: '0.85rem', margin: 0 }}>
                Fuses spoken transcripts with slide OCR, charts, and architectural diagrams.
              </p>
            </div>
          </div>
        </div>
      </section>

      {/* Final CTA Section */}
      <section style={{ padding: '1rem 1.5rem 4.5rem' }}>
        <div
          style={{
            maxWidth: '1040px',
            margin: '0 auto',
            padding: '3.25rem 2rem',
            borderRadius: '20px',
            background: 'var(--gradient-primary)',
            color: '#FFFFFF',
            textAlign: 'center',
            boxShadow: '0 20px 40px -12px var(--color-primary-glow)',
          }}
        >
          <h2 style={{ fontSize: 'clamp(1.75rem, 3.5vw, 2.35rem)', fontWeight: 800, color: '#FFFFFF', marginBottom: '0.85rem' }}>
            Ready to Upgrade How You Learn From Video?
          </h2>
          <p style={{ color: '#DBEAFE', fontSize: '1.02rem', maxWidth: '580px', margin: '0 auto 2rem' }}>
            Create your free Lumio AI account and turn your next lecture into interactive notes, quizzes, and Q&amp;A.
          </p>
          <Link
            to={user ? '/dashboard' : '/signup'}
            style={{
              display: 'inline-flex',
              alignItems: 'center',
              gap: '0.5rem',
              background: '#FFFFFF',
              color: 'var(--color-primary)',
              padding: '0.85rem 2rem',
              borderRadius: 'var(--radius)',
              fontWeight: 800,
              fontSize: '1rem',
              boxShadow: '0 8px 20px rgba(0,0,0,0.15)',
            }}
          >
            <span>{user ? 'Go to Dashboard' : 'Get Started for Free'}</span>
            <ArrowRight size={18} />
          </Link>
        </div>
      </section>

      {/* Footer */}
      <footer
        style={{
          borderTop: '1px solid var(--color-border)',
          background: 'var(--color-surface)',
          padding: '2.25rem 1.5rem',
        }}
      >
        <div
          style={{
            maxWidth: '1200px',
            margin: '0 auto',
            display: 'flex',
            justifyContent: 'space-between',
            alignItems: 'center',
            flexWrap: 'wrap',
            gap: '1rem',
          }}
        >
          <div style={{ display: 'flex', alignItems: 'center', gap: '0.6rem' }}>
            <span style={{ fontWeight: 800, fontSize: '1.1rem' }}>
              Lumio <span style={{ color: 'var(--color-primary)' }}>AI</span>
            </span>
            <span style={{ color: 'var(--color-text-muted)', fontSize: '0.85rem' }}>
              • AI-Powered Video Learning Workspace
            </span>
          </div>

          <div style={{ display: 'flex', gap: '1.5rem', fontSize: '0.88rem' }}>
            <a href="#features" style={{ color: 'var(--color-text-secondary)' }}>Features</a>
            <a href="#how-it-works" style={{ color: 'var(--color-text-secondary)' }}>How It Works</a>
            <Link to="/login" style={{ color: 'var(--color-text-secondary)' }}>Login</Link>
            <Link to="/signup" style={{ color: 'var(--color-text-secondary)' }}>Sign Up</Link>
          </div>
        </div>
      </footer>

      <style>{`
        @media (max-width: 768px) {
          .landing-desktop-nav { display: none !important; }
          .landing-mobile-toggle { display: block !important; }
        }
      `}</style>
    </div>
  );
}
