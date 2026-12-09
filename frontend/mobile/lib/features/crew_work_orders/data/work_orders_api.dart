import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/location/location_permission.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/media/presigned_uploader.dart';
import 'package:citypulse_mobile/core/network/api_client.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'work_orders_api.g.dart';

/// The crew endpoints over the app's [ApiClient] (architecture.md §20.3;
/// JSON shapes from the P5-01 report B10).
class WorkOrdersApi implements WorkOrdersRepository {
  new(this._client);

  static const minePath = '/api/civic/work-orders/mine';
  static String statusPath(String id) => '/api/civic/work-orders/$id/status';
  static String completionPath(String id) => '/api/civic/work-orders/$id/completion';
  static String ticketPath(String id) => '/api/civic/tickets/$id';
  static const uploadUrlsPath = '/api/civic/media/upload-urls';

  final ApiClient _client;

  @override
  Future<List<WorkOrder>> mine({double? lat, double? lng}) async {
    final withPosition = lat != null && lng != null;
    final json = await _client.get(minePath, query: withPosition ? {'lat': lat, 'lng': lng} : null);
    if (json is! Map<String, dynamic> || json['items'] is! List) throw _malformed();
    return [for (final item in (json['items'] as List).whereType<Map<String, dynamic>>()) parseWorkOrder(item)];
  }

  @override
  Future<WorkOrder> changeStatus(String workOrderId, WorkOrderStatusAction action) async =>
      parseWorkOrder(await _client.post(statusPath(workOrderId), body: {'action': action.wire}));

  @override
  Future<WorkOrder> complete(String workOrderId, CompletionProof proof) async =>
      parseWorkOrder(await _client.post(completionPath(workOrderId), body: proof.toJson()));

  @override
  Future<CrewTicket> ticket(String ticketId) async => parseTicket(await _client.get(ticketPath(ticketId)));

  @override
  Future<UploadSlot> completionUploadUrl(String ticketId) async {
    final json = await _client.post(uploadUrlsPath, body: {'media_type': 'COMPLETION', 'count': 1, 'ticket_id': ticketId});
    if (json is! Map<String, dynamic> || json['items'] is! List) throw _malformed();
    final items = (json['items'] as List).whereType<Map<String, dynamic>>().toList();
    if (items.isEmpty) throw _malformed();
    return parseSlot(items.first);
  }

  static Problem _malformed() => const Problem(code: ProblemCodes.httpError, title: 'Unexpected response', status: 200);

  static DateTime? _time(Object? v) => v is String ? DateTime.tryParse(v)?.toUtc() : null;

  static WorkSite? _site(Object? v) {
    if (v is! Map<String, dynamic>) return null;
    final lat = v['lat'];
    final lng = v['lng'];
    return lat is num && lng is num ? WorkSite(lat: lat.toDouble(), lng: lng.toDouble()) : null;
  }

  /// `WorkOrderOut` or `WorkOrderItem` (§20.3).
  static WorkOrder parseWorkOrder(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final id = json['id'];
    final ticketId = json['ticket_id'];
    final crewId = json['crew_id'];
    final status = json['status'];
    final ticketStatus = json['ticket_status'];
    final assignedAt = _time(json['assigned_at']);
    if (id is! String || ticketId is! String || crewId is! int || status is! String || ticketStatus is! String || assignedAt == null) {
      throw _malformed();
    }
    final distance = json['distance_m'];
    return WorkOrder(
      id: id,
      ticketId: ticketId,
      crewId: crewId,
      status: status,
      ticketStatus: ticketStatus,
      assignedAt: assignedAt,
      completedAt: _time(json['completed_at']),
      categoryId: json['category_id'] is int ? json['category_id'] as int : null,
      severity: json['severity'] is String ? json['severity'] as String : null,
      location: _site(json['location']),
      landmarkText: json['landmark_text'] is String ? json['landmark_text'] as String : null,
      distanceM: distance is num ? distance.toDouble() : null,
    );
  }

