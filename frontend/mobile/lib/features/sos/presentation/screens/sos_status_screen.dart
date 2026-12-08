import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_alert_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_send_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_direct_dial_panel.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_incoming_call_sheet.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_sos_status.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/sos/alert/:alertId` (P4-05 R4–R6): `CpSosStatus` with the incoming-call
/// sheet over it. Back goes home (the guard sends an unverified citizen to
/// onboarding); tracking keeps running in the background.
class SosStatusScreen extends ConsumerStatefulWidget {
  const new({required this.alertId, super.key});

  final String alertId;

  @override
  ConsumerState<SosStatusScreen> createState() => _SosStatusScreenState();
}

class _SosStatusScreenState extends ConsumerState<SosStatusScreen> {
  late final AppLifecycleListener _lifecycle;

  @override
  void initState() {
    super.initState();
    // Back from the app switcher: read the alert again (R5).
    _lifecycle = AppLifecycleListener(onResume: () => unawaited(_controller.refresh()));
  }

  @override
  void dispose() {
    _lifecycle.dispose();
    super.dispose();
  }

  SosAlertController get _controller => ref.read(sosAlertControllerProvider(widget.alertId).notifier);

  void _home() => context.go(Routes.home);

  Future<void> _confirmCancel() async {
    final l10n = AppLocalizations.of(context);
    final yes = await showDialog<bool>(
      context: context,
      builder: (dialog) => AlertDialog(
        title: Text(l10n.sosCancelConfirmTitle),
        content: Text(l10n.sosCancelConfirmBody),
        actions: [
          CpButton(
            key: const ValueKey('sos-cancel-keep'),
            label: l10n.sosCancelKeep,
            variant: CpButtonVariant.ghost,
            onPressed: () => Navigator.of(dialog).pop(false),
          ),
          CpButton(
            key: const ValueKey('sos-cancel-confirm'),
            label: l10n.sosCancel,
            variant: CpButtonVariant.danger,
            filled: true,
            onPressed: () => Navigator.of(dialog).pop(true),
          ),
        ],
      ),
    );
    if (yes ?? false) await _controller.cancel();
  }

  void _openDirectDial() {
    final dial = ref.read(dialerProvider);
    showModalBottomSheet<void>(
      context: context,
      showDragHandle: true,
      builder: (_) => SafeArea(
        child: Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          child: CpDirectDialPanel(onDial: (n) => unawaited(dial(n)), showCaption: false),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final provider = sosAlertControllerProvider(widget.alertId);
    ref.listen(provider.select((s) => s.reattachTo), (_, next) {
      if (next != null && next != widget.alertId) context.go(Routes.sosAlert(next));
    });
    final state = ref.watch(provider);
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final call = state.call;

    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (didPop, _) {
        if (!didPop) _home();
      },
      child: Scaffold(
        appBar: AppBar(
          title: Text(l10n.sosStatusTitle),
          leading: IconButton(
            key: const ValueKey('sos-status-back'),
            tooltip: l10n.sosBackHome,
            // Phosphor icons mirror themselves in RTL (matchTextDirection).
            icon: const Icon(PhosphorIcons.arrowLeft),
            onPressed: _home,
          ),
          actions: [
            IconButton(
              key: const ValueKey('direct-dial-open'),
              tooltip: l10n.directDialOpen,
              icon: Icon(PhosphorIcons.phoneCall, color: c.emergency),
              onPressed: _openDirectDial,
            ),
          ],
        ),
        body: Stack(
          children: [
            SafeArea(
              child: CpSosStatus(
                state: state,
                onCancel: () => unawaited(_confirmCancel()),
                onRecord: () => unawaited(_controller.recordVoiceNote()),
                onRetryVoice: () => unawaited(_controller.retryVoiceNote()),
                onHome: _home,
              ),
            ),
            // The call sheet is never hidden by the status screen (DS §6).
            if (call.active) ...[
              Positioned.fill(child: ModalBarrier(color: c.text.withValues(alpha: 0.32))),
              Align(
                alignment: AlignmentDirectional.bottomCenter,
                child: CpIncomingCallSheet(
                  call: call,
                  onAnswer: () => unawaited(_controller.answerCall()),
                  onDecline: () => unawaited(_controller.declineCall()),
                  onHangUp: () => unawaited(_controller.hangUp()),
                  onMute: () => unawaited(_controller.toggleMute()),
                  onSpeaker: () => unawaited(_controller.toggleSpeaker()),
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
