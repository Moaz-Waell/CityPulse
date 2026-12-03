import 'dart:developer' as developer;

import 'package:flutter/foundation.dart';

/// Minimal app logger. Never pass PII here (phone numbers, tokens, OTP codes,
/// national IDs, presigned URLs, SDP/ICE payloads) — CLAUDE.md §1 rule 5.
///
/// Writes to `dart:developer` (DevTools) and to the console / logcat via
/// `debugPrint` (tag `[CityPulse]`), so the line is visible in `flutter run`.
abstract final class AppLog {
  static void info(String message) {
    developer.log(message, name: 'CityPulse');
    debugPrint('[CityPulse] $message');
  }

  static void warn(String message, [Object? error]) {
    developer.log(message, name: 'CityPulse', level: 900, error: error);
    debugPrint('[CityPulse] WARN $message');
  }
}
