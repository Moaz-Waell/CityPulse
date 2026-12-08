import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';

/// Emergency REST calls of the citizen app (SAD Table 4.5, §19.4–§19.5).
/// Every failure is thrown as a `Problem`.
abstract interface class SosRepository {
  /// `POST /api/emergency/sos` with `Idempotency-Key`. `201` and the `200`
  /// re-attach have the same shape.
  Future<SosReceipt> send(SosRequest request, {required String idempotencyKey});

  /// `GET /api/emergency/mine/active`: `null` on `204`.
  Future<ActiveAlert?> mineActive();

  /// `POST /api/emergency/{id}/cancel`.
  Future<AlertView> cancel(String emergencyId);

  /// `POST /api/emergency/{id}/audio-url`.
  Future<AudioUploadTicket> audioUploadUrl(String emergencyId);

  /// `POST /api/emergency/{id}/audio {key}` → `204`.
  Future<void> attachAudio(String emergencyId, String key);
}

/// GPS fixes for the SOS send (R2). Implementations never show a permission
/// dialog and never throw: "no fix" is `null`.
abstract interface class SosFixSource {
  /// The platform's cached fix (any age), or `null`.
  Future<GeoPoint?> lastKnown();

  /// A fresh fix within [cap], or `null`.
  Future<GeoPoint?> fresh(Duration cap);

  /// Listens to GPS while the SOS screen is open, so [lastKnown] has a recent
  /// fix when the citizen holds the button (the platform cache can be hours
  /// old and far away). Returns the function that stops listening.
  void Function() warmUp();
}

/// The 10 s voice note recorder (`record`, AAC `.m4a`).
abstract interface class VoiceRecorder {
  /// Asks for `RECORD_AUDIO` if needed; `false` when refused.
  Future<bool> ensurePermission();

  Future<void> start();

  /// Stops and returns the clip, or `null` when nothing was recorded.
  Future<Uint8List?> stop();

  /// Stops and throws the clip away.
  Future<void> cancel();
}

/// The presigned `PUT` of the clip (no `Authorization`, exactly [AudioUploadTicket.headers]).
abstract interface class VoiceUploader {
  /// Throws [VoiceUploadFailed].
  Future<void> put(AudioUploadTicket ticket, Uint8List bytes);
}

class VoiceUploadFailed implements Exception {
  const new({this.expired = false});

  /// Storage answered 403: ask for a new URL.
  final bool expired;

  @override
  String toString() => 'VoiceUploadFailed(expired: $expired)';
}
