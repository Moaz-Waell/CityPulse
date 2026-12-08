import 'dart:convert';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:meta/meta.dart';

/// Problem codes of the emergency service the app reacts to (SAD Tables
/// 4.10–4.11, architecture.md §19.4–§19.5).
abstract final class SosProblemCodes {
  static const payloadTooLarge = 'SOS_PAYLOAD_TOO_LARGE';
  static const unavailable = 'SOS_UNAVAILABLE';
  static const idempotencyKeyReused = 'IDEMPOTENCY_KEY_REUSED';
  static const invalidTransition = 'EMERGENCY_INVALID_TRANSITION';
  static const notFound = 'EMERGENCY_NOT_FOUND';
  static const alertFinal = 'ALERT_FINAL';
  static const notAlertOwner = 'NOT_ALERT_OWNER';
}

/// `status` on the wire (OpenAPI `AlertStatus`, SAD Table 1.4).
enum AlertStatus {
  received('RECEIVED'),
  acknowledged('ACKNOWLEDGED'),
  dispatched('DISPATCHED'),
  onScene('ON_SCENE'),
  closed('CLOSED'),
  cancelled('CANCELLED'),
  falseAlarm('FALSE_ALARM');

  new(this.wire);

  final String wire;

  /// The four steps of the status timeline (DESIGN_SYSTEM §6 `CpSosStatus`).
  static const List<AlertStatus> timeline = [received, acknowledged, dispatched, onScene];

  bool get isFinal => this == closed || this == cancelled || this == falseAlarm;

  /// The citizen may cancel only before dispatch (§19.5).
  bool get cancellable => this == received || this == acknowledged;

  static AlertStatus? fromWire(Object? wire) {
    for (final s in values) {
      if (s.wire == wire) return s;
    }
    return null;
  }
}

/// `location` of `POST /sos` (`LocationIn`: all three fields required).
@immutable
class SosLocation {
  const new({required this.lat, required this.lng, required this.accuracyM});

  final double lat;
  final double lng;
  final double accuracyM;

  Map<String, Object> toJson() => {'lat': lat, 'lng': lng, 'accuracy_m': accuracyM};

  /// No coordinates: a position is personal data.
  @override
  String toString() => 'SosLocation(acc: ${accuracyM.toStringAsFixed(0)} m)';
}

/// The `POST /sos` body of one SOS attempt (§19.4). It is built **once** per
/// attempt and resent byte for byte on every retry, so the idempotency hash
/// never changes under the same key.
@immutable
class SosRequest {
  const new({required this.branch, required this.location, required this.clientTime, this.subType});

  /// Server limit for the raw body (Constraint 5, `SOS_MAX_BODY_BYTES`).
  static const maxBodyBytes = 10240;

  final SosBranch branch;
  final SosSubType? subType;
  final SosLocation location;

  /// Device time of the attempt (UTC, sent with `Z`).
  final DateTime clientTime;

  Map<String, Object?> toBody() => {
    'branch': branch.wire,
    'sub_type': subType?.wire,
    'location': location.toJson(),
    'client_time': clientTime.toUtc().toIso8601String(),
  };

  /// UTF-8 size of the JSON body.
  int get encodedBytes => utf8.encode(jsonEncode(toBody())).length;

  bool get fitsLimit => encodedBytes < maxBodyBytes;

  /// After a `413`: drop the optional `sub_type` and round `accuracy_m`
  /// (it is required, so it cannot be dropped). Branch and position stay.
  SosRequest shrunk() => SosRequest(
    branch: branch,
    clientTime: clientTime,
    location: SosLocation(lat: location.lat, lng: location.lng, accuracyM: location.accuracyM.roundToDouble()),
  );

  @override
  String toString() => 'SosRequest(${branch.wire}, ${subType?.wire})';
}

/// `201` / `200` of `POST /sos` (`SosReceiptOut`).
@immutable
class SosReceipt {
  const new({required this.emergencyId, required this.status, required this.trackUrl, this.priority});

