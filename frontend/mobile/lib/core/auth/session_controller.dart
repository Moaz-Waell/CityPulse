import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'session_controller.g.dart';

/// Stub session (P0-05). P1-05 replaces the body with secure-storage + JWT
/// claims; the public shape (`SessionState`) stays the same for the guard.
@Riverpod(keepAlive: true)
class SessionController extends _$SessionController {
  @override
  SessionState build() => const SessionState.signedOut();

  /// Dev-only helper used by the stub login screen.
  // ignore: use_setters_to_change_properties, Riverpod notifier actions are methods by convention.
  void setStub(SessionState session) => state = session;

  void signOut() => state = const SessionState.signedOut();
}
