import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map_pin.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/categories_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/controllers/work_order_detail_controller.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/crew_messages.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/widgets/crew_problem_view.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:intl/intl.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';
import 'package:url_launcher/url_launcher.dart';

/// The detail map (a platform view; tests replace it).
final crewMapBuilderProvider = Provider<Widget Function(BuildContext context, WorkSite site)>(
  (ref) =>
      (context, site) => IgnorePointer(child: CpMap(center: LatLng(site.lat, site.lng), zoom: 16)),
);

/// Opens a `geo:` intent; `false` when no app took it.
final crewGeoLauncherProvider = Provider<Future<bool> Function(Uri uri)>(
  (ref) =>
      (uri) => launchUrl(uri, mode: LaunchMode.externalApplication),
);

/// `/crew/work-orders/:workOrderId` (P5-03 R2, R6): map + pin, landmark,
/// reported photos, history, and one primary action by `ticket_status`.
class WorkOrderDetailScreen extends ConsumerWidget {
  const new({required this.workOrderId, super.key});

  final String workOrderId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final s = ref.watch(workOrderDetailProvider(workOrderId));
    final order = s.order;

    final Widget body;
    if (s.notAssigned) {
      body = Center(
        child: CpEmptyState(
          key: const Key('workOrder.notAssigned'),
          icon: PhosphorIconsRegular.wrench,
          title: l10n.workOrderNotAssigned,
          help: l10n.workOrderNotAssignedHelp,
          actionLabel: l10n.workOrderBackToList,
          onAction: () => context.go(Routes.crew),
        ),
      );
    } else if (order == null && s.problem != null) {
      body = Center(
        child: CrewProblemView(
          problem: s.problem!,
          onRetry: () => unawaited(ref.read(workOrderDetailProvider(workOrderId).notifier).load()),
        ),
      );
    } else if (order == null) {
      body = const Center(child: CircularProgressIndicator());
    } else {
      body = _Detail(workOrderId: workOrderId, state: s);
    }
    return Scaffold(
      appBar: AppBar(title: Text(order?.ticketRef ?? l10n.workOrderTitle)),
      body: body,
    );
  }
}

class _Detail extends ConsumerWidget {
  const new({required this.workOrderId, required this.state});

  final String workOrderId;
  final WorkOrderDetailState state;

  Future<void> _act(BuildContext context, WidgetRef ref) async {
    final l10n = AppLocalizations.of(context);
    if (state.action == CrewAction.complete) {
      context.go(Routes.crewCompletion(workOrderId));
      return;
    }
    final event = await ref.read(workOrderDetailProvider(workOrderId).notifier).act();
    if (!context.mounted) return;
    switch (event) {
      case DetailEvent.changed:
        CpToast.show(context, l10n.workOrderStatusUpdated, tone: CpToastTone.success);
      case DetailEvent.conflictRefreshed:
        CpToast.show(context, l10n.workOrderChanged, tone: CpToastTone.warning);
      case DetailEvent.failed:
        final p = ref.read(workOrderDetailProvider(workOrderId)).problem;
        CpToast.show(context, p == null ? l10n.errorUnexpected : CrewMessages.problem(l10n, p), tone: CpToastTone.error);
      case DetailEvent.notAssigned || DetailEvent.none:
        break;
    }
  }

