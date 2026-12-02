import React, { useEffect, useRef, useState } from 'react';
import {
  Animated, FlatList, Keyboard, Platform,
  StyleSheet, Text, TextInput, TouchableOpacity, View,
} from 'react-native';
import { sendChat } from '../api';
import FadeIn from '../components/FadeIn';
import PressableScale from '../components/PressableScale';
import TypingDots from '../components/TypingDots';
import { BOTTOM_PAD, C, shadow } from '../theme';

// One-tap demo prompts
const SUGGESTIONS = [
  { icon: '📖', text: "What is our company's annual leave policy?" },
  { icon: '✅', text: 'Create a task to review the annual leave policy tomorrow.' },
  { icon: '🕒', text: 'What is the current date and time?' },
];

// JSON for display; very long results are cut so the card stays small
const pretty = (v) => {
  const t = JSON.stringify(v, null, 2) || '';
  return t.length > 1500 ? t.slice(0, 1500) + '\n…' : t;
};

const TOOL_ICON = { search_documents: '🔍', create_task: '✅', get_current_datetime: '🕒' };

// Collapsible card listing every tool call: name, args, result
function StepsCard({ steps }) {
  const [open, setOpen] = useState(false);
  const rot = useRef(new Animated.Value(0)).current; // chevron rotation 0 -> 1

  function toggle() {
    Animated.timing(rot, { toValue: open ? 0 : 1, duration: 200, useNativeDriver: true }).start();
    setOpen(!open);
  }

  if (!steps || steps.length === 0) return null;
  return (
    <View style={styles.stepsCard}>
      <TouchableOpacity onPress={toggle} style={styles.stepsHead} activeOpacity={0.6}>
        <Animated.Text
          style={[styles.chevron, { transform: [{ rotate: rot.interpolate({ inputRange: [0, 1], outputRange: ['0deg', '90deg'] }) }] }]}
        >▶</Animated.Text>
        <Text style={styles.stepsHeader}>Agent steps / Tool execution ({steps.length})</Text>
      </TouchableOpacity>
      {open && (
        <FadeIn distance={6} duration={200}>
          {steps.map((s, i) => (
            <View key={i} style={styles.step}>
              <Text style={styles.stepTool}>{TOOL_ICON[s.tool] || '🛠'} {i + 1}. {s.tool}</Text>
              <Text style={styles.stepLabel}>args</Text>
              <Text style={styles.mono}>{pretty(s.args)}</Text>
              <Text style={styles.stepLabel}>result</Text>
              <Text style={styles.mono}>{pretty(s.result)}</Text>
            </View>
          ))}
        </FadeIn>
      )}
    </View>
  );
}

