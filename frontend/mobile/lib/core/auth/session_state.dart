import 'package:meta/meta.dart';

/// JWT `role` claim values (SAD Table 3.13 / CLAUDE.md §5).
enum UserRole {
  citizen('CITIZEN'),
  dispatcher('DISPATCHER'),
  worker('WORKER'),
  manager('MANAGER');

  new(this.wire);

  /// Value as it appears in the JWT / API.
  final String wire;
}

/// JWT `kyc_status` claim values (SAD Table 4.3, `GET /kyc/status`).
enum KycStatus {
  unverified('UNVERIFIED'),
  pending('PENDING'),
  verified('VERIFIED'),
  rejected('REJECTED');

  new(this.wire);

  final String wire;
}

/// Stub session used by the routing guard until P1-05 adds real sign-in.
///
/// Only the fields the guard needs: logged in, role, kyc status.
@immutable
class SessionState {
  const new({required this.loggedIn, this.role, this.kycStatus});

  const new signedOut() : this(loggedIn: false);

  const new signedIn({required UserRole role, KycStatus kycStatus = KycStatus.unverified})
    : this(loggedIn: true, role: role, kycStatus: kycStatus);

  final bool loggedIn;
  final UserRole? role;
  final KycStatus? kycStatus;

  @override
  bool operator ==(Object other) =>
      other is SessionState && other.loggedIn == loggedIn && other.role == role && other.kycStatus == kycStatus;

  @override
  int get hashCode => Object.hash(loggedIn, role, kycStatus);

  @override
  String toString() => 'SessionState(loggedIn: $loggedIn, role: ${role?.wire}, kyc: ${kycStatus?.wire})';
}
