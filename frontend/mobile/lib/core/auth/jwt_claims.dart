import 'dart:convert';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:meta/meta.dart';

/// The access-token claims the app uses for routing (`sub`, `role`,
/// `kyc_status`, `exp`). **Decoded, not verified**: the services verify the
/// RS256 signature (ADR-008); the app only reads its own token.
///
/// The `phone` claim is deliberately not decoded, so it can never reach a log.
@immutable
class JwtClaims {
  const new({required this.sub, required this.expiresAt, this.role, this.kycStatus});

  /// Decodes the payload of a compact JWS. Returns `null` for anything that
  /// is not a three-part token with a JSON payload carrying `sub` and `exp`.
  static JwtClaims? tryDecode(String token) {
    final parts = token.split('.');
    if (parts.length != 3) return null;
    try {
      final payload = jsonDecode(utf8.decode(base64Url.decode(base64Url.normalize(parts[1]))));
      if (payload is! Map<String, dynamic>) return null;
      final sub = payload['sub'];
      final exp = payload['exp'];
      if (sub is! String || exp is! num) return null;
      return JwtClaims(
        sub: sub,
        expiresAt: DateTime.fromMillisecondsSinceEpoch(exp.toInt() * 1000, isUtc: true),
        role: UserRole.fromWire(payload['role']),
        kycStatus: KycStatus.fromWire(payload['kyc_status']),
      );
    } on FormatException {
      return null;
    }
  }

  final String sub;
  final UserRole? role;
  final KycStatus? kycStatus;
  final DateTime expiresAt;

  bool expiresWithin(Duration margin, {DateTime? now}) => !expiresAt.isAfter((now ?? DateTime.now().toUtc()).add(margin));

  @override
  bool operator ==(Object other) =>
      other is JwtClaims && other.sub == sub && other.role == role && other.kycStatus == kycStatus && other.expiresAt == expiresAt;

  @override
  int get hashCode => Object.hash(sub, role, kycStatus, expiresAt);

  @override
  String toString() => 'JwtClaims(role: ${role?.wire}, kyc: ${kycStatus?.wire}, exp: ${expiresAt.toIso8601String()})';
}
