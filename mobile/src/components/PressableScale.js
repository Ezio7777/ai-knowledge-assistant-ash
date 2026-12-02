import React, { useRef } from 'react';
import { Animated, Pressable } from 'react-native';

// Button that shrinks slightly while pressed (spring back on release).
export default function PressableScale({ onPress, disabled, style, scaleTo = 0.96, children }) {
  const s = useRef(new Animated.Value(1)).current;
  const to = (value) =>
    Animated.spring(s, { toValue: value, useNativeDriver: true, speed: 40, bounciness: 0 }).start();
  return (
    <Pressable onPress={onPress} disabled={disabled} onPressIn={() => to(scaleTo)} onPressOut={() => to(1)}>
      <Animated.View style={[style, { transform: [{ scale: s }] }]}>{children}</Animated.View>
    </Pressable>
  );
}
