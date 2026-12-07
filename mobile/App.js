import React, { useEffect, useRef, useState } from 'react';
import { Animated, KeyboardAvoidingView, Platform, StyleSheet, Text, TouchableOpacity, View } from 'react-native';
import { StatusBar } from 'expo-status-bar';
import ChatScreen from './src/screens/ChatScreen';
import DocumentsScreen from './src/screens/DocumentsScreen';
import { ConnectingCard, ConnectionErrorCard, UploadGate } from './src/components/StateCards';
import useBackend from './src/useBackend';
import { C, TOP_PAD, shadow } from './src/theme';

// Simple 2-tab switch, no navigation library.
// Both tabs stay mounted (hidden with display:none) so the chat isn't lost when switching.
export default function App() {
  const b = useBackend();
  const [tab, setTab] = useState('chat');
  const [segW, setSegW] = useState(0);
  const slide = useRef(new Animated.Value(0)).current; // 0 = Chat, 1 = Documents
  const fade = useRef(new Animated.Value(1)).current;
  const first = useRef(true);

  useEffect(() => {
    Animated.spring(slide, { toValue: tab === 'chat' ? 0 : 1, useNativeDriver: true, speed: 14, bounciness: 6 }).start();
    if (first.current) { first.current = false; return; }
    fade.setValue(0);
    Animated.timing(fade, { toValue: 1, duration: 250, useNativeDriver: true }).start();
    if (tab === 'documents') b.refresh(); // pick up tasks created in Chat
  }, [tab]);

  const pillW = Math.max((segW - 8) / 2, 0);
  const count = b.docs ? b.docs.length : 0;
  const status = b.online === false ? { color: '#ef4444', text: 'Offline: cannot reach the server' }
    : b.docs !== null && !b.error ? { color: '#22c55e', text: 'Connected' }
    : b.loading ? { color: '#f59e0b', text: 'Connecting…' }
    : { color: '#ef4444', text: 'Offline' };

  // Until the first successful load we can't know if documents exist
  const blocked = b.docs === null
    ? (b.loading ? <ConnectingCard /> : <ConnectionErrorCard error={b.error} onRetry={b.retry} />)
    : null;

  const chatBody = blocked || (count === 0
    ? <UploadGate onUpload={b.upload} uploading={b.uploading} notice={b.notice} />
    : <ChatScreen docs={b.docs} />);

  return (
    <KeyboardAvoidingView style={styles.container} behavior={Platform.OS === 'ios' ? 'padding' : undefined}>
      <StatusBar style="dark" />
      <View style={styles.header}>
        <Text style={styles.title}>Knowledge Assistant</Text>
        <View style={styles.statusRow}>
          <View style={[styles.dot, { backgroundColor: status.color }]} />
          <Text style={styles.status}>{status.text}</Text>
        </View>
      </View>

      <View style={styles.seg} onLayout={(e) => setSegW(e.nativeEvent.layout.width)}>
        <Animated.View
          style={[styles.pill, {
            width: pillW,
            transform: [{ translateX: slide.interpolate({ inputRange: [0, 1], outputRange: [0, pillW] }) }],
          }]}
        />
        <TouchableOpacity style={styles.tab} onPress={() => setTab('chat')} activeOpacity={0.7}>
          <Text style={[styles.tabText, tab === 'chat' && styles.tabTextActive]}>💬  Chat</Text>
        </TouchableOpacity>
        <TouchableOpacity style={styles.tab} onPress={() => setTab('documents')} activeOpacity={0.7}>
          <Text style={[styles.tabText, tab === 'documents' && styles.tabTextActive]}>
            📁  Documents{count ? ` · ${count}` : ''}
          </Text>
        </TouchableOpacity>
      </View>

      <Animated.View
        style={{
          flex: 1, opacity: fade,
          transform: [{ translateY: fade.interpolate({ inputRange: [0, 1], outputRange: [8, 0] }) }],
        }}
      >
        <View style={[styles.screen, tab !== 'chat' && styles.hidden]}>{chatBody}</View>
        <View style={[styles.screen, tab !== 'documents' && styles.hidden]}>
          {blocked || <DocumentsScreen b={b} />}
        </View>
      </Animated.View>
    </KeyboardAvoidingView>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: C.bg, paddingTop: TOP_PAD },
  // right padding keeps clear of Expo Go's floating tools button
  header: { paddingHorizontal: 18, paddingRight: 80, paddingBottom: 12 },
  title: { fontSize: 22, fontWeight: '800', color: C.text },
  statusRow: { flexDirection: 'row', alignItems: 'center', marginTop: 2 },
  dot: { width: 8, height: 8, borderRadius: 4, marginRight: 6 },
  status: { color: C.muted, fontSize: 12 },
  seg: { flexDirection: 'row', backgroundColor: '#e2e8f0', borderRadius: 14, padding: 4, marginHorizontal: 16, marginBottom: 8 },
  pill: { position: 'absolute', top: 4, left: 4, bottom: 4, backgroundColor: '#fff', borderRadius: 10, ...shadow },
  tab: { flex: 1, paddingVertical: 10, alignItems: 'center' },
  tabText: { color: C.muted, fontWeight: '600' },
  tabTextActive: { color: C.primary },
  screen: { flex: 1 },
  hidden: { display: 'none' },
});