export default function ChatScreen({ docs }) {
  const [messages, setMessages] = useState([]); // {role, text, sources, steps, error}
  const [input, setInput] = useState('');
  const [loading, setLoading] = useState(false);
  const [kb, setKb] = useState(false); // keyboard visible?
  const busy = useRef(false); // sync guard against double taps
  const listRef = useRef(null);

  // Extra space under the input only while the keyboard is closed (iPhone home indicator)
  useEffect(() => {
    const show = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillShow' : 'keyboardDidShow', () => setKb(true));
    const hide = Keyboard.addListener(Platform.OS === 'ios' ? 'keyboardWillHide' : 'keyboardDidHide', () => setKb(false));
    return () => { show.remove(); hide.remove(); };
  }, []);

  useEffect(() => {
    const t = setTimeout(() => listRef.current?.scrollToEnd({ animated: true }), 120);
    return () => clearTimeout(t);
  }, [messages.length, loading]);

  async function send(text) {
    const msg = (text ?? input).trim();
    if (!msg || busy.current) return;
    busy.current = true;
    setInput('');
    setMessages((m) => [...m, { role: 'user', text: msg }]);
    setLoading(true);
    try {
      const data = await sendChat(msg);
      setMessages((m) => [...m, { role: 'ai', text: data.answer, sources: data.sources, steps: data.steps }]);
    } catch (e) {
      setMessages((m) => [...m, { role: 'ai', text: e.message, error: true }]);
    } finally {
      busy.current = false;
      setLoading(false);
    }
  }

  function renderItem({ item }) {
    const isUser = item.role === 'user';
    return (
      <FadeIn style={[styles.bubble, isUser ? styles.user : styles.ai, item.error && styles.error]} distance={10}>
        <Text style={isUser ? styles.userText : item.error ? styles.errorText : styles.aiText}>{item.text}</Text>
        {item.sources && item.sources.length > 0 && (
          <View style={styles.chips}>
            {item.sources.map((s, i) => (
              <FadeIn key={i} delay={200 + i * 80} distance={4} style={styles.chip}>
                <Text style={styles.chipText}>📄 {s.file} p.{s.page}</Text>
              </FadeIn>
            ))}
          </View>
        )}
        <StepsCard steps={item.steps} />
      </FadeIn>
    );
  }

  const names = docs.map((d) => d.name).join(', ');
  return (
    <View style={{ flex: 1 }}>
      <View style={styles.docBar}>
        <Text style={styles.docBarText} numberOfLines={1}>📄 {names}</Text>
        {messages.length > 0 && (
          <TouchableOpacity onPress={() => setMessages([])} disabled={loading}>
            <Text style={styles.clear}>Clear</Text>
          </TouchableOpacity>
        )}
      </View>
      <FlatList
        ref={listRef}
        data={messages}
        keyExtractor={(_, i) => String(i)}
        renderItem={renderItem}
        contentContainerStyle={{ padding: 14, paddingBottom: 24, flexGrow: 1 }}
        keyboardShouldPersistTaps="handled"
        keyboardDismissMode={Platform.OS === 'ios' ? 'interactive' : 'on-drag'}
        ListEmptyComponent={
          <View>
            <FadeIn><Text style={styles.hint}>Ready. Try one of these:</Text></FadeIn>
            {SUGGESTIONS.map((s, i) => (
              <FadeIn key={s.text} delay={120 + i * 100}>
                <PressableScale style={styles.suggestion} onPress={() => send(s.text)}>
                  <Text style={styles.suggestionIcon}>{s.icon}</Text>
                  <Text style={styles.suggestionText}>{s.text}</Text>
                </PressableScale>
              </FadeIn>
            ))}
          </View>
        }
        ListFooterComponent={loading ? (
          <FadeIn distance={6} style={[styles.bubble, styles.ai]}><TypingDots /></FadeIn>
        ) : null}
      />
      <View style={[styles.inputRow, { paddingBottom: kb ? 8 : BOTTOM_PAD }]}>
        <TextInput
          style={styles.input} value={input} onChangeText={setInput}
          placeholder="Ask a question or request a task…" placeholderTextColor="#94a3b8"
          onSubmitEditing={() => send()} editable={!loading} returnKeyType="send"
        />
        <PressableScale style={[styles.sendBtn, (loading || !input.trim()) && { opacity: 0.45 }]} onPress={() => send()} disabled={loading}>
          <Text style={styles.sendText}>Send</Text>
        </PressableScale>
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  docBar: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingHorizontal: 16, paddingVertical: 8 },
  docBarText: { flex: 1, color: C.muted, fontSize: 12, marginRight: 10 },
  clear: { color: C.primary, fontWeight: '600', fontSize: 13 },
  bubble: { padding: 13, borderRadius: 18, marginBottom: 10, maxWidth: '92%' },
  user: { alignSelf: 'flex-end', backgroundColor: C.primary, borderBottomRightRadius: 6 },
  ai: { alignSelf: 'flex-start', backgroundColor: C.card, borderWidth: 1, borderColor: C.border, borderBottomLeftRadius: 6, ...shadow },
  error: { backgroundColor: C.dangerSoft, borderColor: '#fecaca' },
  userText: { color: '#fff', fontSize: 15, lineHeight: 21 },
  aiText: { color: C.text, fontSize: 15, lineHeight: 21 },
  errorText: { color: '#991b1b', fontSize: 14, lineHeight: 20 },
  chips: { flexDirection: 'row', flexWrap: 'wrap', marginTop: 8 },
  chip: { backgroundColor: C.primarySoft, borderRadius: 12, paddingHorizontal: 10, paddingVertical: 5, marginRight: 6, marginTop: 4 },
  chipText: { color: C.primary, fontSize: 12, fontWeight: '600' },
  stepsCard: { marginTop: 10, borderWidth: 1, borderColor: C.border, borderRadius: 10, padding: 9, backgroundColor: C.bg },
  stepsHead: { flexDirection: 'row', alignItems: 'center' },
  chevron: { fontSize: 10, color: C.muted, marginRight: 6 },
  stepsHeader: { fontWeight: '600', fontSize: 13, flexShrink: 1, color: C.text },
  step: { marginTop: 8 },
  stepTool: { fontWeight: '700', color: C.primary },
  stepLabel: { fontSize: 11, color: C.muted, marginTop: 4 },
  mono: { fontFamily: Platform.OS === 'ios' ? 'Menlo' : 'monospace', fontSize: 11, color: C.text },
  hint: { color: C.muted, marginBottom: 10 },
  suggestion: { flexDirection: 'row', alignItems: 'center', backgroundColor: C.card, borderWidth: 1, borderColor: C.border, borderRadius: 14, padding: 13, marginBottom: 10, ...shadow },
  suggestionIcon: { fontSize: 20, marginRight: 10 },
  suggestionText: { flex: 1, color: C.text, fontSize: 14, lineHeight: 20 },
  inputRow: { flexDirection: 'row', alignItems: 'center', paddingHorizontal: 12, paddingTop: 8, borderTopWidth: 1, borderColor: C.border, backgroundColor: '#fff' },
  input: { flex: 1, backgroundColor: C.bg, borderWidth: 1, borderColor: C.border, borderRadius: 22, paddingHorizontal: 16, paddingVertical: 10, fontSize: 15, color: C.text },
  sendBtn: { backgroundColor: C.primary, borderRadius: 22, paddingHorizontal: 18, paddingVertical: 11, marginLeft: 8 },
  sendText: { color: '#fff', fontWeight: '700' },
});
