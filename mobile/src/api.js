import Constants from 'expo-constants';

// ---------------------------------------------------------------------------
// Backend URL.
// Leave MANUAL_BASE_URL empty: in normal Expo LAN mode the app auto-detects your
// computer's IP (the backend runs on the same computer as the Expo dev server).
// Set it manually for --tunnel mode, ngrok or a deployed (https) backend, e.g.
//   const MANUAL_BASE_URL = 'https://my-app.onrender.com';
// ---------------------------------------------------------------------------
const MANUAL_BASE_URL = '';

function detectBaseUrl() {
  const hostUri = Constants.expoConfig?.hostUri || Constants.expoGoConfig?.debuggerHost || '';
  const host = hostUri.split(':')[0];
  return /^\d{1,3}(\.\d{1,3}){3}$/.test(host) ? `http://${host}:8000` : '';
}

export const BASE_URL = MANUAL_BASE_URL || detectBaseUrl() || 'http://localhost:8000';

// Errors carry a `kind` so the UI can show the right help: network | timeout | http
function apiError(kind, message) {
  const err = new Error(message);
  err.kind = kind;
  return err;
}

async function request(path, options = {}, timeoutMs = 10000) {
  const url = BASE_URL + path;
  const controller = new AbortController();
  let timedOut = false;
  const timer = setTimeout(() => { timedOut = true; controller.abort(); }, timeoutMs);
  let res;
  try {
    res = await fetch(url, { ...options, signal: controller.signal });
  } catch (e) {
    // Expo's fetch reports an abort as "Fetch request has been canceled" (not as AbortError),
    // so we remember ourselves that OUR timer fired.
    if (timedOut || e.name === 'AbortError') {
      throw apiError('timeout', `No answer from ${url} after ${Math.round(timeoutMs / 1000)}s. Try again.`);
    }
    const msg = e.message || String(e);
    if (/cancel|abort/i.test(msg)) {
      throw apiError('network', `The request was interrupted (${msg}). Keep the app open while it runs and try again.`);
    }
    if (/network|failed to fetch|connection|offline/i.test(msg)) {
      throw apiError('network', `Cannot reach ${url} (${msg}).`);
    }
    throw apiError('client', `Request failed: ${msg}`); // a bug on the phone side, not the network
  } finally {
    clearTimeout(timer);
  }

  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { /* not JSON */ }

  if (!res.ok) throw httpError(res.status, text, data);
  return data;
}

// Turn a failed HTTP response into a readable Error (FastAPI puts the reason in `detail`)
function httpError(status, text, data) {
  let detail = data && data.detail;
  if (Array.isArray(detail)) detail = detail.map((d) => d.msg || JSON.stringify(d)).join('; ');
  // FastAPI's own "no such route" 404 has the detail "Not Found". Our code always says more
  // ("Task not found."), so a bare "Not Found" means the running backend is OLD code.
  if (status === 404 && detail === 'Not Found') {
    detail = 'The backend does not know this route: it is running old code. Stop uvicorn and start it again.';
  }
  const err = apiError('http', `${detail || (text || '').slice(0, 200) || 'Request failed'} (HTTP ${status})`);
  err.status = status;
  return err;
}

export const checkHealth = () => request('/health', {}, 5000);
export const listDocuments = () => request('/documents', {}, 8000);
export const getTasks = () => request('/tasks', {}, 8000);
export const deleteTask = (id) => request(`/tasks/${id}`, { method: 'DELETE' }, 15000);
export const deleteDocument = (name) =>
  request(`/documents/${encodeURIComponent(name)}`, { method: 'DELETE' }, 15000);

export const sendChat = (message) =>
  request('/chat', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ message }),
  }, 120000); // the agent may call several tools

// Upload uses XMLHttpRequest on purpose: newer Expo replaces global fetch with a version
// that rejects React Native's {uri, name, type} file objects in FormData
// ("Unsupported FormDataPart implementation"). RN's XHR supports them on every SDK.
export const uploadDocument = (file) => {
  // Make sure the file name has an extension (the server decides the type from it)
  let name = file.name || 'document';
  try { name = decodeURIComponent(name); } catch (e) { /* keep as is */ } // iOS gives names like %20
  const isPdf = (file.mimeType || '').includes('pdf') || /\.pdf$/i.test(name);
  if (!/\.(pdf|txt)$/i.test(name)) name += isPdf ? '.pdf' : '.txt';

  const form = new FormData();
  form.append('file', { uri: file.uri, name, type: isPdf ? 'application/pdf' : 'text/plain' });

  const url = BASE_URL + '/upload';
  const timeoutMs = 180000; // embedding can be slow
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url);
    xhr.timeout = timeoutMs;
    // Do NOT set Content-Type manually; the multipart boundary is added automatically.
    xhr.onload = () => {
      let data = null;
      try { data = xhr.responseText ? JSON.parse(xhr.responseText) : null; } catch (e) { /* not JSON */ }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(httpError(xhr.status, xhr.responseText, data));
    };
    xhr.onerror = () => reject(apiError('network', `Cannot reach ${url}.`));
    xhr.ontimeout = () => reject(apiError('timeout', `Upload timed out after ${timeoutMs / 1000}s.`));
    xhr.send(form);
  });
};
