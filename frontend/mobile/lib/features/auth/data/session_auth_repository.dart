import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/auth/domain/auth_repository.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'session_auth_repository.g.dart';

/// [AuthRepository] over [SessionController.login] (`POST /api/identity/auth/login`
/// on the interceptor-free Dio). Maps problem codes to [LoginFailure].
class SessionAuthRepository implements AuthRepository {
  new(this._session);

  final SessionController _session;

  @override
  Future<void> signIn({required PhoneNumber phone, required String password}) async {
    try {
      await _session.login(phone.e164, password);
    } on Problem catch (p) {
      throw mapLoginProblem(p);
    }
  }
}

/// P1-03 contract: 401 `INVALID_CREDENTIALS` (also a disabled account with a
/// wrong password), 403 `ACCOUNT_DISABLED` (correct password only),
/// 422 `VALIDATION_FAILED` (phone the server could not normalise).
LoginFailure mapLoginProblem(Problem p) => switch (p.code) {
  ProblemCodes.invalidCredentials => LoginFailure(LoginFailureKind.invalidCredentials, cause: p),
  ProblemCodes.accountDisabled => LoginFailure(LoginFailureKind.accountDisabled, cause: p),
  ProblemCodes.networkUnavailable => LoginFailure(LoginFailureKind.offline, cause: p, retryable: true),
  ProblemCodes.validationFailed when p.errors.any((e) => e.field.contains('phone')) => LoginFailure(
    LoginFailureKind.invalidPhone,
    cause: p,
  ),
  _ => LoginFailure(LoginFailureKind.unexpected, cause: p, retryable: p.retryable),
};

@riverpod
AuthRepository authRepository(Ref ref) => SessionAuthRepository(ref.watch(sessionControllerProvider.notifier));
