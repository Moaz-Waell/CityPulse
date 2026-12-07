import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_receipt_tracker.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/receipt_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/report_messages.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/report/receipt/:receiptId` (P3-03 R6): polls the receipt while open.
/// ACCEPTED / MERGED → "View report"; FAILED → plain text per
/// `failure_code` + "Try again"; `404` → "Check My reports".
class ReceiptScreen extends ConsumerWidget {
  const new({required this.receiptId, super.key});

  final String receiptId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final view = ref.watch(receiptControllerProvider(receiptId));
    ref.listen(receiptControllerProvider(receiptId).select((v) => v.status), (_, status) {
      if (status == ReceiptStatus.accepted || status == ReceiptStatus.merged) {
        ref.read(reportFlowControllerProvider.notifier).forgetSubmitted();
      }
    });
    final receipt = view.receipt;
    final ticketId = receipt?.ticketId;

    final List<Widget> body;
    if (view.gone) {
      body = [
        _Message(key: const Key('receipt.gone'), icon: PhosphorIconsRegular.listBullets, text: l10n.receiptGone),
        CpButton(
          key: const Key('receipt.myReports'),
          label: l10n.receiptCheckMyReports,
          expand: true,
          onPressed: () => context.go(Routes.tickets),
        ),
      ];
    } else {
      body = [
        CpReceiptTracker(status: ReportMessages.receiptStatus(view.status), receiptId: receiptId),
        const SizedBox(height: CpSpace.s4),
        ...switch (view.status) {
          ReceiptStatus.queued => [
            _Message(
              key: const Key('receipt.queued'),
              icon: PhosphorIconsRegular.hourglassMedium,
              text: view.timedOut ? l10n.receiptStillQueued : l10n.receiptQueuedHelp,
            ),
            if (view.timedOut)
              CpButton(
                key: const Key('receipt.myReports'),
                label: l10n.receiptCheckMyReports,
                variant: CpButtonVariant.secondary,
                expand: true,
                onPressed: () => context.go(Routes.tickets),
              ),
          ],
          ReceiptStatus.accepted || ReceiptStatus.merged => [
            _Message(
              key: const Key('receipt.done'),
              icon: view.status == ReceiptStatus.merged ? PhosphorIconsRegular.arrowFatUp : PhosphorIconsRegular.checkCircle,
              text: view.status == ReceiptStatus.merged
                  ? l10n.receiptMergedHelp(ticketId == null ? '' : ticketRef(ticketId))
                  : l10n.receiptAcceptedHelp(ticketId == null ? '' : ticketRef(ticketId)),
            ),
            if (ticketId != null)
              CpButton(
                key: const Key('receipt.viewReport'),
                label: l10n.receiptViewReport,
                expand: true,
                onPressed: () => context.go(Routes.ticket(ticketId)),
              ),
          ],
          ReceiptStatus.failed => [
            _Message(
              key: const Key('receipt.failed'),
              icon: PhosphorIconsRegular.warningCircle,
              text: ReportMessages.failure(l10n, receipt?.failureCode),
              danger: true,
            ),
            CpButton(
              key: const Key('receipt.tryAgain'),
              label: l10n.tryAgain,
              icon: PhosphorIconsRegular.arrowClockwise,
              expand: true,
              onPressed: () {
                ref.read(reportFlowControllerProvider.notifier).retryAfterFailure(receipt?.failureCode);
                context.go(Routes.report);
              },
            ),
          ],
        },
      ];
    }

    return PopScope(
      canPop: false,
      // The finished flow is not underneath: system back goes home.
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) context.go(Routes.home);
      },
      child: Scaffold(
        appBar: AppBar(
          automaticallyImplyLeading: false,
          title: Text(l10n.receiptTitle),
          actions: [
            IconButton(
              key: const Key('receipt.close'),
              tooltip: MaterialLocalizations.of(context).closeButtonTooltip,
              icon: const Icon(PhosphorIconsRegular.x),
              onPressed: () => context.go(Routes.home),
            ),
          ],
        ),
        body: SafeArea(
          child: ListView(
            padding: const EdgeInsetsDirectional.all(CpSpace.s4),
            children: [
              for (final w in body)
                Padding(
                  padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
                  child: w,
                ),
              if (!view.finished && view.error != null)
                Text(
                  l10n.receiptPollError,
                  key: const Key('receipt.pollError'),
                  style: CpText.of(CpType.caption).copyWith(color: c.textMuted),
                ),
            ],
          ),
        ),
        bottomNavigationBar: SafeArea(child: CpSosBar(onPressed: () => context.push(Routes.sos))),
      ),
    );
  }
}

class _Message extends StatelessWidget {
  const new({required this.icon, required this.text, super.key, this.danger = false});

  final IconData icon;
  final String text;
  final bool danger;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Semantics(
      liveRegion: true,
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Icon(icon, size: CpSize.iconLg, color: danger ? c.danger : c.primary),
          const SizedBox(width: CpSpace.s3),
          Expanded(
            child: Text(text, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
          ),
        ],
      ),
    );
  }
}
