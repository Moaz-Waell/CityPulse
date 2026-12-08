import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'sos_api.g.dart';

/// Emergency endpoints of the citizen app over the [ApiClient] (paths and
/// shapes from `docs/api/openapi-emergency.json`, §19.4–§19.5).
class SosApi implements SosRepository {
  new(this._client);

  static const sosPath = '/api/emergency/sos';
  static const mineActivePath = '/api/emergency/mine/active';
  static String cancelPath(String id) => '/api/emergency/$id/cancel';
  static String audioUrlPath(String id) => '/api/emergency/$id/audio-url';
  static String audioPath(String id) => '/api/emergency/$id/audio';

  static const idempotencyHeader = 'Idempotency-Key';

  final ApiClient _client;

  @override
  Future<SosReceipt> send(SosRequest request, {required String idempotencyKey}) async {
    final json = await _client.post(sosPath, body: request.toBody(), headers: {idempotencyHeader: idempotencyKey});
    return SosReceipt.fromJson(json) ?? (throw malformedSosResponse());
  }

  @override
  Future<ActiveAlert?> mineActive() async => parseMineActive(await _client.get(mineActivePath));

  @override
  Future<AlertView> cancel(String emergencyId) async =>
      AlertView.fromJson(await _client.post(cancelPath(emergencyId), body: const <String, Object?>{})) ?? (throw malformedSosResponse());

  @override
  Future<AudioUploadTicket> audioUploadUrl(String emergencyId) async =>
      parseAudioTicket(await _client.post(audioUrlPath(emergencyId))) ?? (throw malformedSosResponse());

  @override
  Future<void> attachAudio(String emergencyId, String key) async {
    await _client.post(audioPath(emergencyId), body: {'key': key});
  }

  /// `204` (no body) → `null`.
  static ActiveAlert? parseMineActive(Object? json) {
    if (json == null) return null;
    if (json is! Map<String, dynamic>) throw malformedSosResponse();
    final alert = AlertView.fromJson(json['alert']);
    if (alert == null) throw malformedSosResponse();
    final track = json['track_url'];
    return ActiveAlert(alert: alert, trackUrl: track is String && track.isNotEmpty ? track : SosReceipt.trackPath(alert.id));
  }

  static AudioUploadTicket? parseAudioTicket(Object? json) {
    if (json is! Map<String, dynamic>) return null;
    final key = json['key'];
    final url = json['url'];
    if (key is! String || url is! String) return null;
    final headers = json['headers'];
    return AudioUploadTicket(
      key: key,
      url: url,
      method: json['method'] is String ? json['method'] as String : 'PUT',
      headers: {
        if (headers is Map)
          for (final e in headers.entries)
            if (e.value is String) '${e.key}': e.value as String,
      },
    );
  }
}

@Riverpod(keepAlive: true)
SosRepository sosRepository(Ref ref) => SosApi(ref.watch(apiClientProvider));
