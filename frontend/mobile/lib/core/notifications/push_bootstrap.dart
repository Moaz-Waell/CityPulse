import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:firebase_core/firebase_core.dart';

/// Initialises Firebase only when the build was configured with
/// `android/app/google-services.json` (P0-05 R8). Without it the native
/// default app is missing, `initializeApp` throws, and push stays off.
///
/// Returns `true` when push is available.
Future<bool> initPush({Future<FirebaseApp> Function()? initializeApp}) async {
  try {
    await (initializeApp ?? Firebase.initializeApp)();
    AppLog.info('push enabled');
    return true;
  } on Exception catch (_) {
    _logPushDisabledOnce();
    return false;
  }
}

bool _pushDisabledLogged = false;

void _logPushDisabledOnce() {
  if (_pushDisabledLogged) return;
  _pushDisabledLogged = true;
  AppLog.info('push disabled (google-services.json not configured)');
}
