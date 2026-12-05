/// Why sign-in failed, in the terms the login screen shows.
enum LoginFailureKind {
  /// The phone field is not an Egyptian mobile number (checked before sending).
  invalidPhone,

  /// The password field is empty (checked before sending).
  missingPassword,

  /// 401 `INVALID_CREDENTIALS` (unknown phone, wrong password, or a disabled
  /// account with a wrong password: the server reveals nothing more).
  invalidCredentials,

  /// 403 `ACCOUNT_DISABLED` (only after a correct password).
  accountDisabled,

  /// No response from the server.
  offline,

  /// Anything else (429, 5xx, …): the screen shows the mapped problem text.
  unexpected,
}

/// Sign-in error. [cause] is the original error (a `Problem` for server
/// answers) for the [LoginFailureKind.unexpected] case.
final class LoginFailure implements Exception {
  const new(this.kind, {this.cause, this.retryable = false});

  final LoginFailureKind kind;
  final Object? cause;
  final bool retryable;

  @override
  String toString() => 'LoginFailure(${kind.name})';
}
