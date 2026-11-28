
import { useEffect, useRef, useCallback } from "react";
import { useParams, useSearchParams, useNavigate } from "react-router-dom";

const API_BASE =
  import.meta.env.VITE_REACT_APP_API_URL ||
  import.meta.env.VITE_API_URL ||
  "http://127.0.0.1:8000";

export default function VideoPlayerPage() {
  const { videoId } = useParams();
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const videoRef = useRef(null);
  const boundaryRef = useRef(null);
  const startRef = useRef(0);
  const endRef = useRef(0);

  const time = Math.max(0, Number(searchParams.get("time") || 0));
  const endTime = Math.max(0, Number(searchParams.get("end") || 0));
  const isHighlight = endTime > time;

  // =====================================================
  // SEEK TO THE SELECTED HIGHLIGHT
  // =====================================================

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    startRef.current = time;
    endRef.current = endTime;
    boundaryRef.current = isHighlight ? endTime : null;

    video.pause();

    const startPlayback = () => {
      video.currentTime = time;

      const handleSeeked = () => {
        video.play().catch(() => {});
      };

      video.addEventListener("seeked", handleSeeked, { once: true });
    };

    if (video.readyState >= 1) {
      startPlayback();
    } else {
      video.addEventListener("loadedmetadata", startPlayback, {
        once: true,
      });
    }

    return () => {
      video.removeEventListener("loadedmetadata", startPlayback);
    };
  }, [videoId, time, endTime, isHighlight]);

  // =====================================================
  // STOP AT HIGHLIGHT END
  // =====================================================

  useEffect(() => {
    const video = videoRef.current;
    if (!video) return;

    const handleTimeUpdate = () => {
      const boundary = boundaryRef.current;

      if (boundary !== null && video.currentTime >= boundary) {
        video.pause();
        video.currentTime = boundary;
      }
    };

    video.addEventListener("timeupdate", handleTimeUpdate);

    return () => {
      video.removeEventListener("timeupdate", handleTimeUpdate);
    };
  }, []);

  // =====================================================
  // REPLAY CURRENT HIGHLIGHT
  // =====================================================

  const replayHighlight = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;

    boundaryRef.current =
      endRef.current > startRef.current
        ? endRef.current
        : null;

    video.pause();
    video.currentTime = startRef.current;

    const handleSeeked = () => {
      video.play().catch(() => {});
    };

    video.addEventListener("seeked", handleSeeked, {
      once: true,
    });
  }, []);

  // =====================================================
  // PLAY FULL VIDEO
  // =====================================================

  const playFullVideo = useCallback(() => {
    const video = videoRef.current;
    if (!video) return;

    boundaryRef.current = null;

    video.pause();
    video.currentTime = 0;

    const handleSeeked = () => {
      video.play().catch(() => {});
    };

    video.addEventListener("seeked", handleSeeked, {
      once: true,
    });
  }, []);

  // =====================================================
  // UI
  // =====================================================

  return (
    <div
      style={{
        padding: "24px",
        color: "white",
        minHeight: "100vh",
        background: "#0f0f14",
      }}
    >
      <button
        onClick={() => navigate(-1)}
        style={{
          padding: "10px 16px",
          marginBottom: "20px",
          cursor: "pointer",
        }}
      >
        ← Back
      </button>

      <h2>{isHighlight ? "Playing Highlight" : "Playing Video"}</h2>

      <video
        ref={videoRef}
        controls
        playsInline
        style={{
          width: "100%",
          maxWidth: "1000px",
          borderRadius: "12px",
          background: "#000",
          display: "block",
        }}
        src={`${API_BASE}/video/${videoId}`}
      />

      <p>Starting at: {time.toFixed(2)} seconds</p>

      {isHighlight && (
        <p>Highlight ends at: {endTime.toFixed(2)} seconds</p>
      )}

      <div
        style={{
          display: "flex",
          gap: "12px",
          marginTop: "20px",
          flexWrap: "wrap",
        }}
      >
        <button
          onClick={replayHighlight}
          style={{
            padding: "12px 18px",
            borderRadius: "8px",
            cursor: "pointer",
          }}
        >
          ↻ Replay {isHighlight ? "Highlight" : "Video"}
        </button>

        <button
          onClick={playFullVideo}
          style={{
            padding: "12px 18px",
            borderRadius: "8px",
            cursor: "pointer",
          }}
        >
          ▶ Play Full Video
        </button>
      </div>
    </div>
  );
}
