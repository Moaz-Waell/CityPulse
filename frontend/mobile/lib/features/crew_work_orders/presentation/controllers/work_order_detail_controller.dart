import 'dart:async';

import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/data/work_orders_api.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_orders_repository.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/crew_providers.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_orders_controller.dart';
import 'package:meta/meta.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'work_order_detail_controller.g.dart';

@immutable
class WorkOrderDetailState {
  const new({this.order, this.ticket, this.loading = false, this.acting = false, this.problem, this.notAssigned = false, this.waiting});

  final WorkOrder? order;
  final CrewTicket? ticket;
  final bool loading;

  /// A status action is on its way (the button shows a spinner).
  final bool acting;
  final Problem? problem;

  /// `403 NOT_ASSIGNED_CREW`, or the id is not in `mine` (R2, R6).
  final bool notAssigned;

  /// §18 wait before a resend.
  final Duration? waiting;

  CrewAction get action => order == null ? CrewAction.none : primaryActionFor(order!.ticketStatus);

  WorkOrderDetailState copyWith({
    WorkOrder? order,
    CrewTicket? ticket,
    bool? loading,
    bool? acting,
    Problem? problem,
    bool clearProblem = false,
    bool? notAssigned,
    Duration? waiting,
    bool clearWaiting = false,
  }) => WorkOrderDetailState(
    order: order ?? this.order,
    ticket: ticket ?? this.ticket,
    loading: loading ?? this.loading,
    acting: acting ?? this.acting,
    problem: clearProblem ? null : (problem ?? this.problem),
    notAssigned: notAssigned ?? this.notAssigned,
    waiting: clearWaiting ? null : (waiting ?? this.waiting),
  );
}

/// What a status action did, for the screen's toast / navigation.
enum DetailEvent { changed, conflictRefreshed, notAssigned, failed, none }

/// `/crew/work-orders/:workOrderId` (P5-03 R2, R6): the work order from the
/// list (or `mine` again on a cold start from a push) + `GET /tickets/{id}`.
@riverpod
class WorkOrderDetail extends _$WorkOrderDetail {
  @override
  WorkOrderDetailState build(String workOrderId) {
    // The list is the one source of work orders: keep it alive while open.
    ref.listen(crewWorkOrdersProvider, (_, _) {});
    unawaited(Future.microtask(load));
    return const WorkOrderDetailState(loading: true);
  }

  WorkOrdersRepository get _repo => ref.read(workOrdersRepositoryProvider);

  CrewWorkOrders get _list => ref.read(crewWorkOrdersProvider.notifier);

  /// The list's copy of the work order. Not in a settled list (cold start
  /// from a push, or [fresh]) → one more `mine`; still missing → "no longer
  /// assigned" (R6).
  Future<void> load({bool fresh = false}) async {
    if (!ref.mounted) return;
    state = state.copyWith(loading: true, clearProblem: true);
    if (fresh) {
      await _list.refresh();
    } else {
      await _list.settled();
    }
    if (!ref.mounted) return;
    var order = ref.read(crewWorkOrdersProvider).byId(workOrderId);
    if (order == null && !fresh) {
      await _list.refresh();
      if (!ref.mounted) return;
      order = ref.read(crewWorkOrdersProvider).byId(workOrderId);
    }
    final list = ref.read(crewWorkOrdersProvider);
    if (order == null) {
      state = list.problem != null && list.items == null
          ? state.copyWith(loading: false, problem: list.problem)
          : const WorkOrderDetailState(notAssigned: true);
      return;
    }
    state = state.copyWith(order: order);
    try {
      final ticket = await _repo.ticket(order.ticketId);
      if (ref.mounted) state = state.copyWith(ticket: ticket, loading: false);
    } on Problem catch (p) {
      if (!ref.mounted) return;
      if (p.code == CrewProblemCodes.notAssignedCrew || p.code == CrewProblemCodes.ticketNotFound || p.status == 404) {
        state = const WorkOrderDetailState(notAssigned: true);
      } else {
        state = state.copyWith(loading: false, problem: p);
      }
    }
  }

  /// Reload the work order (fresh `mine`) and the ticket.
  Future<void> reload() => load(fresh: true);

  /// Start travel / Start work (Complete opens the camera screen instead).
  Future<DetailEvent> act() async {
    final order = state.order;
    if (order == null || state.acting) return DetailEvent.none;
    final action = switch (state.action) {
      CrewAction.startTravel => WorkOrderStatusAction.startTravel,
      CrewAction.startWork => WorkOrderStatusAction.startWork,
      _ => null,
    };
    if (action == null) return DetailEvent.none;
    state = state.copyWith(acting: true, clearProblem: true);
    final flow = StatusActionFlow(
      _repo,
      sleep: ref.read(crewSleepProvider),
      onWait: (d) {
        if (ref.mounted) state = state.copyWith(waiting: d);
      },
    );
    final outcome = await flow.run(order.id, action);
    if (!ref.mounted) return DetailEvent.none;
    state = state.copyWith(acting: false, clearWaiting: true);
    switch (outcome) {
      case StatusChanged(order: final out?):
        final merged = order.mergeOut(out);
        state = state.copyWith(order: merged);
        _list.replace(merged);
        try {
          final ticket = await _repo.ticket(order.ticketId);
          if (ref.mounted) state = state.copyWith(ticket: ticket);
        } on Problem {
          // The status is shown from the work order; history catches up later.
        }
        return DetailEvent.changed;
      case StatusChanged():
        await reload();
        return DetailEvent.changed;
      case StatusConflict():
        await reload();
        return DetailEvent.conflictRefreshed;
      case StatusNotAssigned():
        state = const WorkOrderDetailState(notAssigned: true);
        return DetailEvent.notAssigned;
      case StatusFailed(:final problem):
        state = state.copyWith(problem: problem);
        return DetailEvent.failed;
    }
  }
}
