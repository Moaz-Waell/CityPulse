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

  /// `null` for unknown values (never throws on server data).
  static UserRole? fromWire(Object? value) {
    for (final r in values) {
      if (r.wire == value) return r;
    }
    return null;
  }
}

/// JWT `kyc_status` claim values (SAD Table 4.3, `GET /kyc/status`).
enum KycStatus {
  unverified('UNVERIFIED'),
  pending('PENDING'),
  verified('VERIFIED'),
  rejected('REJECTED');

  new(this.wire);

  final String wire;

  static KycStatus? fromWire(Object? value) {
    for (final k in values) {
      if (k.wire == value) return k;
    }
    return null;
  }
}

/// The signed-in user as returned by `POST /auth/login` (`user`) and
/// `GET /me`; also the JSON kept in secure storage for an offline restore.
@immutable
class SessionUser {
  const new({required this.id, required this.fullName, required this.role, required this.kycStatus});

  /// Returns `null` when [json] lacks an id or a known role.
  static SessionUser? tryFromJson(Map<String, dynamic> json) {
    final id = json['id'];
    final role = UserRole.fromWire(json['role']);
    if (id is! String || role == null) return null;
    return SessionUser(
      id: id,
      fullName: json['full_name'] is String ? json['full_name'] as String : '',
      role: role,
      kycStatus: KycStatus.fromWire(json['kyc_status']) ?? KycStatus.unverified,
    );
  }

  final String id;
  final String fullName;
  final UserRole role;
  final KycStatus kycStatus;

  Map<String, dynamic> toJson() => {'id': id, 'full_name': fullName, 'role': role.wire, 'kyc_status': kycStatus.wire};

  SessionUser copyWith({UserRole? role, KycStatus? kycStatus}) =>
      SessionUser(id: id, fullName: fullName, role: role ?? this.role, kycStatus: kycStatus ?? this.kycStatus);

  @override
  bool operator ==(Object other) =>
      other is SessionUser && other.id == id && other.fullName == fullName && other.role == role && other.kycStatus == kycStatus;

  @override
  int get hashCode => Object.hash(id, fullName, role, kycStatus);

  @override
  String toString() => 'SessionUser(role: ${role.wire}, kyc: ${kycStatus.wire})';
}

/// What the routing guard and screens know about the session.
///
/// Public fields from P0-05 are unchanged (`loggedIn`, `role`, `kycStatus`);
/// P1-05 adds `userId`, `fullName` and `restoring` (true while the app checks
/// the stored session at start-up, so the router shows the splash screen).
@immutable
class SessionState {
  const new({required this.loggedIn, this.role, this.kycStatus, this.userId, this.fullName, this.restoring = false});

  const new signedOut() : this(loggedIn: false);

  /// App start: the stored session is being checked (splash screen).
  const new restoring() : this(loggedIn: false, restoring: true);

  const new signedIn({required UserRole role, KycStatus kycStatus = KycStatus.unverified, String? userId, String? fullName})
    : this(loggedIn: true, role: role, kycStatus: kycStatus, userId: userId, fullName: fullName);

  new fromUser(SessionUser user)
    : this(loggedIn: true, role: user.role, kycStatus: user.kycStatus, userId: user.id, fullName: user.fullName);

  final bool loggedIn;
  final UserRole? role;
  final KycStatus? kycStatus;
  final String? userId;
  final String? fullName;
  final bool restoring;

  @override
  bool operator ==(Object other) =>
      other is SessionState &&
      other.loggedIn == loggedIn &&
      other.role == role &&
      other.kycStatus == kycStatus &&
      other.userId == userId &&
      other.fullName == fullName &&
      other.restoring == restoring;

  @override
  int get hashCode => Object.hash(loggedIn, role, kycStatus, userId, fullName, restoring);

  /// No user id or name: keeps the string safe for logs.
  @override
  String toString() => 'SessionState(loggedIn: $loggedIn, role: ${role?.wire}, kyc: ${kycStatus?.wire}, restoring: $restoring)';
}