  Future<void> _openMaps(BuildContext context, WidgetRef ref, WorkSite site) async {
    final l10n = AppLocalizations.of(context);
    final uri = Uri.parse('geo:${site.lat},${site.lng}?q=${site.lat},${site.lng}');
    var opened = false;
    try {
      opened = await ref.read(crewGeoLauncherProvider)(uri);
    } on Object catch (e) {
      AppLog.info('crew: maps intent failed (${e.runtimeType})');
    }
    if (!opened && context.mounted) CpToast.show(context, l10n.workOrderMapsUnavailable, tone: CpToastTone.warning);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final order = state.order!;
    final ticket = state.ticket;
    final site = order.location ?? ticket?.location;
    final status = ReportMessages.ticketStatus(order.ticketStatus);
    final categories = ref.watch(civicCategoriesProvider).value;
    CivicCategory? category;
    for (final cat in categories ?? const <CivicCategory>[]) {
      if (cat.id == (order.categoryId ?? ticket?.categoryId)) category = cat;
    }
    final landmark = order.landmarkText ?? ticket?.landmarkText;
    final photos = ticket?.initialPhotos ?? const <CrewPhoto>[];
    final mapBuilder = ref.watch(crewMapBuilderProvider);
    final locale = Localizations.localeOf(context).toLanguageTag();

    final actionLabel = switch (state.action) {
      CrewAction.startTravel => l10n.workOrderStartTravel,
      CrewAction.startWork => l10n.workOrderStartWork,
      CrewAction.complete => l10n.workOrderComplete,
      CrewAction.none => null,
    };
    final actionIcon = switch (state.action) {
      CrewAction.startTravel => PhosphorIconsRegular.navigationArrow,
      CrewAction.startWork => PhosphorIconsRegular.wrench,
      _ => PhosphorIconsRegular.camera,
    };

    return Column(
      children: [
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => ref.read(workOrderDetailProvider(workOrderId).notifier).reload(),
            child: ListView(
              key: const Key('workOrder.detail'),
              padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s4),
              children: [
                if (site != null)
                  SizedBox(
                    height: CpSpace.s16 * 3,
                    child: Stack(
                      children: [
                        Positioned.fill(child: mapBuilder(context, site)),
                        Center(child: CpMapPin.civic(group: CpPinGroup.forStatus(status))),
                      ],
                    ),
                  ),
                Padding(
                  padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s4, CpSpace.s4, CpSpace.s0),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        children: [
                          Icon(ReportMessages.categoryIcon(category?.code ?? ''), size: CpSize.iconMd, color: c.text),
                          const SizedBox(width: CpSpace.s2),
                          Expanded(
                            child: Text(
                              category == null ? l10n.ticketsCategoryUnknown : ReportMessages.category(l10n, category),
                              style: CpText.of(CpType.h3).copyWith(color: c.text),
                            ),
                          ),
                          CpStatusBadge(status, key: const Key('workOrder.status')),
                        ],
                      ),
                      const SizedBox(height: CpSpace.s2),
                      Text(order.ticketRef, style: CpText.mono().copyWith(color: c.textMuted)),
                      if (order.distanceM != null) ...[
                        const SizedBox(height: CpSpace.s1),
                        Text(
                          l10n.workOrderDistanceAway(CrewMessages.distance(l10n, order.distanceM)),
                          style: CpText.of(CpType.body).tabular.copyWith(color: c.textMuted),
                        ),
                      ],
                      if (landmark != null && landmark.isNotEmpty) ...[
                        const SizedBox(height: CpSpace.s3),
                        Row(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Icon(PhosphorIconsRegular.mapPinLine, size: CpSize.iconMd, color: c.textMuted),
                            const SizedBox(width: CpSpace.s2),
                            Expanded(
                              child: Text(landmark, style: CpText.of(CpType.body).copyWith(color: c.text)),
                            ),
                          ],
                        ),
                      ],
                      if (site != null) ...[
                        const SizedBox(height: CpSpace.s3),
                        CpButton(
                          key: const Key('workOrder.openMaps'),
                          label: l10n.workOrderOpenInMaps,
                          icon: PhosphorIconsRegular.mapTrifold,
                          variant: CpButtonVariant.secondary,
                          onPressed: () => unawaited(_openMaps(context, ref, site)),
                        ),
                      ],
                      const SizedBox(height: CpSpace.s4),
                      Text(l10n.workOrderPhotos, style: CpText.of(CpType.h3).copyWith(color: c.text)),
                      const SizedBox(height: CpSpace.s2),
                    ],
                  ),
                ),
                if (ticket == null)
                  const Padding(padding: EdgeInsetsDirectional.all(CpSpace.s4), child: LinearProgressIndicator())
                else if (photos.isEmpty)
                  Padding(
                    padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
                    child: Text(l10n.workOrderNoPhotos, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
                  )
                else
                  SizedBox(
                    height: CpSpace.s16 * 2,
                    child: ListView.separated(
                      key: const Key('workOrder.photos'),
                      scrollDirection: Axis.horizontal,
                      padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4),
                      itemCount: photos.length,
                      separatorBuilder: (_, _) => const SizedBox(width: CpSpace.s2),
                      itemBuilder: (context, i) => Semantics(
                        image: true,
                        label: l10n.workOrderPhotoLabel(i + 1),
                        child: ClipRRect(
                          borderRadius: BorderRadius.circular(CpRadius.md),
                          child: AspectRatio(
                            aspectRatio: 4 / 3,
                            child: Image.network(
                              photos[i].url,
                              fit: BoxFit.cover,
                              errorBuilder: (context, error, stack) => ColoredBox(
                                color: c.surfaceSunken,
                                child: Icon(PhosphorIconsRegular.imageBroken, color: c.textMuted),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                  ),
                if (ticket != null && ticket.history.isNotEmpty)
                  Padding(
                    padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s4, CpSpace.s4, CpSpace.s0),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(l10n.workOrderHistory, style: CpText.of(CpType.h3).copyWith(color: c.text)),
                        const SizedBox(height: CpSpace.s2),
                        for (final h in ticket.history.reversed)
                          Padding(
                            padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s2),
                            child: Row(
                              children: [
                                CpStatusBadge(ReportMessages.ticketStatus(h.toStatus)),
                                const SizedBox(width: CpSpace.s2),
                                Expanded(
                                  child: Text(
                                    DateFormat.yMMMd(locale).add_Hm().format(h.changedAt.toLocal()),
                                    style: CpText.of(CpType.body).tabular.copyWith(color: c.textMuted),
                                  ),
                                ),
                              ],
                            ),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        SafeArea(
          top: false,
          child: Padding(
            padding: const EdgeInsetsDirectional.all(CpSpace.s4),
            child: actionLabel == null
                ? Text(l10n.workOrderNoAction, style: CpText.of(CpType.body).copyWith(color: c.textMuted))
                : CpButton(
                    key: const Key('workOrder.action'),
                    label: state.waiting == null ? actionLabel : l10n.crewWaitSeconds(state.waiting!.inSeconds),
                    icon: actionIcon,
                    expand: true,
                    loading: state.acting,
                    onPressed: state.acting ? null : () => unawaited(_act(context, ref)),
                  ),
          ),
        ),
      ],
    );
  }
}
