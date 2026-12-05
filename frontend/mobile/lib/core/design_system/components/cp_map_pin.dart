import 'dart:math' as math;

import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// Civic pin colour groups (DESIGN_SYSTEM §6 `CpMapPin`).
enum CpPinGroup {
  open(CpPalette.blue600),
  inWork(CpPalette.amber500),
  fixed(CpPalette.green600),
  disputed(CpPalette.orange600),
  closed(CpPalette.ink400);

  new(this.color);

  final Color color;

  /// Maps a civic ticket status to its pin group.
  static CpPinGroup forStatus(CpStatus status) => switch (status) {
    CpStatus.submitted || CpStatus.triaged || CpStatus.reopened => open,
    CpStatus.assigned || CpStatus.enRoute || CpStatus.inProgress => inWork,
    CpStatus.resolved || CpStatus.closedVerified => fixed,
    CpStatus.disputedEscalated => disputed,
    _ => closed,
  };
}

const double _pinSize = CpSpace.s8;
const double _selectedScale = 1.2;
const double _outlineWidth = 2;

/// Map marker widget. Civic pins are coloured by status group; emergency
/// markers are a red circle + branch glyph. `RECEIVED` pulses (1.2 s, the only
/// looping animation; static thick ring under reduced motion). Signal lost =
/// grey marker + dashed amber ring. Selected = 1.2× with a 2 px surface outline.
class CpMapPin extends StatelessWidget {
  const new civic({required CpPinGroup this.group, super.key, this.selected = false}) : branch = null, received = false, signalLost = false;

  const new emergency({required CpBranchKind this.branch, super.key, this.received = false, this.signalLost = false, this.selected = false})
    : group = null;

  final CpPinGroup? group;
  final CpBranchKind? branch;
  final bool received;
  final bool signalLost;
  final bool selected;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final isEmergency = branch != null;
    final fill = signalLost
        ? CpPalette.ink400
        : isEmergency
        ? c.emergency
        : group!.color;
    final glyph = isEmergency ? branch!.icon : PhosphorIconsFill.mapPin;

    Widget pin = Container(
      width: _pinSize,
      height: _pinSize,
      decoration: BoxDecoration(
        color: fill,
        shape: BoxShape.circle,
        border: selected ? Border.all(color: c.surface, width: _outlineWidth) : null,
      ),
      child: Icon(glyph, size: CpSize.iconSm, color: CpPalette.ink0),
    );

    if (signalLost) {
      pin = CustomPaint(
        painter: const _DashedRingPainter(CpPalette.amber500),
        child: Padding(padding: const EdgeInsets.all(CpSpace.s1), child: pin),
      );
    } else if (isEmergency && received) {
      pin = _PulseRing(color: c.emergency, child: pin);
    }

    return SizedBox.square(
      dimension: _pinSize * 2,
      child: Center(
        child: Transform.scale(scale: selected ? _selectedScale : 1, child: pin),
      ),
    );
  }
}

class _PulseRing extends StatefulWidget {
  const new({required this.color, required this.child});

  final Color color;
  final Widget child;

  @override
  State<_PulseRing> createState() => _PulseRingState();
}

class _PulseRingState extends State<_PulseRing> with SingleTickerProviderStateMixin {
  late final AnimationController _pulse = AnimationController(vsync: this, duration: CpMotion.pulse);

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    if (MediaQuery.disableAnimationsOf(context)) {
      _pulse.stop();
    } else if (!_pulse.isAnimating) {
      _pulse.repeat();
    }
  }

  @override
  void dispose() {
    _pulse.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    if (MediaQuery.disableAnimationsOf(context)) {
      // Reduced motion: static thick ring.
      return DecoratedBox(
        decoration: BoxDecoration(
          shape: BoxShape.circle,
          border: Border.all(color: widget.color, width: CpSpace.s1),
        ),
        child: Padding(padding: const EdgeInsets.all(CpSpace.s0_5), child: widget.child),
      );
    }
    return AnimatedBuilder(
      animation: _pulse,
      child: widget.child,
      builder: (context, child) => Stack(
        alignment: Alignment.center,
        children: [
          Container(
            width: _pinSize * (1 + _pulse.value),
            height: _pinSize * (1 + _pulse.value),
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: widget.color.withValues(alpha: 0.4 * (1 - _pulse.value)),
            ),
          ),
          child!,
        ],
      ),
    );
  }
}

class _DashedRingPainter extends CustomPainter {
  const new(this.color);

  final Color color;

  @override
  void paint(Canvas canvas, Size size) {
    const dashes = 12;
    const sweep = math.pi / dashes;
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = _outlineWidth;
    final rect = Offset.zero & size;
    for (var i = 0; i < dashes; i++) {
      canvas.drawArc(rect.deflate(1), i * 2 * sweep, sweep, false, paint);
    }
  }

  @override
  bool shouldRepaint(_DashedRingPainter oldDelegate) => oldDelegate.color != color;
}
