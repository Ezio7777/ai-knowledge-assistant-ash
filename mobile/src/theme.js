import { Platform, StatusBar } from 'react-native';

export const C = {
  bg: '#f8fafc', card: '#ffffff', border: '#e2e8f0',
  text: '#0f172a', muted: '#64748b',
  primary: '#4f46e5', primarySoft: '#eef2ff',
  danger: '#dc2626', dangerSoft: '#fef2f2',
  success: '#15803d', successSoft: '#f0fdf4',
  warn: '#d97706',
};

export const shadow = {
  shadowColor: '#0f172a', shadowOpacity: 0.07, shadowRadius: 10,
  shadowOffset: { width: 0, height: 4 }, elevation: 2,
};

// Space for the notch / dynamic island (iOS) and status bar (Android)
export const TOP_PAD = Platform.OS === 'ios' ? 56 : (StatusBar.currentHeight || 24);
// Space for the iPhone home indicator
export const BOTTOM_PAD = Platform.OS === 'ios' ? 30 : 12;
