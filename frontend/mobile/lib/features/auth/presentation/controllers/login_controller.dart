import 'package:citypulse_mobile/features/auth/data/session_auth_repository.dart';
import 'package:citypulse_mobile/features/auth/domain/auth_repository.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'login_controller.g.dart';

/// Login form state: `AsyncData(null)` idle, `AsyncLoading` while signing in,
/// `AsyncError(LoginFailure)` after a failure. On success the session changes
/// and the router redirects; this controller stays idle.
@riverpod
class LoginController extends _$LoginController {
  @override
  AsyncValue<void> build() => const AsyncData(null);

  Future<void> submit({required String phone, required String password}) async {
    if (state.isLoading) return;
    final repository = ref.read(authRepositoryProvider);
    state = const AsyncLoading();
    try {
      final parsed = validateCredentials(phone: phone, password: password);
      await repository.signIn(phone: parsed, password: password);
      if (ref.mounted) state = const AsyncData(null);
    } on LoginFailure catch (f, st) {
      if (ref.mounted) state = AsyncError(f, st);
    } on Object catch (e, st) {
      if (ref.mounted) state = AsyncError(LoginFailure(LoginFailureKind.unexpected, cause: e), st);
    }
  }
}
