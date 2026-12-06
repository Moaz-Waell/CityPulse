import 'package:citypulse_mobile/features/auth/domain/digits.dart';
import 'package:citypulse_mobile/features/auth/domain/login_failure.dart';
import 'package:citypulse_mobile/features/auth/domain/phone_number.dart';

/// Sign-in port (implemented in `data/`).
abstract interface class AuthRepository {
  /// Signs in and starts the session. Throws [LoginFailure].
  Future<void> signIn({required PhoneNumber phone, required String password});
}

/// Validates the form before any request: returns the parsed number, or
/// throws [LoginFailure] (`invalidPhone`, `missingPassword`).
PhoneNumber validateCredentials({required String phone, required String password}) {
  // Arabic-Indic / Persian digits → ASCII first: the server accepts ASCII only (P1-06).
  final parsed = PhoneNumber.tryParse(toAsciiDigits(phone));
  if (parsed == null) throw const LoginFailure(LoginFailureKind.invalidPhone);
  if (password.isEmpty) throw const LoginFailure(LoginFailureKind.missingPassword);
  return parsed;
}
