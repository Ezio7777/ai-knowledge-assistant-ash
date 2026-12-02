import React, { useEffect, useRef } from 'react';
import { Animated } from 'react-native';

// Wrapper: fades in and slides up a little when it first appears.
export default function FadeIn({ delay = 0, duration = 300, distance = 12, style, children }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    Animated.timing(v, { toValue: 1, duration, delay, useNativeDriver: true }).start();
  }, []); // run once on mount
  return (
    <Animated.View
      style={[style, {
        opacity: v,
        transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [distance, 0] }) }],
      }]}
    >
      {children}
    </Animated.View>
  );
}
