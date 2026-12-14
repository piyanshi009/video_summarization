
import React, { useState, useEffect, useRef } from 'react';
import { Link } from 'react-router-dom';
import { authFetch, uploadWithProgress } from '../utils/api';
import {
  UploadCloud,
  FileVideo,
  X,
  Copy,
  Download,
  CheckCircle2,
  AlertCircle,
  BookOpen,
  Sparkles,
  RefreshCw,
} from 'lucide-react';

const UploadPage = ({ setVideoHistory, refreshVideos }) => {
  const [file, setFile] = useState(null);
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [loadingStage, setLoadingStage] = useState('');
  const [uploadProgress, setUploadProgress] = useState(0);
  const [processingProgress, setProcessingProgress] = useState(0);
  const [activeVideoId, setActiveVideoId] = useState(null);
  const [result, setResult] = useState(null);
  const [dragOver, setDragOver] = useState(false);

  const pollTimerRef = useRef(null);

  useEffect(() => {
    return () => {
      if (pollTimerRef.current) {
        clearTimeout(pollTimerRef.current);
      }
    };
  }, []);

  const supportedTypes = [
    'video/mp4',
    'video/quicktime',
    'video/x-matroska',
    'video/webm',
  ];

  const maxFileSize = 500 * 1024 * 1024; // 500 MB

  // Validate selected video
  const handleFiles = (files) => {
    const selected = files[0];
    if (!selected) return;

    const lowerName = selected.name.toLowerCase();

    const isSupportedExt = ['.mp4', '.mov', '.mkv', '.webm'].some(
      (ext) => lowerName.endsWith(ext)
    );

    if (!supportedTypes.includes(selected.type) && !isSupportedExt) {
      setError('Unsupported file type. Please upload MP4, MOV, MKV or WebM.');
      setFile(null);
      return;
    }

    if (selected.size > maxFileSize) {
      setError('File is too large. Maximum supported file size is 500 MB.');
      setFile(null);
      return;
    }

    setError('');
    setFile(selected);
    setResult(null);
  };

  // Drag and drop
  const onDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    handleFiles(e.dataTransfer.files);
  };

  const onDragOver = (e) => {
    e.preventDefault();
    setDragOver(true);
  };

  const onDragLeave = () => {
    setDragOver(false);
  };

  const onFileChange = (e) => {
    handleFiles(e.target.files);
    e.target.value = '';
  };

  // Remove selected video
  const removeFile = () => {
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
    setFile(null);
    setResult(null);
    setError('');
    setActiveVideoId(null);
    setUploadProgress(0);
    setProcessingProgress(0);
  };

  const stopPolling = () => {
    if (pollTimerRef.current) {
      clearTimeout(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  };

  const finalizeCompletedVideo = (data) => {
    const originalFilename = data.filename || file?.name || 'video.mp4';
    const normalizedVideo = {
      ...data,
      filename: originalFilename,
      name: originalFilename,
      title: originalFilename,
      summary_generated: Boolean(data.summary && data.summary.trim()),
    };

    setResult(normalizedVideo);
    if (setVideoHistory) {
      setVideoHistory((prev) => {
        const filtered = prev.filter((v) => v.video_id !== normalizedVideo.video_id);
        return [...filtered, normalizedVideo];
      });
    }
    if (refreshVideos) {
      refreshVideos();
    }
  };

  const startPollingStatus = (videoId) => {
    stopPolling();
    let delayMs = 4000;
    let active = true;

    const scheduleNext = (ms) => {
      if (!active) return;
      pollTimerRef.current = setTimeout(pollOnce, ms);
    };

    const pollOnce = async () => {
      if (!active) return;
      try {
        const res = await authFetch(`/videos/${encodeURIComponent(videoId)}/status`, {
          cache: 'no-store',
        });

        // Back off cleanly on 429 / 503 instead of hammering Render
        if (res.status === 429 || res.status === 503) {
          delayMs = Math.min(15000, Math.round(delayMs * 1.6));
          scheduleNext(delayMs);
          return;
        }

        if (!res.ok) {
          scheduleNext(delayMs);
          return;
        }

        delayMs = 4000;
        const data = await res.json();
        setLoadingStage(data.processing_stage || `Status: ${data.status}`);
        if (typeof data.progress === 'number') {
          setProcessingProgress(data.progress);
        }

        if (data.status === 'completed') {
          active = false;
          stopPolling();
          setLoading(false);
          setLoadingStage('');
          setActiveVideoId(null);
          finalizeCompletedVideo(data);
        } else if (data.status === 'failed') {
          active = false;
          stopPolling();
          setLoading(false);
          setLoadingStage('');
          setError(data.error_message || 'Video processing failed. You can retry below.');
          if (refreshVideos) refreshVideos();
        } else {
          scheduleNext(delayMs);
        }
      } catch (err) {
        console.error('Status polling error:', err);
        delayMs = Math.min(15000, Math.round(delayMs * 1.5));
        scheduleNext(delayMs);
      }
    };

    scheduleNext(2000);
  };

  // Upload and process video
  const handleUpload = async () => {
    if (!file || loading) return;

    setLoading(true);
    setError('');
    setUploadProgress(0);
    setProcessingProgress(5);
    setActiveVideoId(null);
    setLoadingStage('Uploading video to server… 0%');

    try {
      const form = new FormData();
      form.append('file', file);

      const data = await uploadWithProgress('/upload', form, (pct) => {
        setUploadProgress(pct);
        setLoadingStage(
          pct < 100
            ? `Uploading video to server… ${pct}%`
            : 'Saving video & queuing background worker…'
        );
      });

      setActiveVideoId(data.video_id);
      setProcessingProgress(data.progress ?? 10);
      setLoadingStage(data.processing_stage || 'Queued for background processing…');

      if (setVideoHistory) {
        setVideoHistory((prev) => {
          const filtered = prev.filter((v) => v.video_id !== data.video_id);
          return [...filtered, data];
        });
      }
      if (refreshVideos) {
        refreshVideos();
      }

      if (data.status === 'completed') {
        setLoading(false);
        setLoadingStage('');
        setActiveVideoId(null);
        finalizeCompletedVideo(data);
      } else {
        startPollingStatus(data.video_id);
      }
    } catch (err) {
      stopPolling();
      setLoading(false);
      setLoadingStage('');
      setError(err.message || 'Something went wrong during video upload.');
    }
  };

  const handleRetry = async () => {
    if (!activeVideoId || loading) return;
    setLoading(true);
    setError('');
    setProcessingProgress(10);
    setLoadingStage('Retrying background processing…');

    try {
      const res = await authFetch(`/videos/${encodeURIComponent(activeVideoId)}/retry`, {
        method: 'POST',
      });
      const data = await res.json().catch(() => ({}));
      if (!res.ok) {
        throw new Error(data.detail || 'Retry failed.');
      }
      startPollingStatus(activeVideoId);
    } catch (err) {
      setLoading(false);
      setLoadingStage('');
      setError(err.message || 'Failed to retry processing.');
    }
  };

  // Copy summary
  const copyToClipboard = async (text) => {
    if (!text) return;

    try {
      await navigator.clipboard.writeText(text);
      alert('Copied to clipboard!');
    } catch (err) {
      console.error('Clipboard error:', err);
    }
  };

  // Download summary as text file
  const downloadText = (text, filename) => {
    const blob = new Blob([text || ''], {
      type: 'text/plain;charset=utf-8',
    });

    const url = URL.createObjectURL(blob);
    const link = document.createElement('a');

    link.href = url;
    link.download = filename;

    document.body.appendChild(link);
    link.click();
    link.remove();

    URL.revokeObjectURL(url);
  };

  // Format file size
  const formatSize = (bytes) => {
    if (!bytes) return '0 B';

    const mb = bytes / (1024 * 1024);
    return `${mb.toFixed(2)} MB`;
  };

  return (
    <div className="page-container" style={{ maxWidth: '1020px' }}>
      {/* Header */}
      <div style={{ marginBottom: '2rem' }}>
        <h1
          style={{
            fontSize: '2.1rem',
            fontWeight: 800,
            marginBottom: '0.4rem',
          }}
        >
          Upload & Process Video
        </h1>

        <p
          style={{
            color: 'var(--color-text-secondary)',
            fontSize: '1rem',
          }}
        >
          Upload any lecture, webinar, or recording to extract structured
          summaries and learning tools.
        </p>
      </div>

      {!result ? (
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '1.5rem',
          }}
        >
          {/* Drag & Drop Zone */}
          <div
            onDrop={onDrop}
            onDragOver={onDragOver}
            onDragLeave={onDragLeave}
            style={{
              border: `2px dashed ${dragOver
                ? 'var(--color-primary)'
                : 'var(--color-border)'
                }`,
              borderRadius: 'var(--radius-lg)',
              background: dragOver
                ? 'var(--color-primary-light)'
                : 'var(--color-surface)',
              padding: '3.5rem 2rem',
              textAlign: 'center',
              cursor: 'pointer',
              transition: 'all var(--transition-normal)',
              position: 'relative',
              boxShadow: dragOver
                ? 'var(--shadow-glow)'
                : 'var(--shadow-sm)',
            }}
            onClick={() =>
              document.getElementById('video-file-input')?.click()
            }
          >
            <input
              id="video-file-input"
              type="file"
              accept=".mp4,.mov,.mkv,.webm,video/*"
              style={{ display: 'none' }}
              onChange={onFileChange}
            />

            <div
              style={{
                width: '68px',
                height: '68px',
                borderRadius: '50%',
                background: 'var(--color-primary-light)',
                color: 'var(--color-primary)',
                display: 'inline-flex',
                alignItems: 'center',
                justifyContent: 'center',
                marginBottom: '1.25rem',
                boxShadow: '0 4px 16px -2px var(--color-primary-glow)',
              }}
            >
              <UploadCloud size={32} />
            </div>

            <h3
              style={{
                fontSize: '1.25rem',
                fontWeight: 700,
                marginBottom: '0.5rem',
                color: 'var(--color-text-primary)',
              }}
            >
              Choose a video file or drag and drop here
            </h3>

            <p
              style={{
                color: 'var(--color-text-secondary)',
                fontSize: '0.92rem',
                marginBottom: '1.25rem',
              }}
            >
              MP4, MOV, MKV, or WebM • Up to 500 MB per file
            </p>

            <span
              className="lumio-btn-secondary"
              style={{
                pointerEvents: 'none',
                display: 'inline-flex',
                fontSize: '0.88rem',
                padding: '0.5rem 1.25rem',
              }}
            >
              Browse Local Files
            </span>
          </div>

          {/* Error Message */}
          {error && (
            <div
              style={{
                padding: '1rem 1.25rem',
                borderRadius: 'var(--radius)',
                background: 'rgba(239, 68, 68, 0.12)',
                border: '1px solid rgba(239, 68, 68, 0.3)',
                color: '#EF4444',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '0.75rem',
                fontSize: '0.95rem',
              }}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.75rem' }}>
                <AlertCircle size={20} style={{ flexShrink: 0 }} />
                <span>{error}</span>
              </div>
              {activeVideoId && !loading && (
                <button
                  type="button"
                  onClick={handleRetry}
                  className="lumio-btn-secondary"
                  style={{ padding: '0.45rem 0.9rem', fontSize: '0.85rem' }}
                >
                  <RefreshCw size={14} />
                  <span>Retry Processing</span>
                </button>
              )}
            </div>
          )}

          {/* Selected File Details */}
          {file && (
            <div
              className="lumio-card"
              style={{
                padding: '1.25rem 1.5rem',
                display: 'flex',
                alignItems: 'center',
                justifyContent: 'space-between',
                flexWrap: 'wrap',
                gap: '1rem',
              }}
            >
              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '1rem',
                }}
              >
                <div
                  style={{
                    width: '44px',
                    height: '44px',
                    borderRadius: '10px',
                    background: 'var(--color-primary-light)',
                    color: 'var(--color-primary)',
                    display: 'flex',
                    alignItems: 'center',
                    justifyContent: 'center',
                    flexShrink: 0,
                  }}
                >
                  <FileVideo size={22} />
                </div>

                <div>
                  <div
                    style={{
                      fontWeight: 700,
                      fontSize: '1rem',
                      color: 'var(--color-text-primary)',
                    }}
                  >
                    {file.name}
                  </div>

                  <div
                    style={{
                      fontSize: '0.82rem',
                      color: 'var(--color-text-muted)',
                      marginTop: '0.15rem',
                    }}
                  >
                    {formatSize(file.size)} • {file.type || 'video'}
                  </div>
                </div>
              </div>

              <div
                style={{
                  display: 'flex',
                  alignItems: 'center',
                  gap: '0.75rem',
                }}
              >
                <button
                  type="button"
                  onClick={removeFile}
                  disabled={loading}
                  className="lumio-btn-secondary"
                  style={{
                    padding: '0.5rem 1rem',
                    fontSize: '0.88rem',
                  }}
                >
                  <X size={15} />
                  <span>Remove</span>
                </button>

                <button
                  type="button"
                  onClick={handleUpload}
                  disabled={loading}
                  className="lumio-btn-primary"
                  style={{
                    padding: '0.65rem 1.5rem',
                    fontSize: '0.95rem',
                    opacity: loading ? 0.75 : 1,
                  }}
                >
                  {loading ? (
                    <>
                      <RefreshCw
                        size={17}
                        className="spin-icon"
                        style={{
                          animation: 'spin 1.2s linear infinite',
                        }}
                      />
                      <span>Processing…</span>
                    </>
                  ) : (
                    <>
                      <Sparkles size={17} />
                      <span>Start Processing</span>
                    </>
                  )}
                </button>
              </div>
            </div>
          )}

          {/* Processing Status */}
          {loading && (
            <div
              className="lumio-card"
              style={{
                padding: '2rem',
                textAlign: 'center',
                display: 'flex',
                flexDirection: 'column',
                alignItems: 'center',
                gap: '1rem',
              }}
            >
              <div
                style={{
                  width: '54px',
                  height: '54px',
                  borderRadius: '50%',
                  border: '3px solid var(--color-border)',
                  borderTopColor: 'var(--color-primary)',
                  animation: 'spin 1s linear infinite',
                }}
              />

              <div>
                <h4
                  style={{
                    fontSize: '1.15rem',
                    fontWeight: 700,
                    color: 'var(--color-text-primary)',
                    marginBottom: '0.35rem',
                  }}
                >
                  Processing Your Video
                </h4>

                <p
                  style={{
                    color: 'var(--color-lavender)',
                    fontSize: '0.95rem',
                    fontWeight: 600,
                  }}
                >
                  {loadingStage ||
                    'Extracting speech and computing embeddings…'}
                </p>

                <p
                  style={{
                    color: 'var(--color-text-muted)',
                    fontSize: '0.82rem',
                    marginTop: '0.5rem',
                  }}
                >
                  {uploadProgress < 100
                    ? `Uploading: ${uploadProgress}%`
                    : `Stage Progress: ${processingProgress}% • Runs safely in background`}
                </p>

                <div
                  style={{
                    width: '280px',
                    height: '6px',
                    borderRadius: '999px',
                    background: 'var(--color-border)',
                    overflow: 'hidden',
                    margin: '0.85rem auto 0',
                  }}
                >
                  <div
                    style={{
                      width: `${Math.max(5, uploadProgress < 100 ? uploadProgress : processingProgress)}%`,
                      height: '100%',
                      background: 'var(--gradient-primary)',
                      borderRadius: '999px',
                      transition: 'width 0.35s ease',
                    }}
                  />
                </div>
              </div>
            </div>
          )}
        </div>
      ) : (
        /* Result View */
        <div
          style={{
            display: 'flex',
            flexDirection: 'column',
            gap: '1.5rem',
          }}
        >
          {/* Success Banner */}
          <div
            className="lumio-card lumio-success-pop"
            style={{
              padding: '1.5rem 1.75rem',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '1rem',
              background:
                'linear-gradient(135deg, rgba(16, 185, 129, 0.1) 0%, var(--color-primary-light) 100%)',
              borderColor: 'rgba(16, 185, 129, 0.35)',
            }}
          >
            <div
              style={{
                display: 'flex',
                alignItems: 'center',
                gap: '0.85rem',
              }}
            >
              <div
                style={{
                  width: '42px',
                  height: '42px',
                  borderRadius: '50%',
                  background: '#10B981',
                  color: '#FFFFFF',
                  display: 'flex',
                  alignItems: 'center',
                  justifyContent: 'center',
                  flexShrink: 0,
                }}
              >
                <CheckCircle2 size={24} />
              </div>

              <div>
                <h3
                  style={{
                    fontSize: '1.15rem',
                    fontWeight: 700,
                    color: 'var(--color-text-primary)',
                  }}
                >
                  Video Processed Successfully
                </h3>

                <div
                  style={{
                    fontSize: '0.85rem',
                    color: 'var(--color-text-secondary)',
                    marginTop: '0.15rem',
                  }}
                >
                  {result.filename} • Language:{' '}
                  {result.language?.toUpperCase() || 'EN'} • ID:{' '}
                  {result.video_id?.slice(0, 10)}...
                </div>
              </div>
            </div>

            <div
              style={{
                display: 'flex',
                gap: '0.75rem',
                flexWrap: 'wrap',
              }}
            >
              <Link
                to="/study"
                className="lumio-btn-primary"
                style={{
                  padding: '0.55rem 1.25rem',
                  fontSize: '0.88rem',
                }}
              >
                <BookOpen size={16} />
                <span>Open in Study Space</span>
              </Link>

              <button
                type="button"
                onClick={removeFile}
                className="lumio-btn-secondary"
                style={{
                  padding: '0.55rem 1.25rem',
                  fontSize: '0.88rem',
                }}
              >
                Upload Another
              </button>
            </div>
          </div>

          {/* AI Summary */}
          <div
            className="lumio-card"
            style={{
              padding: '2rem',
              minHeight: '350px',
            }}
          >
            <div
              style={{
                display: 'flex',
                justifyContent: 'space-between',
                alignItems: 'center',
                marginBottom: '1.25rem',
                flexWrap: 'wrap',
                gap: '1rem',
              }}
            >
              <h3
                style={{
                  fontSize: '1.25rem',
                  fontWeight: 700,
                  color: 'var(--color-text-primary)',
                }}
              >
                Executive AI Summary
              </h3>

              <div
                style={{
                  display: 'flex',
                  gap: '0.5rem',
                }}
              >
                <button
                  type="button"
                  onClick={() => copyToClipboard(result.summary)}
                  className="lumio-btn-secondary"
                  style={{
                    padding: '0.45rem 0.85rem',
                    fontSize: '0.85rem',
                  }}
                >
                  <Copy size={15} />
                  <span>Copy</span>
                </button>

                <button
                  type="button"
                  onClick={() =>
                    downloadText(
                      result.summary,
                      `${result.filename || 'video'}_summary.txt`
                    )
                  }
                  className="lumio-btn-secondary"
                  style={{
                    padding: '0.45rem 0.85rem',
                    fontSize: '0.85rem',
                  }}
                >
                  <Download size={15} />
                  <span>Download</span>
                </button>
              </div>
            </div>

            <div
              style={{
                lineHeight: 1.7,
                fontSize: '1rem',
                color: 'var(--color-text-primary)',
                whiteSpace: 'pre-wrap',
              }}
            >
              {result.summary || 'No summary generated.'}
            </div>
          </div>
        </div>
      )}

      {/* Animation */}
      <style>
        {`
          @keyframes spin {
            from {
              transform: rotate(0deg);
            }
            to {
              transform: rotate(360deg);
            }
          }
        `}
      </style>
    </div>
  );
};

export default UploadPage;
