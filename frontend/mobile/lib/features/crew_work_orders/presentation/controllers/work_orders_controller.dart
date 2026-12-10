import 'dart:async';

import 'package:citypulse_mobile/core/location/geo_point.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'work_orders_controller.g.dart';

@immutable
class CrewListState {
  const new({this.items, this.problem, this.loading = false, this.position});

  /// `null` until the first answer.
  final List<WorkOrder>? items;

  /// The last refresh failed (the last [items] stay on screen).
  final Problem? problem;
  final bool loading;

  /// The fix the list was ordered by (`null` = ordered by `assigned_at`).
  final GeoPoint? position;

  WorkOrder? byId(String id) {
    for (final w in items ?? const <WorkOrder>[]) {
      if (w.id == id) return w;
    }
    return null;
  }
}

/// `/crew` (P5-03 R1): `GET /work-orders/mine` with the current position;
/// without a fix, without `lat`/`lng` (ordered by `assigned_at`).
@riverpod
class CrewWorkOrders extends _$CrewWorkOrders {
  Future<void>? _inFlight;
  bool _askedAccess = false;

  @override
  CrewListState build() {
    _inFlight = null;
    _askedAccess = false;
    unawaited(Future.microtask(refresh));
    return const CrewListState(loading: true);
  }

  /// Open, pull-to-refresh and the 30 s timer. Concurrent calls share one request.
  Future<void> refresh() => _inFlight ??= _load().whenComplete(() => _inFlight = null);

  /// Completes when the first load (or the one in flight) is done.
  Future<void> settled() async {
    final pending = _inFlight;
    if (pending != null) {
      await pending;
    } else if (state.items == null && state.problem == null) {
      await refresh();
    }
  }

  Future<void> _load() async {
    if (!ref.mounted) return;
    state = CrewListState(items: state.items, position: state.position, loading: true);
    final position = await _position();
    try {
      final items = await ref.read(workOrdersRepositoryProvider).mine(lat: position?.lat, lng: position?.lng);
      if (ref.mounted) state = CrewListState(items: items, position: position);
    } on Problem catch (p) {
      if (ref.mounted) state = CrewListState(items: state.items, position: state.position, problem: p);
    }
  }

  Future<GeoPoint?> _position() async {
    final positions = ref.read(crewPositionsProvider);
    try {
      if (!_askedAccess) {
        _askedAccess = true;
        if (!await positions.ensureAccess()) return null;
      }
      return await positions.currentFix();
    } on Object catch (e) {
      AppLog.info('crew: no fix for the list (${e.runtimeType})');
      return null;
    }
  }

  /// A completed work order leaves the list at once.
  void remove(String workOrderId) {
    final items = state.items;
    if (items == null) return;
    state = CrewListState(items: items.where((w) => w.id != workOrderId).toList(), position: state.position);
  }

  /// A status change seen on the detail screen.
  void replace(WorkOrder order) {
    final items = state.items;
    if (items == null) return;
    state = CrewListState(items: items.map((w) => w.id == order.id ? order : w).toList(), position: state.position, problem: state.problem);
  }
}
