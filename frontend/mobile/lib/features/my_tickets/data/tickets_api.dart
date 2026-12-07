import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'tickets_api.g.dart';

/// `GET /api/civic/tickets/mine` and `GET /api/civic/tickets/{id}` (P3-01
/// report §10, architecture.md §17 read shapes).
class TicketsApi implements TicketsRepository {
  new(this._client);

  static const minePath = '/api/civic/tickets/mine';
  static String detailPath(String id) => '/api/civic/tickets/$id';

  final ApiClient _client;

  @override
  Future<TicketPage> mine({String? cursor, int limit = 20}) async {
    final json = await _client.get(minePath, query: {'limit': limit, 'cursor': ?cursor});
    if (json is! Map<String, dynamic> || json['items'] is! List) throw _malformed();
    return TicketPage(
      items: [for (final item in (json['items'] as List).whereType<Map<String, dynamic>>()) parseSummary(item)],
      nextCursor: json['next_cursor'] is String ? json['next_cursor'] as String : null,
    );
  }

  @override
  Future<TicketDetail> detail(String ticketId) async => parseDetail(await _client.get(detailPath(ticketId)));

  static Problem _malformed() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);

  static DateTime? _time(Object? v) => v is String ? DateTime.tryParse(v)?.toUtc() : null;

  static TicketSummary parseSummary(Map<String, dynamic> j) {
    final id = j['id'];
    final category = j['category_id'];
    final status = j['status'];
    final loc = j['location'];
    final created = _time(j['created_at']);
    if (id is! String || category is! int || status is! String || loc is! Map<String, dynamic> || created == null) throw _malformed();
    final lat = loc['lat'];
    final lng = loc['lng'];
    if (lat is! num || lng is! num) throw _malformed();
    return TicketSummary(
      id: id,
      categoryId: category,
      status: status,
      location: ReportLocation(lat: lat.toDouble(), lng: lng.toDouble()),
      landmarkText: j['landmark_text'] is String ? j['landmark_text'] as String : null,
      upvoteCount: j['upvote_count'] is int ? j['upvote_count'] as int : 0,
      source: TicketSource.fromWire(j['source']),
      createdAt: created,
      updatedAt: _time(j['updated_at']) ?? created,
    );
  }

  static TicketDetail parseDetail(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final history = json['history'];
    final photos = json['photos'];
    return TicketDetail(
      summary: parseSummary(json),
      severity: json['severity'] is String ? json['severity'] as String : null,
      zoneId: json['zone_id'] is int ? json['zone_id'] as int : null,
      resolvedAt: _time(json['resolved_at']),
      closedAt: _time(json['closed_at']),
      history: [
        if (history is List)
          for (final h in history.whereType<Map<String, dynamic>>())
            if (h['to_status'] is String && _time(h['changed_at']) != null)
              TicketHistoryEntry(
                fromStatus: h['from_status'] is String ? h['from_status'] as String : null,
                toStatus: h['to_status'] as String,
                actorRole: h['actor_role'] is String ? h['actor_role'] as String : null,
                reason: h['reason'] is String ? h['reason'] as String : null,
                changedAt: _time(h['changed_at'])!,
              ),
      ],
      photos: [
        if (photos is List)
          for (final p in photos.whereType<Map<String, dynamic>>())
            if (p['id'] is String && p['url'] is String)
              TicketPhoto(
                id: p['id'] as String,
                mediaType: p['media_type'] is String ? p['media_type'] as String : 'INITIAL',
                url: p['url'] as String,
                expiresAt: _time(p['expires_at']),
                capturedAt: _time(p['captured_at']),
                createdAt: _time(p['created_at']),
              ),
      ],
    );
  }
}

@riverpod
TicketsRepository ticketsRepository(Ref ref) => TicketsApi(ref.watch(apiClientProvider));
