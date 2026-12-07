import 'dart:typed_data';

import 'package:citypulse_mobile/core/auth/session_state.dart';
import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_models.dart';
import 'package:citypulse_mobile/features/onboarding/kyc/domain/kyc_repository.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'kyc_api_repository.g.dart';

/// Identity `/kyc/*` over the app's [ApiClient] (P2-02 §10 JSON).
class KycApiRepository implements KycRepository {
  new(this._client);

  static const uploadUrlsPath = '/api/identity/kyc/upload-urls';
  static const submitPath = '/api/identity/kyc';
  static const statusPath = '/api/identity/kyc/status';

  final ApiClient _client;

  @override
  Future<KycUploadSession> requestUploadUrls() async {
    final json = await _client.post(uploadUrlsPath, body: const <String, Object?>{});
    return parseUploadSession(json);
  }

  @override
  Future<void> submit(String kycRecordId, BlinkLiveness liveness) async {
    await _client.post(submitPath, body: {'kyc_record_id': kycRecordId, 'liveness': liveness.toJson()});
  }

  @override
  Future<KycStatusResult> status() async => parseStatus(await _client.get(statusPath));

  static Problem _malformed() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);

  static KycUploadSession parseUploadSession(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final id = json['kyc_record_id'];
    final uploads = json['uploads'];
    if (id is! String || uploads is! Map<String, dynamic>) throw _malformed();
    final targets = <KycDocument, KycUploadTarget>{};
    for (final doc in KycDocument.values) {
      final u = uploads[doc.wire];
      if (u is! Map<String, dynamic> || u['url'] is! String) throw _malformed();
      final headers = u['headers'];
      targets[doc] = KycUploadTarget(
        url: u['url'] as String,
        key: u['key'] is String ? u['key'] as String : '',
        method: u['method'] is String ? u['method'] as String : 'PUT',
        headers: headers is Map ? {for (final e in headers.entries) e.key.toString(): e.value.toString()} : const {},
        expiresAt: u['expires_at'] is String ? DateTime.tryParse(u['expires_at'] as String) : null,
      );
    }
    return KycUploadSession(kycRecordId: id, uploads: targets);
  }

  static KycStatusResult parseStatus(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final status = KycStatus.fromWire(json['status']);
    if (status == null) throw _malformed();
    return KycStatusResult(
      status: status,
      rejectionCode: status == KycStatus.rejected ? KycRejectionCode.fromWire(json['rejection_code']) ?? KycRejectionCode.unknown : null,
      updatedAt: json['updated_at'] is String ? DateTime.tryParse(json['updated_at'] as String) : null,
    );
  }
}

/// [KycFileUploader] over the shared [PresignedUploader] (no auth header).
class KycPresignedUploader implements KycFileUploader {
  new(this._uploader);

  final PresignedUploader _uploader;

  @override
  Future<void> upload(KycUploadTarget target, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    try {
      await _uploader.upload(
        PresignedTarget(url: target.url, method: target.method, headers: target.headers),
        bytes,
        onProgress: onProgress,
      );
    } on PresignedUrlExpired {
      throw const KycUploadExpired();
    } on PresignedUploadFailed catch (e) {
      throw KycUploadFailed(statusCode: e.statusCode);
    }
  }
}

@riverpod
KycRepository kycRepository(Ref ref) => KycApiRepository(ref.watch(apiClientProvider));

@riverpod
KycFileUploader kycFileUploader(Ref ref) => KycPresignedUploader(ref.watch(presignedUploaderProvider));
