import React, { useState, useEffect, useCallback } from 'react';
import { BrowserRouter as Router, Routes, Route, Link, Navigate, Outlet } from 'react-router-dom';
import './index.css';

import { AuthProvider, useAuth } from './context/AuthContext';
import { ThemeProvider } from './context/ThemeContext';
import { authFetch } from './utils/api';
import ProtectedRoute from './components/ProtectedRoute';
import Sidebar from './components/Sidebar';
import TopNav from './components/TopNav';

import LandingPage from './pages/LandingPage.jsx';
import LoginPage from './pages/LoginPage.jsx';
import SignupPage from './pages/SignupPage.jsx';
import ForgotPasswordPage from './pages/ForgotPasswordPage.jsx';

import Dashboard from './pages/Dashboard.jsx';
import UploadPage from './pages/UploadPage.jsx';
import LibraryPage from './pages/LibraryPage.jsx';
import StudySpace from './pages/StudySpace.jsx';
import HighlightsPage from './pages/HighlightsPage.jsx';
import AskVideoPage from './pages/AskVideoPage.jsx';
import SettingsPage from './pages/SettingsPage.jsx';
import ResultsPage from './pages/ResultsPage.jsx';
import VideoPlayerPage from './pages/VideoPlayerPage';

function WorkspaceLayout({ isMobileMenuOpen, toggleMobileMenu, closeMobileMenu }) {
  return (
    <div className="app-container">
      <Sidebar isMobileOpen={isMobileMenuOpen} closeMobileMenu={closeMobileMenu} />

      <div className="app-main-content">
        <TopNav toggleMobileMenu={toggleMobileMenu} isMobileOpen={isMobileMenuOpen} />

        <main style={{ flex: 1, overflowY: 'auto' }}>
          <Outlet />
        </main>
      </div>
    </div>
  );
}

function AppRoutes() {
  const { user, loading: authLoading } = useAuth();
  const [videoHistory, setVideoHistory] = useState([]);
  const [videosLoading, setVideosLoading] = useState(false);
  const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);

  const fetchUserVideos = useCallback(async () => {
    if (!user) {
      setVideoHistory([]);
      return;
    }

    setVideosLoading(true);
    try {
      const response = await authFetch('/videos', { cache: 'no-store' });
      if (response.ok) {
        const data = await response.json();
        setVideoHistory(Array.isArray(data?.videos) ? data.videos : []);
      } else {
        console.error('Failed to fetch user videos, status:', response.status);
        setVideoHistory([]);
      }
    } catch (err) {
      console.error('Failed to fetch user videos:', err);
      setVideoHistory([]);
    } finally {
      setVideosLoading(false);
    }
  }, [user]);

  useEffect(() => {
    // Remove legacy localStorage videoHistory so Firestore/backend is the sole source of truth
    try {
      localStorage.removeItem('videoHistory');
    } catch {
      // ignore storage errors
    }
  }, []);

  useEffect(() => {
    if (!authLoading) {
      fetchUserVideos();
    }
  }, [authLoading, fetchUserVideos]);

  const toggleMobileMenu = () => setIsMobileMenuOpen((prev) => !prev);
  const closeMobileMenu = () => setIsMobileMenuOpen(false);

  return (
    <Routes>
      {/* Public Routes */}
      <Route path="/" element={<LandingPage />} />
      <Route
        path="/login"
        element={user && !authLoading ? <Navigate to="/dashboard" replace /> : <LoginPage />}
      />
      <Route
        path="/signup"
        element={user && !authLoading ? <Navigate to="/dashboard" replace /> : <SignupPage />}
      />
      <Route path="/forgot-password" element={<ForgotPasswordPage />} />

      {/* Protected Workspace Routes */}
      <Route
        element={
          <ProtectedRoute>
            <WorkspaceLayout
              isMobileMenuOpen={isMobileMenuOpen}
              toggleMobileMenu={toggleMobileMenu}
              closeMobileMenu={closeMobileMenu}
            />
          </ProtectedRoute>
        }
      >
        <Route
          path="/dashboard"
          element={
            <Dashboard
              videoHistory={videoHistory}
              setVideoHistory={setVideoHistory}
              videosLoading={videosLoading}
              refreshVideos={fetchUserVideos}
            />
          }
        />
        <Route
          path="/upload"
          element={
            <UploadPage
              setVideoHistory={setVideoHistory}
              refreshVideos={fetchUserVideos}
            />
          }
        />
        <Route
          path="/library"
          element={
            <LibraryPage
              videoHistory={videoHistory}
              setVideoHistory={setVideoHistory}
              videosLoading={videosLoading}
              refreshVideos={fetchUserVideos}
            />
          }
        />
        <Route
          path="/study"
          element={
            <StudySpace
              videoHistory={videoHistory}
              setVideoHistory={setVideoHistory}
              refreshVideos={fetchUserVideos}
            />
          }
        />
        <Route
          path="/study/:videoId"
          element={
            <StudySpace
              videoHistory={videoHistory}
              setVideoHistory={setVideoHistory}
              refreshVideos={fetchUserVideos}
            />
          }
        />
        <Route
          path="/highlights"
          element={<HighlightsPage videoHistory={videoHistory} />}
        />
        <Route
          path="/highlights/:videoId"
          element={<HighlightsPage videoHistory={videoHistory} />}
        />
        <Route
          path="/ask"
          element={<AskVideoPage videoHistory={videoHistory} />}
        />
        <Route
          path="/ask/:videoId"
          element={<AskVideoPage videoHistory={videoHistory} />}
        />
        <Route
          path="/settings"
          element={<SettingsPage videoHistory={videoHistory} setVideoHistory={setVideoHistory} />}
        />
        <Route
          path="/results/:videoId"
          element={<ResultsPage videoHistory={videoHistory} setVideoHistory={setVideoHistory} />}
        />
        <Route path="/player/:videoId" element={<VideoPlayerPage />} />
      </Route>

      {/* 404 Fallback */}
      <Route
        path="*"
        element={
          <div className="page-container" style={{ textAlign: 'center', padding: '5rem 1rem' }}>
            <div style={{ fontSize: '3rem', fontWeight: 800, marginBottom: '0.75rem' }}>404</div>
            <h2 style={{ marginBottom: '0.5rem' }}>Page Not Found</h2>
            <p style={{ color: 'var(--color-text-secondary)', marginBottom: '1.5rem' }}>
              The requested route does not exist or has been moved.
            </p>
            <Link to={user ? '/dashboard' : '/'} className="lumio-btn-primary">
              {user ? 'Return to Dashboard' : 'Return Home'}
            </Link>
          </div>
        }
      />
    </Routes>
  );
}

function App() {
  return (
    <ThemeProvider>
      <AuthProvider>
        <Router>
          <AppRoutes />
        </Router>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
