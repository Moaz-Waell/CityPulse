import 'dart:async';

import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Width of the hold-progress ring drawn around the 168 dp circle.
const double _ringGap = CpSpace.s3;

/// 168 dp red circle, "Immediate SOS / Unsure" (DESIGN_SYSTEM §6).
///
/// **Press-and-hold 1 s** (`CpMotion.holdToSend`) with a progress ring to
/// fire [onTriggered] — prevents pocket triggers. Haptic tick at the start of
/// the hold and on trigger. Releasing early cancels. Callback only: this
/// widget never touches the network.
class CpPanicButton extends StatefulWidget {
  const new({required this.onTriggered, super.key, this.holdDuration = CpMotion.holdToSend});

  final VoidCallback onTriggered;
  final Duration holdDuration;

  @override
  State<CpPanicButton> createState() => _CpPanicButtonState();
}

class _CpPanicButtonState extends State<CpPanicButton> with SingleTickerProviderStateMixin {
  late final AnimationController _hold = AnimationController(vsync: this, duration: widget.holdDuration)..addStatusListener(_onStatus);

  void _onStatus(AnimationStatus status) {
    if (status == AnimationStatus.completed) {
      unawaited(HapticFeedback.heavyImpact());
      widget.onTriggered();
      _hold.reset();
    }
  }

  void _start() {
    unawaited(HapticFeedback.selectionClick());
    _hold.forward(from: 0);
  }

  void _cancel() {
    if (_hold.isAnimating) _hold.reverse();
  }

  @override
  void dispose() {
    _hold.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    const outer = CpSize.panicButtonDiameter + 2 * _ringGap;

    return Semantics(
      button: true,
      label: '${l10n.panicTitle}. ${l10n.panicSubtitle}',
      hint: l10n.panicHoldHint,
      excludeSemantics: true,
      child: Listener(
        onPointerDown: (_) => _start(),
        onPointerUp: (_) => _cancel(),
        onPointerCancel: (_) => _cancel(),
        child: SizedBox.square(
          dimension: outer,
          child: Stack(
            alignment: Alignment.center,
            children: [
              SizedBox.square(
                dimension: outer,
                child: AnimatedBuilder(
                  animation: _hold,
                  builder: (context, _) => CircularProgressIndicator(
                    value: _hold.value,
                    strokeWidth: CpSpace.s1,
                    color: c.emergency,
                    backgroundColor: _hold.value == 0 ? c.bg.withValues(alpha: 0) : c.emergencySubtle,
                  ),
                ),
              ),
              Container(
                key: const ValueKey('cp-panic-circle'),
                width: CpSize.panicButtonDiameter,
                height: CpSize.panicButtonDiameter,
                decoration: BoxDecoration(color: c.emergency, shape: BoxShape.circle),
                child: Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Icon(PhosphorIconsFill.siren, color: c.onEmergency, size: CpSpace.s10),
                    const SizedBox(height: CpSpace.s2),
                    Text(
                      l10n.panicTitle,
                      textAlign: TextAlign.center,
                      style: CpText.of(CpType.h3).copyWith(color: c.onEmergency),
                    ),
                    Text(
                      l10n.panicSubtitle,
                      textAlign: TextAlign.center,
                      style: CpText.of(CpType.label).copyWith(color: c.onEmergency),
                    ),
                  ],
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}
