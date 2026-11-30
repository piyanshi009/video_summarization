import { auth } from '../firebase';

export const API_BASE =
  import.meta.env.VITE_API_URL ||
  import.meta.env.VITE_REACT_APP_API_URL ||
  'https://video-summarization-jvhm.onrender.com';

/**
 * Retrieve the current Firebase ID token if a user is signed in.
 */
export async function getAuthToken() {
  if (!auth?.currentUser) return null;

  try {
    return await auth.currentUser.getIdToken();
  } catch (err) {
    console.error('Failed to get Firebase ID token:', err);
    return null;
  }
}

/**
 * Wrapper around fetch() that automatically attaches
 * Authorization: Bearer <Firebase_ID_Token>
 */
export async function authFetch(pathOrUrl, options = {}) {
  const url = pathOrUrl.startsWith('http')
    ? pathOrUrl
    : `${API_BASE}${pathOrUrl.startsWith('/') ? '' : '/'}${pathOrUrl}`;

  const token = await getAuthToken();
  const headers = new Headers(options.headers || {});

  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }

  return fetch(url, {
    ...options,
    headers,
  });
}