import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_panic_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/data/sos_api.dart';
import 'package:citypulse_mobile/features/sos/data/sos_location.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_catalog.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_send_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_branch_tile.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_direct_dial_panel.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// The SOS screen (P4-05 R1–R3): panic hold (UNCLASSIFIED) and three branch
/// tiles with four sub-options each (2 taps). Reachable for every signed-in
/// citizen, whatever the KYC status (D6-3).
///
/// On open it asks for location (the system dialog; nothing waits on it) and
/// checks `GET /mine/active` in parallel: an active alert → its status
/// screen. The panic button works from the first frame.
class SosScreen extends ConsumerStatefulWidget {
  const new({super.key});

  /// Longest the re-attach check may take before it is ignored.
  static const activeCheckTimeout = Duration(seconds: 3);

  @override
  ConsumerState<SosScreen> createState() => _SosScreenState();
}

class _SosScreenState extends ConsumerState<SosScreen> {
  bool _locationOff = false;

  /// Stops the GPS warm-up (started once location is allowed).
  void Function()? _stopWarmUp;

  @override
  void dispose() {
    _stopWarmUp?.call();
    super.dispose();
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      ref.read(sosSendControllerProvider.notifier).resetIfDone();
      unawaited(_askLocation());
      unawaited(_reattach());
    });
  }

  Future<void> _askLocation() async {
    final granted = await ref.read(sosLocationPermissionProvider)();
    if (!mounted) return;
    if (!granted) return setState(() => _locationOff = true);
    // A fix from the last seconds for the hold; the platform cache may be old and far away.
    _stopWarmUp ??= ref.read(sosFixSourceProvider).warmUp();
  }

  Future<void> _reattach() async {
    try {
      final active = await ref.read(sosRepositoryProvider).mineActive().timeout(SosScreen.activeCheckTimeout);
      if (!mounted || active == null || ref.read(sosSendControllerProvider).busy) return;
      context.go(Routes.sosAlert(active.alert.id));
    } on Object {
      // Offline or slow: the SOS screen stays usable (a later POST /sos re-attaches with 200).
    }
  }

  void _send(SosBranch branch, [SosSubType? sub]) {
    unawaited(HapticFeedback.heavyImpact());
    unawaited(ref.read(sosSendControllerProvider.notifier).send(branch, sub));
  }

  Future<void> _pickSubType(SosBranch branch) async {
    final sub = await showModalBottomSheet<SosSubType>(
      context: context,
      showDragHandle: true,
      builder: (sheet) => SosSubTypeSheet(branch: branch, onPick: (s) => Navigator.of(sheet).pop(s)),
    );
    if (sub != null && mounted) _send(branch, sub);
  }

  @override
  Widget build(BuildContext context) {
    ref.listen(sosSendControllerProvider, (prev, next) {
      final receipt = next.receipt;
      if (next.phase == SosSendPhase.delivered && prev?.phase != SosSendPhase.delivered && receipt != null) {
        context.go(Routes.sosAlert(receipt.emergencyId));
      }
    });
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final send = ref.watch(sosSendControllerProvider);
    final dial = ref.read(dialerProvider);

    return Scaffold(
      appBar: AppBar(title: Text(l10n.sosTitle)),
      body: SafeArea(
        child: ListView(
          key: const ValueKey('sos-screen'),
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          children: [
            if (send.showDirectDial) ...[
              CpDirectDialPanel(onDial: (n) => unawaited(dial(n)), showCaption: send.busy),
              const SizedBox(height: CpSpace.s4),
            ],
            _SendLine(state: send),
            if (_locationOff && !send.showDirectDial) ...[
              Row(
                key: const ValueKey('sos-location-off'),
                children: [
                  Icon(PhosphorIcons.mapPin, color: c.warning, size: CpSize.iconMd),
                  const SizedBox(width: CpSpace.s2),
                  Expanded(
                    child: Text(l10n.sosLocationOff, style: CpText.of(CpType.body).copyWith(color: c.text)),
                  ),
                ],
              ),
              const SizedBox(height: CpSpace.s4),
            ],
            Text(l10n.sosIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
            const SizedBox(height: CpSpace.s4),
            Center(
              child: IgnorePointer(
                ignoring: send.busy,
                child: CpPanicButton(key: const ValueKey('sos-panic'), onTriggered: () => _send(SosBranch.unclassified)),
              ),
            ),
            const SizedBox(height: CpSpace.s2),
            Text(
              l10n.panicHoldHint,
              textAlign: TextAlign.center,
              style: CpText.of(CpType.body).copyWith(color: c.textMuted),
            ),
            const SizedBox(height: CpSpace.s6),
            for (final branch in SosBranch.tiles) ...[
              CpBranchTile(
                key: ValueKey('sos-branch-${branch.wire}'),
                branch: branch,
                onTap: send.busy ? null : () => unawaited(_pickSubType(branch)),
              ),
              const SizedBox(height: CpSpace.s3),
            ],
          ],
        ),
      ),
    );
  }
}

/// "Finding your location…" / "Sending your SOS…" / "Trying again in N s" / refusal.
class _SendLine extends StatelessWidget {
  const new({required this.state});

  final SosSendState state;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final text = switch (state.phase) {
      SosSendPhase.locating => l10n.sosLocating,
      SosSendPhase.waitingForFix => l10n.sosWaitingForFix,
      SosSendPhase.sending when state.retryWaitSeconds != null => '${l10n.sosSending} ${l10n.sosRetryingIn(state.retryWaitSeconds!)}',
      SosSendPhase.sending => l10n.sosSending,
      SosSendPhase.rejected => state.problem?.title == null ? l10n.sosRejected : '${l10n.sosRejected} (${state.problem!.title})',
      SosSendPhase.idle || SosSendPhase.delivered => null,
    };
    if (text == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s4),
      child: Semantics(
        liveRegion: true,
        child: Row(
          key: ValueKey('sos-send-${state.phase.name}'),
          children: [
            if (state.busy) ...[
              SizedBox.square(
                dimension: CpSize.iconMd,
                child: CircularProgressIndicator(strokeWidth: 2, color: c.emergency),
              ),
              const SizedBox(width: CpSpace.s3),
            ],
            Expanded(
              child: Text(text, style: CpText.of(CpType.bodyLg).copyWith(color: c.text)),
            ),
          ],
        ),
      ),
    );
  }
}