  final String emergencyId;
  final AlertStatus status;
  final SosPriority? priority;

  /// `/ws/emergency/{id}/track` (path only; the app adds `WS_BASE_URL`).
  final String trackUrl;

  static SosReceipt? fromJson(Object? json) {
    if (json is! Map<String, dynamic>) return null;
    final id = json['emergency_id'];
    final status = AlertStatus.fromWire(json['status']);
    if (id is! String || id.isEmpty || status == null) return null;
    final track = json['track_url'];
    return SosReceipt(
      emergencyId: id,
      status: status,
      priority: SosPriority.fromWire(json['priority']),
      trackUrl: track is String && track.isNotEmpty ? track : trackPath(id),
    );
  }

  static String trackPath(String emergencyId) => '/ws/emergency/$emergencyId/track';

  @override
  String toString() => 'SosReceipt(${status.wire})';
}

/// `AlertViewOut` (§19.5): what the citizen's app shows. Never carries
/// `reporter_phone` or `reporter_id`.
@immutable
class AlertView {
  const new({
    required this.id,
    required this.branch,
    required this.status,
    required this.createdAt,
    this.subType,
    this.priority,
    this.audioAvailable = false,
    this.seq = 0,
    this.acknowledgedAt,
    this.dispatchedAt,
    this.onSceneAt,
    this.closedAt,
  });

  final String id;
  final SosBranch branch;
  final SosSubType? subType;
  final SosPriority? priority;
  final AlertStatus status;
  final bool audioAvailable;
  final int seq;
  final DateTime createdAt;
  final DateTime? acknowledgedAt;
  final DateTime? dispatchedAt;
  final DateTime? onSceneAt;
  final DateTime? closedAt;

  /// When each reached step happened (timeline).
  Map<AlertStatus, DateTime> get stepTimes => {
    AlertStatus.received: createdAt,
    AlertStatus.acknowledged: ?acknowledgedAt,
    AlertStatus.dispatched: ?dispatchedAt,
    AlertStatus.onScene: ?onSceneAt,
    if (status.isFinal && closedAt != null) status: closedAt!,
  };

  static AlertView? fromJson(Object? json) {
    if (json is! Map<String, dynamic>) return null;
    final id = json['id'];
    final branch = SosBranch.fromWire(json['branch']);
    final status = AlertStatus.fromWire(json['status']);
    final created = parseTime(json['created_at']);
    if (id is! String || branch == null || status == null || created == null) return null;
    return AlertView(
      id: id,
      branch: branch,
      subType: SosSubType.fromWire(json['sub_type']),
      priority: SosPriority.fromWire(json['priority']),
      status: status,
      audioAvailable: json['audio_available'] == true,
      seq: json['seq'] is int ? json['seq'] as int : 0,
      createdAt: created,
      acknowledgedAt: parseTime(json['acknowledged_at']),
      dispatchedAt: parseTime(json['dispatched_at']),
      onSceneAt: parseTime(json['on_scene_at']),
      closedAt: parseTime(json['closed_at']),
    );
  }

  static DateTime? parseTime(Object? raw) => raw is String ? DateTime.tryParse(raw)?.toUtc() : null;

  @override
  String toString() => 'AlertView(${status.wire})';
}

/// `GET /mine/active` `200` (`MineActiveOut`).
@immutable
class ActiveAlert {
  const new({required this.alert, required this.trackUrl});

  final AlertView alert;
  final String trackUrl;
}

/// `POST /{id}/audio-url` `200` (`AudioUploadOut`). [toString] hides the URL.
@immutable
class AudioUploadTicket {
  const new({required this.key, required this.url, required this.headers, this.method = 'PUT'});

  final String key;
  final String url;
  final String method;
  final Map<String, String> headers;

  @override
  String toString() => 'AudioUploadTicket($method, <redacted>)';
}

/// Answer that does not match the contract (missing fields).
Problem malformedSosResponse() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);
