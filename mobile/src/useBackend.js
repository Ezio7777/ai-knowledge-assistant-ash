import { useCallback, useEffect, useRef, useState } from 'react';
import { AppState } from 'react-native';
import * as DocumentPicker from 'expo-document-picker';
import { deleteDocument, getTasks, listDocuments, uploadDocument } from './api';

// All server data + actions in one place, shared by both tabs.
export default function useBackend() {
  const [docs, setDocs] = useState(null);      // null = not loaded yet
  const [tasks, setTasks] = useState([]);
  const [error, setError] = useState(null);    // {kind, message} of the last failed load
  const [loading, setLoading] = useState(true);       // first load / retry
  const [refreshing, setRefreshing] = useState(false); // pull-to-refresh
  const [uploading, setUploading] = useState(false);
  const [notice, setNotice] = useState(null);  // {type: 'ok' | 'error', text}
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
      setNotice({ type: 'error', text: e.message });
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

  const clearNotice = useCallback(() => setNotice(null), []);

  return {
    docs, tasks, error, loading, refreshing, uploading, notice,
    refresh, retry: () => refresh(false), upload, removeDoc, clearNotice,
  };
}