  /// `GET /tickets/{id}`: the fields the crew app shows. `work_order` may be
  /// absent (optional in the schema) or `null`.
  static CrewTicket parseTicket(Object? json) {
    if (json is! Map<String, dynamic>) throw _malformed();
    final id = json['id'];
    final status = json['status'];
    final category = json['category_id'];
    final location = _site(json['location']);
    if (id is! String || status is! String || category is! int || location == null) throw _malformed();
    final history = json['history'];
    final photos = json['photos'];
    final wo = json['work_order'];
    return CrewTicket(
      id: id,
      status: status,
      categoryId: category,
      location: location,
      landmarkText: json['landmark_text'] is String ? json['landmark_text'] as String : null,
      photos: [
        if (photos is List)
          for (final p in photos.whereType<Map<String, dynamic>>())
            if (p['id'] is String && p['url'] is String && p['media_type'] is String)
              CrewPhoto(id: p['id'] as String, mediaType: p['media_type'] as String, url: p['url'] as String),
      ],
      history: [
        if (history is List)
          for (final h in history.whereType<Map<String, dynamic>>())
            if (h['to_status'] is String && _time(h['changed_at']) != null)
              CrewHistoryEntry(
                fromStatus: h['from_status'] is String ? h['from_status'] as String : null,
                toStatus: h['to_status'] as String,
                actorRole: h['actor_role'] is String ? h['actor_role'] as String : null,
                changedAt: _time(h['changed_at'])!,
              ),
      ],
      workOrder: wo is Map<String, dynamic> && wo['id'] is String && wo['crew_id'] is int && wo['status'] is String
          ? TicketWorkOrderRef(id: wo['id'] as String, crewId: wo['crew_id'] as int, status: wo['status'] as String)
          : null,
    );
  }

  static UploadSlot parseSlot(Map<String, dynamic> j) {
    final key = j['key'];
    final url = j['url'];
    if (key is! String || url is! String) throw _malformed();
    final headers = j['headers'];
    return UploadSlot(
      key: key,
      url: url,
      method: j['method'] is String ? j['method'] as String : 'PUT',
      headers: headers is Map ? {for (final e in headers.entries) e.key.toString(): e.value.toString()} : const {},
    );
  }
}

/// [CompletionUploader] over the shared [PresignedUploader] (own Dio, no
/// auth header, exactly the returned headers).
class PresignedCompletionUploader implements CompletionUploader {
  new(this._uploader);

  final PresignedUploader _uploader;

  @override
  Future<void> upload(UploadSlot slot, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    try {
      await _uploader.upload(
        PresignedTarget(url: slot.url, method: slot.method, headers: slot.headers),
        bytes,
        onProgress: onProgress,
      );
    } on PresignedUrlExpired {
      throw const UploadExpired();
    } on PresignedUploadFailed catch (e) {
      throw UploadFailed(statusCode: e.statusCode);
    }
  }
}

/// [CrewPositionPort] over [LocationService]: mocked fixes are delivered with
/// `isMocked: true` (the screens block them, R-11).
class LocationCrewPositions implements CrewPositionPort {
  new(this._location);

  final LocationService _location;

  @override
  Future<bool> ensureAccess() async =>
      await _location.ensureAccess(explain: () async => true, offerSettings: (_) async => false) == LocationAccess.granted;

  @override
  Future<GeoPoint> currentFix() => _location.currentPosition(allowMocked: true);

  @override
  Stream<GeoPoint> fixes() => _location.positionStream(allowMocked: true);
}

@riverpod
WorkOrdersRepository workOrdersRepository(Ref ref) => WorkOrdersApi(ref.watch(apiClientProvider));

@riverpod
CompletionUploader completionUploader(Ref ref) => PresignedCompletionUploader(ref.watch(presignedUploaderProvider));

@Riverpod(keepAlive: true)
CrewPositionPort crewPositions(Ref ref) => LocationCrewPositions(ref.watch(locationServiceProvider));
