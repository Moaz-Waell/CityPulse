import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/auth/session_controller.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/crew_providers.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_orders_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/cp_work_order_card.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/crew_problem_view.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/crew` (P5-03 R1): the crew's ACTIVE work orders, nearest first.
/// Refreshes on open, on pull-to-refresh, and every 30 s while this route
/// is the visible one and the app is in the foreground.
class CrewHomeScreen extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<CrewHomeScreen> createState() => _CrewHomeScreenState();
}

class _CrewHomeScreenState extends ConsumerState<CrewHomeScreen> with WidgetsBindingObserver {
  Timer? _timer;
  bool _resumed = true;
  bool _wasCurrent = true;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _timer = Timer.periodic(ref.read(crewRefreshIntervalProvider), (_) => _tick());
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final resumed = state == AppLifecycleState.resumed;
    if (resumed && !_resumed && _isCurrent) unawaited(_refresh());
    _resumed = resumed;
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    // Back on top (e.g. after a completion): refresh once.
    final current = _isCurrent;
    if (current && !_wasCurrent) unawaited(Future.microtask(_refresh));
    _wasCurrent = current;
  }

  bool get _isCurrent => ModalRoute.of(context)?.isCurrent ?? true;

  void _tick() {
    if (mounted && _resumed && _isCurrent) unawaited(_refresh());
  }

  Future<void> _refresh() => ref.read(crewWorkOrdersProvider.notifier).refresh();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final list = ref.watch(crewWorkOrdersProvider);
    final categories = ref.watch(civicCategoriesProvider).value;
    final items = list.items;

    final Widget body;
    if (items == null && list.problem != null) {
      body = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [CrewProblemView(problem: list.problem!, onRetry: () => unawaited(_refresh()))],
      );
    } else if (items == null) {
      body = const Center(child: CircularProgressIndicator());
    } else if (items.isEmpty) {
      body = ListView(
        physics: const AlwaysScrollableScrollPhysics(),
        children: [
          const SizedBox(height: CpSpace.s16),
          CpEmptyState(
            key: const Key('crew.empty'),
            icon: PhosphorIconsRegular.wrench,
            title: l10n.crewEmptyTitle,
            help: l10n.crewEmptyHelp,
          ),
        ],
      );
    } else {
      body = ListView.separated(
        key: const Key('crew.list'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsetsDirectional.all(CpSpace.s4),
        itemCount: items.length + (list.problem == null ? 0 : 1),
        separatorBuilder: (_, _) => const SizedBox(height: CpSpace.s3),
        itemBuilder: (context, i) {
          if (list.problem != null && i == 0) {
            return Text(
              l10n.crewRefreshFailed,
              key: const Key('crew.refreshFailed'),
              style: CpText.of(CpType.body).copyWith(color: c.warning),
            );
          }
          final order = items[i - (list.problem == null ? 0 : 1)];
          return _card(context, order, categories);
        },
      );
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.crewTitle),
        actions: [
          IconButton(
            tooltip: l10n.signOut,
            icon: const Icon(PhosphorIconsRegular.signOut),
            onPressed: () => ref.read(sessionControllerProvider.notifier).signOut(),
          ),
        ],
      ),
      body: RefreshIndicator(onRefresh: _refresh, child: body),
    );
  }

  Widget _card(BuildContext context, WorkOrder order, List<CivicCategory>? categories) {
    final l10n = AppLocalizations.of(context);
    CivicCategory? category;
    for (final cat in categories ?? const <CivicCategory>[]) {
      if (cat.id == order.categoryId) category = cat;
    }
    return CpWorkOrderCard(
      key: Key('workOrder.card.${order.id}'),
      order: order,
      categoryName: category == null ? l10n.ticketsCategoryUnknown : ReportMessages.category(l10n, category),
      categoryIcon: ReportMessages.categoryIcon(category?.code ?? ''),
      status: ReportMessages.ticketStatus(order.ticketStatus),
      onTap: () => context.go(Routes.crewWorkOrder(order.id)),
    );
  }
}
