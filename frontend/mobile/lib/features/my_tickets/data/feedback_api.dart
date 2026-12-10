import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/my_tickets/data/tickets_api.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/feedback_flows.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/my_tickets.dart';
import 'package:citypulse_mobile/features/my_tickets/domain/ticket_feedback.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'feedback_api.g.dart';

/// Feedback + Media endpoints for the reporter (architecture.md §20.4, §17;
/// real shapes in the P5-02 report §10).
class FeedbackApi implements FeedbackRepository {
  new(this._client);

  static String confirmationPath(String ticketId) => '/api/civic/tickets/$ticketId/confirmation';
  static String disputesPath(String ticketId) => '/api/civic/tickets/$ticketId/disputes';
  static const String uploadUrlsPath = CivicIntakeApi.uploadUrlsPath;

  final ApiClient _client;

  @override
  Future<TicketDetail> confirm(String ticketId, ConfirmationRequest request) async =>
      TicketsApi.parseDetail(await _client.post(confirmationPath(ticketId), body: request.toJson()));

  @override
  Future<MediaUploadTarget> disputeUploadUrl(String ticketId) async {
    final json = await _client.post(uploadUrlsPath, body: {'media_type': TicketMediaTypes.dispute, 'count': 1, 'ticket_id': ticketId});
    if (json is! Map<String, dynamic> || json['items'] is! List) throw _malformed();
    final items = (json['items'] as List).whereType<Map<String, dynamic>>().toList();
    if (items.isEmpty) throw _malformed();
    return CivicIntakeApi.parseTarget(items.first);
  }

  @override
  Future<DisputeRecord> dispute(String ticketId, DisputeRequest request) async =>
      parseDispute(await _client.post(disputesPath(ticketId), body: request.toJson()));

  static Problem _malformed() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);

  static DateTime? _time(Object? v) => v is String ? DateTime.tryParse(v)?.toUtc() : null;

  /// `DisputeOut`.
  static DisputeRecord parseDispute(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final id = json['id'];
    final ticketId = json['ticket_id'];
    final status = json['status'];
    final created = _time(json['created_at']);
    if (id is! String || ticketId is! String || status is! String || created == null) throw _malformed();
    return DisputeRecord(
      id: id,
      ticketId: ticketId,
      workOrderId: json['work_order_id'] is String ? json['work_order_id'] as String : null,
      status: status,
      reason: json['reason'] is String ? json['reason'] as String : '',
      createdAt: created,
      decidedAt: _time(json['decided_at']),
      decisionReason: json['decision_reason'] is String ? json['decision_reason'] as String : null,
    );
  }
}

@riverpod
FeedbackRepository feedbackRepository(Ref ref) => FeedbackApi(ref.watch(apiClientProvider));
