import 'dart:async';
import 'dart:collection';
import 'dart:typed_data';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/media/camera_source.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';
import 'package:material_ui/material_ui.dart';

/// Ids shaped like the P5-01 B10 examples (fake values).
const woA = 'c3cb8805-7ab5-4b7a-8be9-401dfd387dbc';
const ticketA = '0a6f1c3b-ad0a-471a-b33d-075df9abd203';
const woB = '8bc90917-532a-43aa-81d5-934bfdf19c60';
const ticketB = '7b1cdeaf-0000-4000-8000-000000000002';

const pinA = WorkSite(lat: 30.0444, lng: 31.2357);

WorkOrder order({
  String id = woA,
  String ticketId = ticketA,
  String ticketStatus = 'ASSIGNED',
  String status = 'ACTIVE',
  double? distanceM = 350,
  WorkSite? location = pinA,
  String? landmark = 'next to the kiosk',
  int? categoryId = 1,
}) => WorkOrder(
  id: id,
  ticketId: ticketId,
  crewId: 1,
  status: status,
  ticketStatus: ticketStatus,
  assignedAt: DateTime.utc(2026, 12, 9, 1, 17),
  categoryId: categoryId,
  severity: 'MEDIUM',
  location: location,
  landmarkText: landmark,
  distanceM: distanceM,
);

CrewTicket crewTicket({String id = ticketA, String status = 'ASSIGNED'}) => CrewTicket(
  id: id,
  status: status,
  categoryId: 1,
  location: pinA,
  landmarkText: 'next to the kiosk',
  photos: const [CrewPhoto(id: 'p1', mediaType: 'INITIAL', url: 'http://storage.test/p1.jpg')],
  history: [
    CrewHistoryEntry(toStatus: 'SUBMITTED', changedAt: DateTime.utc(2026, 12, 9, 1), actorRole: 'CITIZEN'),
    CrewHistoryEntry(fromStatus: 'SUBMITTED', toStatus: status, changedAt: DateTime.utc(2026, 12, 9, 1, 17), actorRole: 'MANAGER'),
  ],
);

Problem problem(int status, String code, {bool retryable = false, Map<String, Object?> extra = const {}, int? retryAfter}) =>
    Problem(code: code, title: code, status: status, retryable: retryable, extra: extra, retryAfter: retryAfter);

Problem conflict(String current) => problem(409, 'TICKET_INVALID_TRANSITION', extra: {'current_status': current});

/// A reply: a value, a [Problem] / exception to throw, or a function.
typedef Reply<T> = FutureOr<T> Function();

/// In-memory repository: each call pops the next queued reply, else a default.
class FakeWorkOrdersRepository implements WorkOrdersRepository {
  final mineReplies = Queue<Reply<List<WorkOrder>>>();
  final statusReplies = Queue<Reply<WorkOrder>>();
  final completeReplies = Queue<Reply<WorkOrder>>();
  final ticketReplies = Queue<Reply<CrewTicket>>();
  final slotReplies = Queue<Reply<UploadSlot>>();

  List<WorkOrder> items = [order()];
  final List<({double? lat, double? lng})> mineCalls = [];
  final List<(String, WorkOrderStatusAction)> statusCalls = [];
  final List<(String, Map<String, Object?>)> completeCalls = [];
  final List<String> ticketCalls = [];
  int slotCalls = 0;

  @override
  Future<List<WorkOrder>> mine({double? lat, double? lng}) async {
    mineCalls.add((lat: lat, lng: lng));
    return mineReplies.isEmpty ? items : await mineReplies.removeFirst()();
  }

  @override
  Future<WorkOrder> changeStatus(String workOrderId, WorkOrderStatusAction action) async {
    statusCalls.add((workOrderId, action));
    if (statusReplies.isNotEmpty) return await statusReplies.removeFirst()();
    return order(id: workOrderId, ticketStatus: action.toStatus);
  }

  @override
  Future<WorkOrder> complete(String workOrderId, CompletionProof proof) async {
    completeCalls.add((workOrderId, proof.toJson()));
    if (completeReplies.isNotEmpty) return await completeReplies.removeFirst()();
    items = [
      for (final w in items)
        if (w.id != workOrderId) w,
    ];
    return order(id: workOrderId, status: 'COMPLETED', ticketStatus: 'RESOLVED');
  }

  @override
  Future<CrewTicket> ticket(String ticketId) async {
    ticketCalls.add(ticketId);
    return ticketReplies.isEmpty ? crewTicket(id: ticketId) : await ticketReplies.removeFirst()();
  }

  @override
  Future<UploadSlot> completionUploadUrl(String ticketId) async {
    slotCalls++;
    if (slotReplies.isNotEmpty) return await slotReplies.removeFirst()();
    return UploadSlot(
      key: 'uploads/7c1a0000-0000-4000-8000-000000000004/m$slotCalls.jpg',
      url: 'http://storage.test/$slotCalls',
      headers: const {'Content-Type': 'image/jpeg'},
    );
  }
}

class FakeUploader implements CompletionUploader {
  final replies = Queue<Reply<void>>();
  final List<String> keys = [];

  @override
  Future<void> upload(UploadSlot slot, Uint8List bytes, {void Function(double fraction)? onProgress}) async {
    keys.add(slot.key);
    onProgress?.call(1);
    if (replies.isNotEmpty) await replies.removeFirst()();
  }
}

/// A controllable fix source.
class FakePositions implements CrewPositionPort {
  new({this.current});

  final controller = StreamController<GeoPoint>.broadcast();
  GeoPoint? current;
  String? currentError;
  int currentCalls = 0;

  /// Holds `current()` until completed (null = answer at once).
  Completer<void>? holdCurrent;

  @override
  Future<GeoPoint> currentFix() async {
    currentCalls++;
    await holdCurrent?.future;
    final err = currentError;
    if (err != null) throw Exception(err);
    final c = current;
    if (c == null) throw TimeoutException('no fix');
    return c;
  }

  @override
  Stream<GeoPoint> fixes() => controller.stream;

  @override
  Future<bool> ensureAccess() async => true;

  void emit(GeoPoint p) => controller.add(p);
}

GeoPoint fixAt(DateTime at, {double lat = 30.0444, double lng = 31.2357, double acc = 8, bool mocked = false}) =>
    GeoPoint(lat: lat, lng: lng, accuracyM: acc, capturedAt: at, isMocked: mocked);

/// A camera that "opens" at once and returns a fixed path.
class FakeCamera implements CaptureCamera {
  new([this.facing = CameraFacing.back]);

  @override
  final CameraFacing facing;

  int pictures = 0;
  bool disposed = false;

  @override
  Future<void> initialize() async {}

  @override
  Widget buildPreview() => const ColoredBox(key: Key('fake.preview'), color: Color(0xFF000000));

  @override
  Future<void> startFrames(
    FutureOr<void> Function(CameraFrame frame) onFrame, {
    Duration minInterval = Duration.zero,
    void Function()? onRawFrame,
  }) async {}

  @override
  Future<void> stopFrames() async {}

  @override
  Future<String> takePicture() async {
    pictures++;
    return 'cache/completion$pictures.jpg';
  }

  @override
  Future<void> dispose() async => disposed = true;
}

final tinyJpeg = Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xD9]);
