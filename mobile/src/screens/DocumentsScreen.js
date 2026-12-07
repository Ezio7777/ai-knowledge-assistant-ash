import React from 'react';
import { ActivityIndicator, Alert, RefreshControl, ScrollView, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import FadeIn from '../components/FadeIn';
import PressableScale from '../components/PressableScale';
import { C, shadow } from '../theme';

function Banner({ notice, onClose }) {
  if (!notice) return null;
  const ok = notice.type === 'ok';
  return (
    <FadeIn key={notice.text} distance={6} style={[styles.banner, ok ? styles.bannerOk : styles.bannerErr]}>
      <Text style={[styles.bannerText, { color: ok ? C.success : '#991b1b' }]}>{ok ? '✓ ' : '⚠ '}{notice.text}</Text>
      {onClose && <TouchableOpacity onPress={onClose} hitSlop={10}><Text style={styles.bannerX}>✕</Text></TouchableOpacity>}
    </FadeIn>
  );
}

function SectionHeader({ title, count, action, onAction }) {
  return (
    <View style={styles.sectionHead}>
      <Text style={styles.sectionTitle}>{title}</Text>
      <View style={styles.badge}><Text style={styles.badgeText}>{count}</Text></View>
      <View style={{ flex: 1 }} />
      {action && <TouchableOpacity onPress={onAction} hitSlop={10}><Text style={styles.link}>{action}</Text></TouchableOpacity>}
    </View>
  );
}

function Empty({ icon, text }) {
  return (
    <View style={styles.empty}>
      <Text style={{ fontSize: 26 }}>{icon}</Text>
      <Text style={styles.emptyText}>{text}</Text>
    </View>
  );
}

export default function DocumentsScreen({ b }) {
  const { docs, tasks, error, refreshing, uploading, notice } = b;

  function confirmDelete(name) {
    Alert.alert('Delete document', `Delete ${name}? Its indexed content will be removed.`, [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => b.removeDoc(name) },
    ]);
  }

  function confirmDeleteTask(t) {
    Alert.alert('Delete task', `Delete "${t.title}"?`, [
      { text: 'Cancel', style: 'cancel' },
      { text: 'Delete', style: 'destructive', onPress: () => b.removeTask(t.id) },
    ]);
  }

  return (
    <ScrollView
      contentContainerStyle={{ padding: 16, paddingBottom: 48 }}
      refreshControl={<RefreshControl refreshing={refreshing} onRefresh={() => b.refresh(true)} tintColor={C.primary} />}
    >
      <Banner notice={notice} onClose={b.clearNotice} />
      {!!error && <Banner notice={{ type: 'error', text: `Refresh failed: ${error.message}` }} />}

      <PressableScale style={[styles.upload, uploading && { opacity: 0.7 }]} onPress={b.upload} disabled={uploading}>
        {uploading
          ? <View style={styles.row}><ActivityIndicator color="#fff" /><Text style={[styles.uploadText, { marginLeft: 10 }]}>Indexing…</Text></View>
          : <Text style={styles.uploadText}>＋  Upload PDF or TXT</Text>}
      </PressableScale>
      {uploading && <Text style={styles.note}>Reading, chunking and embedding. This can take 10–30 seconds.</Text>}

      <SectionHeader title="Documents" count={docs.length} />
      {docs.length === 0 && <Empty icon="📂" text="No documents yet. Upload one to start chatting." />}
      {docs.map((d, i) => {
        const pdf = d.name.toLowerCase().endsWith('.pdf');
        return (
          <FadeIn key={d.name} delay={Math.min(i, 8) * 60} distance={8} style={styles.card}>
            <View style={[styles.fileIcon, { backgroundColor: pdf ? '#fee2e2' : '#e0e7ff' }]}>
              <Text style={[styles.fileIconText, { color: pdf ? '#b91c1c' : '#4338ca' }]}>{pdf ? 'PDF' : 'TXT'}</Text>
            </View>
            <View style={{ flex: 1 }}>
              <Text style={styles.name} numberOfLines={1}>{d.name}</Text>
              <Text style={styles.sub}>{d.chunks} chunks indexed</Text>
            </View>
            <TouchableOpacity onPress={() => confirmDelete(d.name)} style={styles.delBtn} activeOpacity={0.6}>
              <Text style={styles.delText}>Delete</Text>
            </TouchableOpacity>
          </FadeIn>
        );
      })}

      <SectionHeader title="Tasks" count={tasks.length} action="↻ Refresh" onAction={() => b.refresh(true)} />
      {tasks.length === 0 && <Empty icon="🗒️" text={'No tasks yet. In Chat, try "Create a task to review the leave policy tomorrow."'} />}
      {tasks.map((t, i) => (
        <FadeIn key={t.id} delay={Math.min(i, 8) * 60} distance={8} style={styles.card}>
          <View style={styles.check} />
          <View style={{ flex: 1 }}>
            <Text style={styles.name}>{t.title}</Text>
            <View style={styles.metaRow}>
              <View style={[styles.pillTag, t.due_date ? styles.pillDue : styles.pillNone]}>
                <Text style={[styles.pillText, { color: t.due_date ? C.primary : C.muted }]}>
                  📅 {t.due_date || 'No due date'}
                </Text>
              </View>
              <Text style={styles.sub}>  #{t.id} · created {String(t.created_at).replace('T', ' ').slice(0, 16)}</Text>
            </View>
          </View>
          <TouchableOpacity onPress={() => confirmDeleteTask(t)} style={styles.delBtn} activeOpacity={0.6}>
            <Text style={styles.delText}>Delete</Text>
          </TouchableOpacity>
        </FadeIn>
      ))}
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  row: { flexDirection: 'row', alignItems: 'center' },
  upload: { backgroundColor: C.primary, borderRadius: 14, paddingVertical: 15, alignItems: 'center', ...shadow },
  uploadText: { color: '#fff', fontWeight: '700', fontSize: 15 },
  note: { color: C.muted, fontSize: 12, textAlign: 'center', marginTop: 8 },
  sectionHead: { flexDirection: 'row', alignItems: 'center', marginTop: 26, marginBottom: 10 },
  sectionTitle: { fontSize: 18, fontWeight: '800', color: C.text },
  badge: { backgroundColor: C.primarySoft, borderRadius: 10, paddingHorizontal: 8, paddingVertical: 2, marginLeft: 8 },
  badgeText: { color: C.primary, fontWeight: '700', fontSize: 12 },
  link: { color: C.primary, fontWeight: '600' },
  card: { flexDirection: 'row', alignItems: 'center', backgroundColor: C.card, borderRadius: 16, padding: 13, marginBottom: 10, borderWidth: 1, borderColor: C.border, ...shadow },
  fileIcon: { width: 44, height: 44, borderRadius: 12, alignItems: 'center', justifyContent: 'center', marginRight: 12 },
  fileIconText: { fontWeight: '800', fontSize: 12 },
  name: { fontWeight: '700', color: C.text, fontSize: 15 },
  sub: { color: C.muted, fontSize: 12, marginTop: 3 },
  delBtn: { backgroundColor: C.dangerSoft, borderRadius: 10, paddingHorizontal: 12, paddingVertical: 7, marginLeft: 8 },
  delText: { color: C.danger, fontWeight: '700', fontSize: 13 },
  check: { width: 22, height: 22, borderRadius: 11, borderWidth: 2, borderColor: C.primary, marginRight: 12 },
  metaRow: { flexDirection: 'row', alignItems: 'center', flexWrap: 'wrap', marginTop: 6 },
  pillTag: { borderRadius: 10, paddingHorizontal: 8, paddingVertical: 3 },
  pillDue: { backgroundColor: C.primarySoft },
  pillNone: { backgroundColor: '#f1f5f9' },
  pillText: { fontSize: 12, fontWeight: '600' },
  empty: { alignItems: 'center', backgroundColor: C.card, borderRadius: 16, borderWidth: 1, borderStyle: 'dashed', borderColor: '#cbd5e1', padding: 22 },
  emptyText: { color: C.muted, textAlign: 'center', marginTop: 8, lineHeight: 19 },
  banner: { flexDirection: 'row', alignItems: 'center', borderRadius: 12, padding: 12, marginBottom: 12 },
  bannerOk: { backgroundColor: C.successSoft },
  bannerErr: { backgroundColor: C.dangerSoft },
  bannerText: { flex: 1, fontSize: 13, lineHeight: 18 },
  bannerX: { color: C.muted, marginLeft: 10, fontSize: 14 },
});
