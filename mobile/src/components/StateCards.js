import React from 'react';
import { ActivityIndicator, ScrollView, StyleSheet, Text, View } from 'react-native';
import { BASE_URL } from '../api';
import { C, shadow } from '../theme';
import FadeIn from './FadeIn';
import PressableScale from './PressableScale';

// Shown while the very first request is running (bounded: max ~8 seconds)
export function ConnectingCard() {
  return (
    <View style={styles.center}>
      <ActivityIndicator size="large" color={C.primary} />
      <Text style={styles.title}>Connecting to server…</Text>
      <Text style={styles.muted}>{BASE_URL}</Text>
    </View>
  );
}

// Shown when the backend can't be reached: exact error + a checklist
export function ConnectionErrorCard({ error, onRetry }) {
  const unreachable = error && (error.kind === 'network' || error.kind === 'timeout');
  return (
    <ScrollView contentContainerStyle={styles.scroll}>
      <FadeIn style={[styles.card, { borderColor: '#fecaca' }]}>
        <Text style={styles.big}>📡</Text>
        <Text style={styles.title}>{unreachable ? "Can't reach the backend" : 'Something went wrong'}</Text>
        <Text style={styles.errBox}>{error ? error.message : 'Unknown error'}</Text>
        {unreachable && (
          <View style={{ alignSelf: 'stretch' }}>
            <Text style={styles.listTitle}>Check these, in order:</Text>
            <Text style={styles.li}>1. Backend is running: <Text style={styles.mono}>uvicorn app.main:app --host 0.0.0.0 --port 8000</Text></Text>
            <Text style={styles.li}>2. Phone and computer are on the same Wi-Fi.</Text>
            <Text style={styles.li}>3. Open <Text style={styles.mono}>{BASE_URL}/health</Text> in Safari on this phone. It must show "status ok".</Text>
            <Text style={styles.li}>4. iPhone: Settings → Expo Go → turn ON "Local Network".</Text>
            <Text style={styles.li}>5. Windows: allow port 8000 in the firewall. Or use --tunnel/ngrok and set MANUAL_BASE_URL in src/api.js.</Text>
          </View>
        )}
        <PressableScale style={styles.btn} onPress={onRetry}>
          <Text style={styles.btnText}>Retry</Text>
        </PressableScale>
      </FadeIn>
    </ScrollView>
  );
}

// Chat is locked until at least one document is uploaded
export function UploadGate({ onUpload, uploading, notice }) {
  return (
    <ScrollView contentContainerStyle={styles.scroll}>
      <FadeIn style={styles.card}>
        <View style={styles.iconCircle}><Text style={{ fontSize: 34 }}>📄</Text></View>
        <Text style={styles.title}>Upload a document to start</Text>
        <Text style={styles.muted}>
          Add a PDF or TXT file. Then ask questions about it and let the assistant create tasks for you.
        </Text>
        {notice && notice.type === 'error' && <Text style={styles.errBox}>{notice.text}</Text>}
        <PressableScale style={[styles.btn, uploading && { opacity: 0.7 }]} onPress={onUpload} disabled={uploading}>
          {uploading
            ? <View style={styles.row}><ActivityIndicator color="#fff" /><Text style={[styles.btnText, { marginLeft: 10 }]}>Indexing…</Text></View>
            : <Text style={styles.btnText}>＋ Choose PDF or TXT</Text>}
        </PressableScale>
        {uploading && <Text style={styles.hint}>Reading, chunking and embedding. This can take 10–30 seconds.</Text>}
        <Text style={styles.hint}>Tip: save the file to the Files app (or AirDrop it) first so you can pick it. Try sample_docs/hr_policy.txt.</Text>
      </FadeIn>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  center: { flex: 1, alignItems: 'center', justifyContent: 'center', padding: 24 },
  scroll: { flexGrow: 1, justifyContent: 'center', padding: 20 },
  card: { backgroundColor: C.card, borderRadius: 20, padding: 22, alignItems: 'center', borderWidth: 1, borderColor: C.border, ...shadow },
  big: { fontSize: 40, marginBottom: 6 },
  iconCircle: { width: 72, height: 72, borderRadius: 36, backgroundColor: C.primarySoft, alignItems: 'center', justifyContent: 'center', marginBottom: 12 },
  title: { fontSize: 18, fontWeight: '700', color: C.text, marginTop: 8, textAlign: 'center' },
  muted: { color: C.muted, textAlign: 'center', marginTop: 8, lineHeight: 20 },
  hint: { color: C.muted, fontSize: 12, textAlign: 'center', marginTop: 12, lineHeight: 17 },
  errBox: { color: '#991b1b', backgroundColor: C.dangerSoft, borderRadius: 10, padding: 10, marginTop: 12, alignSelf: 'stretch', fontSize: 13, lineHeight: 18 },
  listTitle: { fontWeight: '700', color: C.text, marginTop: 16, marginBottom: 6 },
  li: { color: C.text, fontSize: 13, lineHeight: 19, marginBottom: 4 },
  mono: { fontFamily: 'Courier', fontSize: 12, color: C.primary },
  btn: { backgroundColor: C.primary, borderRadius: 14, paddingVertical: 14, paddingHorizontal: 22, alignItems: 'center', marginTop: 18, alignSelf: 'stretch' },
  btnText: { color: '#fff', fontWeight: '700', fontSize: 15 },
  row: { flexDirection: 'row', alignItems: 'center' },
});
