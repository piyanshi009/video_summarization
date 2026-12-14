
import React, { useEffect, useState, useCallback } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { Film, Loader2, Sparkles, Clock, Play, UploadCloud } from "lucide-react";
import { authFetch } from "../utils/api";

const formatSec = (sec) => {
  const total = Math.max(0, Math.floor(Number(sec) || 0));
  const mins = Math.floor(total / 60);
  const secs = total % 60;
  return `${mins}:${String(secs).padStart(2, "0")}`;
};

const readResponse = async (response) => {
  const text = await response.text();

  if (!text) {
    return null;
  }

  try {
    return JSON.parse(text);
  } catch {
    throw new Error("The server returned an invalid response.");
  }
};

const HighlightsPage = ({ videoHistory = [] }) => {
  const navigate = useNavigate();
  const { videoId } = useParams();

  const [highlights, setHighlights] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [selectedVideoId, setSelectedVideoId] = useState(videoId || "");

  // Keep selected video synchronized with the URL
  useEffect(() => {
    setSelectedVideoId(videoId || "");
  }, [videoId]);

  // Load existing highlights for the selected video
  const fetchHighlights = useCallback(async () => {
    if (!videoId) {
      setHighlights([]);
      setError("");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await authFetch(
        `/highlights/${encodeURIComponent(videoId)}`
      );

      const data = await readResponse(response);

      if (response.status === 404) {
        setHighlights([]);
        return;
      }

      if (!response.ok) {
        throw new Error(
          data?.detail ||
            data?.message ||
            "Failed to load highlights."
        );
      }

      setHighlights(
        Array.isArray(data?.highlights) ? data.highlights : []
      );
    } catch (err) {
      setHighlights([]);
      setError(err.message || "Unable to load highlights.");
    } finally {
      setLoading(false);
    }
  }, [videoId]);

  useEffect(() => {
    fetchHighlights();
  }, [fetchHighlights]);

  // Generate highlights using the selected video's actual ID
  const generateHighlights = async (force = false) => {
    if (!videoId) {
      setError("Please select a video first.");
      return;
    }

    setLoading(true);
    setError("");

    try {
      const response = await authFetch(`/highlights/generate`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
        },
        body: JSON.stringify({
          video_id: videoId,
          force: Boolean(force),
        }),
      });

      const data = await readResponse(response);

      if (!response.ok) {
        throw new Error(
          data?.detail ||
            data?.message ||
            `Highlight generation failed (${response.status}).`
        );
      }

      if (!data) {
        throw new Error("The server returned an empty response.");
      }

      setHighlights(
        Array.isArray(data.highlights) ? data.highlights : []
      );
    } catch (err) {
      setError(err.message || "Failed to generate highlights.");
    } finally {
      setLoading(false);
    }
  };

  // Select video and navigate to its Highlights page
  const handleVideoSelect = (e) => {
    const id = e.target.value;

    setSelectedVideoId(id);

    if (id) {
      setError("");
      navigate(`/highlights/${encodeURIComponent(id)}`);
    }
  };

  // Jump to a highlight clip player
  const handleJumpToMoment = (highlight) => {
    const time = Number(highlight.start_time ?? highlight.start) || 0;
    let end = Number(highlight.end_time ?? highlight.end);

    if (isNaN(end) || end <= time) {
      if (highlight.duration && Number(highlight.duration) > 0) {
        end = time + Number(highlight.duration);
      }
    }

    const params = new URLSearchParams();
    if (highlight.id) params.set("highlight", highlight.id);
    params.set("time", String(time));
    if (end > time) params.set("end", String(end));
    if (highlight.title) params.set("title", highlight.title);

    navigate(`/player/${encodeURIComponent(videoId)}?${params.toString()}`);
  };

  const selectedVideoObj = videoHistory.find(
    (v) => (v.video_id ?? v.id ?? v._id) === videoId
  );
  const selectedVideoName =
    selectedVideoObj?.filename || selectedVideoObj?.name || selectedVideoObj?.title || "";

  // All hooks are declared before conditional rendering

  // Video selection screen
  if (!videoId) {
    return (
      <div
        className="page-container"
        style={{
          maxWidth: "840px",
          margin: "0 auto",
          padding: "2rem",
        }}
      >
        <div style={{ marginBottom: "1.5rem" }}>
          <h1
            style={{
              fontSize: "2.2rem",
              fontWeight: 800,
              color: "var(--color-text-primary)",
            }}
          >
            Highlights Studio
          </h1>

          <p style={{ color: "var(--color-text-secondary)" }}>
            Select a processed video to discover its important moments.
          </p>
        </div>

        <div
          className="lumio-card"
          style={{
            padding: "2rem",
            textAlign: "center",
          }}
        >
          <Film size={42} style={{ marginBottom: "1rem" }} />

          <h2>Select a video</h2>

          {videoHistory && videoHistory.length > 0 ? (
            <select
              value={selectedVideoId}
              onChange={handleVideoSelect}
              style={{
                marginTop: "1rem",
                padding: "0.8rem",
                width: "100%",
                maxWidth: "450px",
                borderRadius: "10px",
              }}
            >
              <option value="">Choose a video...</option>

              {videoHistory.map((video, index) => {
                const id =
                  video.video_id ??
                  video.id ??
                  video._id;

                if (!id) return null;

                return (
                  <option key={id || index} value={id}>
                    {video.filename ||
                      video.name ||
                      video.title ||
                      `Video ${index + 1}`}
                  </option>
                );
              })}
            </select>
          ) : (
            <div style={{ marginTop: "1rem" }}>
              <p style={{ marginBottom: "1rem" }}>
                No videos found. Upload and process a video first.
              </p>
              <Link to="/upload" className="lumio-btn-primary">
                <UploadCloud size={17} />
                <span>Upload Video</span>
              </Link>
            </div>
          )}
        </div>
      </div>
    );
  }

  // Highlights page for selected video
  return (
    <div
      className="page-container"
      style={{
        maxWidth: "840px",
        margin: "0 auto",
      }}
    >
      <div style={{ marginBottom: "1.5rem" }}>
        <h1
          style={{
            fontSize: "2.2rem",
            fontWeight: 800,
            marginBottom: "0.35rem",
            color: "var(--color-text-primary)",
          }}
        >
          Highlights Studio
        </h1>

        <p style={{ color: "var(--color-text-secondary)" }}>
          AI-generated important moments from your video
        </p>
      </div>

      {/* Video selector */}
      {videoHistory && videoHistory.length > 0 && (
        <div style={{ marginBottom: "1.5rem" }}>
          <label
            style={{
              display: "block",
              marginBottom: "0.5rem",
              fontWeight: 600,
            }}
          >
            Current video
          </label>

          <select
            value={videoId}
            onChange={handleVideoSelect}
            style={{
              padding: "0.75rem",
              width: "100%",
              maxWidth: "500px",
              borderRadius: "10px",
            }}
          >
            {videoHistory.map((video, index) => {
              const id =
                video.video_id ??
                video.id ??
                video._id;

              if (!id) return null;

              return (
                <option key={id || index} value={id}>
                  {video.filename ||
                    video.name ||
                    video.title ||
                    `Video ${index + 1}`}
                </option>
              );
            })}
          </select>
        </div>
      )}

      {/* Error */}
      {error && (
        <div
          style={{
            color: "var(--color-error)",
            padding: "0.8rem",
            marginBottom: "1rem",
          }}
        >
          {error}
        </div>
      )}

      {/* Loading */}
      {loading && (
        <div
          style={{
            textAlign: "center",
            margin: "2rem",
          }}
        >
          <Loader2 className="spin" size={48} />

          <p style={{ marginTop: "1rem" }}>
            Analyzing your video and generating highlights...
          </p>
        </div>
      )}

      {/* Empty state */}
      {!loading && highlights.length === 0 && !error && (
        <div
          className="lumio-card"
          style={{
            padding: "2rem",
            textAlign: "center",
          }}
        >
          <Sparkles size={36} style={{ marginBottom: "1rem" }} />

          <p>No highlights generated yet.</p>

          <button
            className="lumio-btn-primary"
            onClick={() => generateHighlights(false)}
            disabled={loading}
            style={{ marginTop: "1rem" }}
          >
            <Sparkles size={18} style={{ marginRight: "8px" }} />
            Generate Highlights
          </button>
        </div>
      )}

      {/* Highlights list */}
      {!loading && highlights.length > 0 && (
        <>
          <div
            style={{
              display: "flex",
              justifyContent: "space-between",
              alignItems: "center",
              marginBottom: "1rem",
              flexWrap: "wrap",
              gap: "1rem",
            }}
          >
            <h2>{highlights.length} Highlights Found</h2>

            <button
              className="lumio-btn-primary"
              onClick={() => generateHighlights(true)}
              disabled={loading}
            >
              <Sparkles size={16} style={{ marginRight: "8px" }} />
              Regenerate
            </button>
          </div>

          <div className="highlights-list">
            {highlights.map((highlight, index) => (
              <div
                key={highlight.id || `${highlight.start_time}-${index}`}
                className="lumio-card"
                style={{
                  marginBottom: "1rem",
                  padding: "1.35rem",
                }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "0.75rem", flexWrap: "wrap", marginBottom: "0.65rem" }}>
                  <h3 style={{ margin: 0 }}>
                    {index + 1}. {highlight.title || "Untitled Highlight"}
                  </h3>
                  {highlight.category && (
                    <span className="lumio-badge lumio-badge-primary">
                      {highlight.category}
                    </span>
                  )}
                </div>

                {selectedVideoName && (
                  <div style={{ display: "flex", alignItems: "center", gap: "0.4rem", fontSize: "0.82rem", color: "var(--color-text-muted)", marginBottom: "0.65rem" }}>
                    <Film size={14} />
                    <span>{selectedVideoName}</span>
                  </div>
                )}

                <p style={{ marginBottom: "1rem" }}>
                  {highlight.description || "No description available."}
                </p>

                <div
                  style={{
                    display: "flex",
                    alignItems: "center",
                    gap: "1.25rem",
                    flexWrap: "wrap",
                    marginBottom: "1rem",
                    fontSize: "0.9rem",
                    color: "var(--color-text-secondary)",
                  }}
                >
                  <span style={{ display: "inline-flex", alignItems: "center", gap: "0.4rem" }}>
                    <Clock size={15} />
                    <strong>Time:</strong> {formatSec(highlight.start_time)} – {formatSec(highlight.end_time)}
                  </span>

                  {highlight.duration != null && (
                    <span>
                      <strong>Duration:</strong> {highlight.duration}s
                    </span>
                  )}
                </div>

                <button
                  type="button"
                  className="lumio-btn-primary"
                  onClick={() => handleJumpToMoment(highlight)}
                  style={{ padding: "0.55rem 1.1rem", fontSize: "0.88rem" }}
                >
                  <Play size={15} />
                  <span>Play Highlight</span>
                </button>
              </div>
            ))}
          </div>
        </>
      )}
    </div>
  );
};

export default HighlightsPage;
