import 'package:citypulse_mobile/core/notifications/push_bootstrap.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mocktail/mocktail.dart';

class _MockFirebaseApp extends Mock implements FirebaseApp;

void main() {
  test('without google-services.json Firebase init fails → push disabled, no crash', () async {
    final enabled = await initPush(
      initializeApp: () async => throw PlatformException(code: 'not-initialized', message: 'No Firebase App'),
    );
    expect(enabled, isFalse);
  });

  test('a FirebaseException is also handled', () async {
    final enabled = await initPush(
      initializeApp: () async => throw FirebaseException(plugin: 'core', code: 'no-app'),
    );
    expect(enabled, isFalse);
  });

  test('with Firebase configured → push enabled', () async {
    final enabled = await initPush(initializeApp: () async => _MockFirebaseApp());
    expect(enabled, isTrue);
  });
}
