import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:firebase_core/firebase_core.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'push_bootstrap.g.dart';

/// Initialises Firebase only when the build was configured with
/// `android/app/google-services.json` (P0-05 R8). Without it the native
/// default app is missing, `initializeApp` throws, and push stays off.
///
/// Returns `true` when push is available; the result is also kept for
/// [pushAvailableProvider].
Future<bool> initPush({Future<FirebaseApp> Function()? initializeApp}) async {
  try {
    await (initializeApp ?? Firebase.initializeApp)();
    AppLog.info('push enabled');
    _pushAvailable = true;
    return true;
  } on Exception catch (_) {
    _logPushDisabledOnce();
    _pushAvailable = false;
    return false;
  }
}

bool _pushAvailable = false;

/// Whether [initPush] found Firebase. `false` → no FCM token, no device
/// registration calls (P2-05 R7). Tests override this provider.
@Riverpod(keepAlive: true)
bool pushAvailable(Ref ref) => _pushAvailable;

bool _pushDisabledLogged = false;

void _logPushDisabledOnce() {
  if (_pushDisabledLogged) return;
  _pushDisabledLogged = true;
  AppLog.info('push disabled (google-services.json not configured)');
}
