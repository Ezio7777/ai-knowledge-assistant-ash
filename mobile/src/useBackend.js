import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { BASE_URL, checkHealth, deleteDocument, deleteTask, getTasks, listDocuments, uploadDocument } from './api';

// All server data + actions in one place, shared by both tabs.
export default function useBackend() {
  const [docs, setDocs] = useState(null);      // null = not loaded yet
  const [tasks, setTasks] = useState([]);
  const [error, setError] = useState(null);    // {kind, message} of the last failed load
  const [loading, setLoading] = useState(true);       // first load / retry
  const [refreshing, setRefreshing] = useState(false); // pull-to-refresh
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState(null);  // {type: 'ok' | 'error', text}
  const [online, setOnline] = useState(null);   // null = unknown, true/false = server reachable right now
  const hasData = useRef(false);

  const refresh = useCallback(async (pull = false) => {
    if (pull) setRefreshing(true);
    else if (!hasData.current) setLoading(true);
    try {
      const [d, t] = await Promise.all([listDocuments(), getTasks()]);
      setDocs(d);
      setTasks(t);
      setError(null);
      hasData.current = true;
    } catch (e) {
      setError({ kind: e.kind || 'network', message: e.message });
    } finally {
      setLoading(false);
      setRefreshing(false);
    }
  }, []);

  // Load on start, and again whenever the app comes back to the foreground
  useEffect(() => {
    refresh();
    const sub = AppState.addEventListener('change', (s) => { if (s === 'active') refresh(); });
    return () => sub.remove();
  }, [refresh]);

  // Check the server every 30 seconds, only while the app is on screen (not in the background).
  // One failed ping is not enough to say "offline": the server may just be busy, so we need two in a row.
  useEffect(() => {
    let alive = true;
    let fails = 0;
    let id = null;
    const ping = async () => {
      try { await checkHealth(); fails = 0; if (alive) setOnline(true); }
      catch (e) { fails += 1; if (alive && fails >= 2) setOnline(false); }
    };
    const start = () => { if (!id) { ping(); id = setInterval(ping, 30000); } };
    const stop = () => { if (id) { clearInterval(id); id = null; } };
    if (AppState.currentState === 'active') start();
    const sub = AppState.addEventListener('change', (s) => (s === 'active' ? start() : stop()));
    return () => { alive = false; stop(); sub.remove(); };
  }, []);

  // When the server comes back, load the data again
  useEffect(() => { if (online && error) refresh(); }, [online]);

  // Success messages disappear by themselves
  useEffect(() => {
    if (!notice || notice.type !== 'ok') return;
    const t = setTimeout(() => setNotice(null), 4000);
    return () => clearTimeout(t);
  }, [notice]);

  const upload = useCallback(async () => {
    setNotice(null);
    try {
      const res = await DocumentPicker.getDocumentAsync({
        type: ['application/pdf', 'text/plain'],
        copyToCacheDirectory: true,
      });
      if (res.canceled) return;
      setUploading(true);
      const out = await uploadDocument(res.assets[0]);
      setNotice({ type: 'ok', text: `Indexed ${out.file} (${out.chunks} chunks)` });
      await refresh();
    } catch (e) {
      let text = e.message;
      if (e.kind === 'network' || e.kind === 'timeout') {
        // Find out WHY: is the server unreachable, or did only the file fail to send?
        try {
          await checkHealth();
          text = `The server is reachable, but the file could not be sent (${e.message}) Try another file, or save it to the Files app first.`;
        } catch (h) {
          text = `Cannot reach the server at ${BASE_URL}. Check that the backend is running and the phone is on the same Wi-Fi as the computer. Test: open ${BASE_URL}/health in Safari.`;
        }
      }
      setNotice({ type: 'error', text });
    } finally {
      setUploading(false);
    }
  }, [refresh]);

  const removeDoc = useCallback(async (name) => {
    try {
      await deleteDocument(name);
      await refresh();
    } catch (e) {
      setNotice({ type: 'error', text: e.message });
    }
  }, [refresh]);

  const removeTask = useCallback(async (id) => {
    try {
      await deleteTask(id);
      await refresh();
    } catch (e) {
      if (e.status === 404 && /task not found/i.test(e.message)) {
        await refresh();  // already gone on the server: just update the list
        return;
      }
      setNotice({ type: 'error', text: e.message });
    }
  }, [refresh]);

  const clearNotice = useCallback(() => setNotice(null), []);

  return {
    docs, tasks, error, loading, refreshing, uploading, notice, online,
    refresh, retry: () => refresh(false), upload, removeDoc, removeTask, clearNotice,
  };
}
