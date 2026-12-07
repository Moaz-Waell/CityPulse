import 'dart:typed_data';

import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_repository.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'civic_intake_api.g.dart';

/// Civic intake + media endpoints over the app's [ApiClient] (JSON shapes
/// from the P3-01 report §10, architecture.md §17).
class CivicIntakeApi implements CivicIntakeRepository {
  new(this._client);

  static const categoriesPath = '/api/civic/categories';
  static const uploadUrlsPath = '/api/civic/media/upload-urls';
  static const nearbyPath = '/api/civic/tickets/nearby';
  static const ticketsPath = '/api/civic/tickets';
  static String receiptPath(String id) => '/api/civic/receipts/$id';

  static const idempotencyHeader = 'Idempotency-Key';

  final ApiClient _client;

  @override
  Future<List<CivicCategory>> categories() async {
    final json = await _client.get(categoriesPath);
    if (json is! List) throw malformed();
    return [for (final item in json.whereType<Map<String, dynamic>>()) parseCategory(item)];
  }

  @override
  Future<List<MediaUploadTarget>> initialUploadUrls(int count) async {
    final json = await _client.post(uploadUrlsPath, body: {'media_type': 'INITIAL', 'count': count});
    if (json is! Map<String, dynamic> || json['items'] is! List) throw malformed();
    return [for (final item in (json['items'] as List).whereType<Map<String, dynamic>>()) parseTarget(item)];
  }

  @override
  Future<NearbyMatch?> nearby(ReportLocation location, int categoryId) async {
    final json = await _client.get(nearbyPath, query: {'lat': location.lat, 'lng': location.lng, 'category_id': categoryId});
    if (json is! Map<String, dynamic>) throw malformed();
    final match = json['match'];
    if (match == null) return null;
    if (match is! Map<String, dynamic>) throw malformed();
    return parseMatch(match);
  }

  @override
  Future<IntakeReceipt> submit(Map<String, Object?> body, {required String idempotencyKey}) async {
    final json = await _client.post(ticketsPath, body: body, headers: {idempotencyHeader: idempotencyKey});
    return parseReceipt(json);
  }

  @override
  Future<IntakeReceipt> receipt(String receiptId) async => parseReceipt(await _client.get(receiptPath(receiptId)));

  static Problem malformed() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);

  static CivicCategory parseCategory(Map<String, dynamic> j) {
    final id = j['id'];
    final code = j['code'];
    if (id is! int || code is! String) throw malformed();
    return CivicCategory(
      id: id,
      code: code,
      name: j['name'] is String ? j['name'] as String : code,
      departmentId: j['department_id'] is int ? j['department_id'] as int : null,
      slaHours: j['sla_hours'] is int ? j['sla_hours'] as int : null,
    );
  }

  static MediaUploadTarget parseTarget(Map<String, dynamic> j) {
    final key = j['key'];
    final url = j['url'];
    if (key is! String || url is! String) throw malformed();
    final headers = j['headers'];
    return MediaUploadTarget(
      key: key,
      url: url,
      method: j['method'] is String ? j['method'] as String : 'PUT',
      headers: headers is Map ? {for (final e in headers.entries) e.key.toString(): e.value.toString()} : const {},
      maxBytes: j['max_bytes'] is int ? j['max_bytes'] as int : maxPhotoBytes,
      expiresAt: j['expires_at'] is String ? DateTime.tryParse(j['expires_at'] as String) : null,
    );
  }

  static NearbyMatch parseMatch(Map<String, dynamic> j) {
    final id = j['ticket_id'];
    final status = j['status'];
    final distance = j['distance_m'];
    if (id is! String || status is! String || distance is! num) throw malformed();
    return NearbyMatch(
      ticketId: id,
      status: status,
      distanceM: distance.toDouble(),
      upvoteCount: j['upvote_count'] is int ? j['upvote_count'] as int : 0,
      photoUrl: j['photo_url'] is String ? j['photo_url'] as String : null,
    );
  }

  static IntakeReceipt parseReceipt(Object? json) {
    if (json is! Map<String, dynamic>) throw malformed();
    final id = json['receipt_id'];
    final status = ReceiptStatus.fromWire(json['status']);
    if (id is! String || status == null) throw malformed();
    return IntakeReceipt(
      receiptId: id,
      status: status,
      ticketId: json['ticket_id'] is String ? json['ticket_id'] as String : null,
      failureCode: json['failure_code'] is String ? json['failure_code'] as String : null,
    );
  }
}

/// [MediaUploader] over the shared [PresignedUploader] (own Dio, no auth header).
class CivicPresignedUploader implements MediaUploader {
  new(this._uploader);

  final PresignedUploader _uploader;

  @override
  Future<void> upload(MediaUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    try {
      await _uploader.upload(
        PresignedTarget(url: target.url, method: target.method, headers: target.headers),
        bytes,
        onProgress: onProgress,
      );
    } on PresignedUrlExpired {
      throw const MediaUploadExpired();
    } on PresignedUploadFailed catch (e) {
      throw MediaUploadFailed(statusCode: e.statusCode);
    }
  }
}

@riverpod
CivicIntakeRepository civicIntakeRepository(Ref ref) => CivicIntakeApi(ref.watch(apiClientProvider));

@riverpod
MediaUploader civicMediaUploader(Ref ref) => CivicPresignedUploader(ref.watch(presignedUploaderProvider));
