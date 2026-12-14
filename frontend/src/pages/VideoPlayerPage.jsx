import { useEffect, useRef, useCallback, useState } from "react";
import { useParams, useSearchParams, useNavigate, Link } from "react-router-dom";
import { ArrowLeft, Play, RotateCcw, Film, AlertCircle, Loader2, UploadCloud } from "lucide-react";
import { API_BASE, getAuthToken } from "../utils/api";

export default function VideoPlayerPage() {
  const { videoId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const videoRef = useRef(null);
  const boundaryRef = useRef(null);
  const startRef = useRef(0);
  const endRef = useRef(0);

  const highlightId = searchParams.get("highlight") || "";
  const highlightTitle = searchParams.get("title") || "";
  const rawTime = searchParams.get("time");
  const rawEnd = searchParams.get("end");

  const time = rawTime !== null ? Math.max(0, parseFloat(rawTime) || 0) : 0;
  const endTime = rawEnd !== null ? Math.max(0, parseFloat(rawEnd) || 0) : 0;
  const hasTimestampRange = rawEnd !== null && endTime > time;

  const [authToken, setAuthToken] = useState("");
  const [playMode, setPlayMode] = useState(() => (highlightId ? "highlight" : "full"));
  const [videoLoading, setVideoLoading] = useState(true);
  const [videoError, setVideoError] = useState("");
  const [videoDuration, setVideoDuration] = useState(0);

  useEffect(() => {
    let active = true;
    getAuthToken().then((tok) => {
      if (active && tok) {
        setAuthToken(tok);
      }
    });
    return () => {
      active = false;
    };
  }, []);

  useEffect(() => {
    setPlayMode(highlightId ? "highlight" : "full");
    setVideoError("");
    setVideoLoading(true);
  }, [videoId, highlightId]);

  const highlightClipSrc =
    authToken && highlightId
      ? `${API_BASE}/highlights/${encodeURIComponent(videoId)}/clip/${encodeURIComponent(
          highlightId
        )}?token=${encodeURIComponent(authToken)}`
      : "";

  const fullVideoSrc = authToken
    ? `${API_BASE}/video/${encodeURIComponent(videoId)}?token=${encodeURIComponent(authToken)}`
    : "";

  const videoSrc =
    playMode === "highlight" && highlightClipSrc ? highlightClipSrc : fullVideoSrc || undefined;

  // Synchronize playback & timestamp boundary when videoSrc or mode changes
  useEffect(() => {
    const video = videoRef.current;
    if (!video || !videoSrc) return;

    setVideoError("");
    setVideoLoading(true);

    const isClipPlayback = playMode === "highlight" && Boolean(highlightId);
    const targetStart = isClipPlayback ? 0 : playMode === "highlight" ? time : 0;
    startRef.current = targetStart;
    endRef.current = isClipPlayback ? 0 : endTime;
    boundaryRef.current = !isClipPlayback && playMode === "highlight" && hasTimestampRange ? endTime : null;

    const startPlayback = () => {
      setVideoLoading(false);
      if (isFinite(video.duration)) {
        setVideoDuration(video.duration);
      }
      if (targetStart > 0 && isFinite(video.duration) && targetStart < video.duration) {
        video.currentTime = targetStart;
      } else {
        video.currentTime = 0;
      }
      const playPromise = video.play();
      if (playPromise !== undefined) {
        playPromise.catch(() => {});
      }
    };

    if (video.readyState >= 1) {
      startPlayback();
    } else {
      video.addEventListener("loadedmetadata", startPlayback, { once: true });
    }

    return () => {
      video.removeEventListener("loadedmetadata", startPlayback);
    };
  }, [videoSrc, playMode, highlightId, time, endTime, hasTimestampRange]);

  // Stop at highlight boundary if playing timestamp range on full video
  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const handleTimeUpdate = () => {
      const boundary = boundaryRef.current;
      if (boundary !== null && boundary > 0 && video.currentTime >= boundary) {
        video.pause();
        video.currentTime = boundary;
      }
    };

    video.addEventListener("timeupdate", handleTimeUpdate);
    return () => {
      video.removeEventListener("timeupdate", handleTimeUpdate);
    };
  }, []);

  const handleVideoError = useCallback(async () => {
    setVideoLoading(false);
    if (!videoSrc) return;

    try {
      const res = await fetch(videoSrc, { headers: { Range: "bytes=0-0" } });
      if (!res.ok) {
        const data = await res.json().catch(() => null);
        setVideoError(
          data?.detail ||
            `Unable to load video (HTTP ${res.status}). The original video file may not be stored on this server.`
        );
        return;
      }
    } catch {
      // ignore probe failure
    }
    setVideoError("Video playback failed. Please check your connection or re-upload the video.");
  }, [videoSrc]);

  const replayHighlight = useCallback(() => {
    setVideoError("");
    if (highlightId && playMode !== "highlight") {
      setPlayMode("highlight");
      return;
    }

    const video = videoRef.current;
    if (!video) return;

    const isClipPlayback = Boolean(highlightId) && playMode === "highlight";
    const targetStart = isClipPlayback ? 0 : time;
    boundaryRef.current = !isClipPlayback && hasTimestampRange ? endTime : null;

    video.pause();
    video.currentTime = targetStart;
    const playPromise = video.play();
    if (playPromise !== undefined) {
      playPromise.catch(() => {});
    }
  }, [highlightId, playMode, time, endTime, hasTimestampRange]);

  const playFullVideo = useCallback(() => {
    setVideoError("");
    if (playMode !== "full") {
      setPlayMode("full");
      return;
    }

    const video = videoRef.current;
    if (!video) return;

    boundaryRef.current = null;
    video.pause();
    video.currentTime = 0;
    const playPromise = video.play();
    if (playPromise !== undefined) {
      playPromise.catch(() => {});
    }
  }, [playMode]);

  const isShowingHighlight = playMode === "highlight" && (Boolean(highlightId) || hasTimestampRange);

  return (
    <div className="page-container" style={{ maxWidth: "1020px" }}>
      <div style={{ marginBottom: "1.25rem", display: "flex", alignItems: "center", justifyContent: "space-between", flexWrap: "wrap", gap: "0.75rem" }}>
        <button
          type="button"
          onClick={() => navigate(-1)}
          className="lumio-btn-secondary"
          style={{ padding: "0.5rem 0.95rem", fontSize: "0.88rem" }}
        >
          <ArrowLeft size={16} />
          <span>Back</span>
        </button>

        <span className="lumio-badge lumio-badge-primary">
          <Film size={13} />
          <span>{isShowingHighlight ? "Highlight Clip" : "Full Original Video"}</span>
        </span>
      </div>

      <div className="lumio-card" style={{ padding: "1.5rem" }}>
        <h2 style={{ fontSize: "1.4rem", fontWeight: 800, marginBottom: "0.35rem", color: "var(--color-text-primary)" }}>
          {isShowingHighlight ? highlightTitle || "Playing Highlight" : "Playing Full Video"}
        </h2>

        <p style={{ fontSize: "0.9rem", color: "var(--color-text-secondary)", marginBottom: "1.25rem" }}>
          {isShowingHighlight
            ? `Segment: ${time.toFixed(1)}s – ${endTime.toFixed(1)}s`
            : videoDuration > 0
              ? `Full video duration: ${videoDuration.toFixed(1)}s`
              : "Streaming original uploaded video"}
        </p>

        {videoError ? (
          <div
            style={{
              padding: "2rem 1.5rem",
              borderRadius: "var(--radius)",
              background: "rgba(239, 68, 68, 0.08)",
              border: "1px solid rgba(239, 68, 68, 0.3)",
              textAlign: "center",
              display: "flex",
              flexDirection: "column",
              alignItems: "center",
              gap: "0.85rem",
            }}
          >
            <AlertCircle size={32} style={{ color: "var(--color-error)" }} />
            <div style={{ fontWeight: 700, color: "var(--color-text-primary)" }}>
              Video Unavailable
            </div>
            <p style={{ maxWidth: "460px", fontSize: "0.92rem", color: "var(--color-text-secondary)" }}>
              {videoError}
            </p>
            <Link to="/upload" className="lumio-btn-primary" style={{ padding: "0.55rem 1.15rem", fontSize: "0.88rem" }}>
              <UploadCloud size={16} />
              <span>Upload Video</span>
            </Link>
          </div>
        ) : (
          <div style={{ position: "relative", borderRadius: "var(--radius)", overflow: "hidden", background: "#000" }}>
            {videoLoading && (
              <div
                style={{
                  position: "absolute",
                  inset: 0,
                  display: "flex",
                  alignItems: "center",
                  justifyContent: "center",
                  gap: "0.6rem",
                  background: "rgba(15, 23, 42, 0.72)",
                  color: "#F1F5F9",
                  zIndex: 2,
                  pointerEvents: "none",
                  fontSize: "0.92rem",
                  fontWeight: 600,
                }}
              >
                <Loader2 size={20} className="lumio-spin" />
                <span>Loading video stream…</span>
              </div>
            )}

            <video
              key={videoSrc || "empty"}
              ref={videoRef}
              controls
              playsInline
              preload="metadata"
              onLoadedMetadata={() => {
                setVideoLoading(false);
                if (videoRef.current && isFinite(videoRef.current.duration)) {
                  setVideoDuration(videoRef.current.duration);
                }
              }}
              onCanPlay={() => setVideoLoading(false)}
              onError={handleVideoError}
              style={{
                width: "100%",
                maxHeight: "540px",
                display: "block",
                background: "#000",
              }}
              src={videoSrc}
            />
          </div>
        )}

        <div
          style={{
            display: "flex",
            gap: "0.85rem",
            marginTop: "1.25rem",
            flexWrap: "wrap",
          }}
        >
          {(highlightId || hasTimestampRange) && (
            <button
              type="button"
              onClick={replayHighlight}
              className="lumio-btn-primary"
              style={{ padding: "0.65rem 1.25rem", fontSize: "0.9rem" }}
            >
              <RotateCcw size={16} />
              <span>Replay Highlight</span>
            </button>
          )}

          <button
            type="button"
            onClick={playFullVideo}
            className="lumio-btn-secondary"
            style={{ padding: "0.65rem 1.25rem", fontSize: "0.9rem" }}
          >
            <Play size={16} />
            <span>Play Full Video</span>
          </button>
        </div>
      </div>
    </div>
  );
}
