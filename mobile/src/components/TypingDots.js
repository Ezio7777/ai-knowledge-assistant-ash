import React, { useEffect, useRef } from 'react';
import { Animated, StyleSheet, View } from 'react-native';

// One dot: waits `delay`, fades/hops up, comes back down, loops forever.
function Dot({ delay }) {
  const v = useRef(new Animated.Value(0)).current;
  useEffect(() => {
    const loop = Animated.loop(Animated.sequence([
      Animated.delay(delay),
      Animated.timing(v, { toValue: 1, duration: 300, useNativeDriver: true }),
      Animated.timing(v, { toValue: 0, duration: 300, useNativeDriver: true }),
      Animated.delay(450 - delay), // keeps all dots on the same 1.05s cycle
    ]));
    loop.start();
    return () => loop.stop();
  }, []);
  return (
    <Animated.View
      style={[styles.dot, {
        opacity: v.interpolate({ inputRange: [0, 1], outputRange: [0.3, 1] }),
        transform: [{ translateY: v.interpolate({ inputRange: [0, 1], outputRange: [0, -5] }) }],
      }]}
    />
  );
}

export default function TypingDots() {
  return (
    <View style={styles.wrap}>
      <Dot delay={0} /><Dot delay={150} /><Dot delay={300} />
    </View>
  );
}

const styles = StyleSheet.create({
  wrap: { flexDirection: 'row', alignItems: 'center', paddingVertical: 6, paddingHorizontal: 4 },
  dot: { width: 8, height: 8, borderRadius: 4, backgroundColor: '#6b7280', marginHorizontal: 3 },
});
