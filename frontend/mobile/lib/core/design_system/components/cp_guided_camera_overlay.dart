import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// What the frame outlines.
enum CpCameraGuide {
  /// ID-1 card (85.6 × 54 mm) with corner guides, back camera.
  idCard,

  /// Oval for the face, front camera.
  selfie,
}

/// Guided capture overlay (DESIGN_SYSTEM §6): dims everything outside the
/// card frame / face oval, shows a hint chip, turns the frame green when
/// [aligned], and always offers a manual shutter.
///
/// It draws only: the caller passes the camera [preview] and decides
/// [hint], [aligned] and when to call [onShutter] (auto-capture lives in the
/// caller, see `core/media/guided_capture.dart`). That keeps it usable
/// without a camera (dev kit, widget tests) and for civic photos (P3-03).
class CpGuidedCameraOverlay extends StatelessWidget {
  const new({
    required this.guide,
    required this.preview,
    required this.shutterLabel,
    super.key,
    this.hint,
    this.aligned = false,
    this.busy = false,
    this.onShutter,
    this.instruction,
  });

  /// ID-1 card aspect ratio (ISO/IEC 7810).
  static const double cardAspect = 85.6 / 54;

  final CpCameraGuide guide;
  final Widget preview;

  /// Live hint ("Hold steady", "Blink slowly"); hidden when `null`.
  final String? hint;

  /// Checks pass: the frame turns green.
  final bool aligned;

  /// A capture is running: the shutter shows a spinner.
  final bool busy;

  /// Manual shutter; `null` disables it.
  final VoidCallback? onShutter;

  /// Semantics label of the shutter ("Take photo").
  final String shutterLabel;

  /// One line above the frame ("Front of your ID").
  final String? instruction;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final frameColor = aligned ? c.success : CpPalette.ink0;
    return LayoutBuilder(
      builder: (context, box) {
        final hole = guideRect(guide, box.biggest);
        return Stack(
          fit: StackFit.expand,
          children: [
            ColoredBox(color: CpPalette.ink950, child: preview),
            CustomPaint(
              painter: _GuidePainter(guide: guide, hole: hole, frameColor: frameColor, scrim: CpPalette.ink950.withValues(alpha: 0.6)),
            ),
            if (instruction != null)
              PositionedDirectional(
                start: CpSpace.s4,
                end: CpSpace.s4,
                top: (hole.top - CpSpace.s16).clamp(CpSpace.s4, double.infinity),
                child: Text(
                  instruction!,
                  textAlign: TextAlign.center,
                  style: CpText.of(CpType.h3).copyWith(color: CpPalette.ink0),
                ),
              ),
            if (hint != null)
              PositionedDirectional(
                start: CpSpace.s4,
                end: CpSpace.s4,
                top: hole.bottom + CpSpace.s4,
                child: Center(
                  child: _HintChip(text: hint!, ok: aligned),
                ),
              ),
            PositionedDirectional(
              start: 0,
              end: 0,
              bottom: CpSpace.s6,
              child: Center(
                child: _Shutter(label: shutterLabel, busy: busy, onPressed: busy ? null : onShutter),
              ),
            ),
          ],
        );
      },
    );
  }

  /// Where the card frame / oval sits in a box of [size] (also used by tests).
  static Rect guideRect(CpCameraGuide guide, Size size) {
    final center = Offset(size.width / 2, size.height * 0.42);
    switch (guide) {
      case CpCameraGuide.idCard:
        final w = size.width * 0.88;
        return Rect.fromCenter(center: center, width: w, height: w / cardAspect);
      case CpCameraGuide.selfie:
        final w = size.width * 0.68;
        return Rect.fromCenter(center: center, width: w, height: w * 1.3);
    }
  }
}

class _GuidePainter extends CustomPainter {
  new({required this.guide, required this.hole, required this.frameColor, required this.scrim});

  final CpCameraGuide guide;
  final Rect hole;
  final Color frameColor;
  final Color scrim;

  @override
  void paint(Canvas canvas, Size size) {
    final holePath = guide == CpCameraGuide.selfie
        ? (Path()..addOval(hole))
        : (Path()..addRRect(RRect.fromRectAndRadius(hole, const Radius.circular(CpRadius.lg))));
    final outside = Path.combine(PathOperation.difference, Path()..addRect(Offset.zero & size), holePath);
    canvas.drawPath(outside, Paint()..color = scrim);

    final stroke = Paint()
      ..color = frameColor
      ..style = PaintingStyle.stroke
      ..strokeCap = StrokeCap.round
      ..strokeWidth = CpSpace.s1;
    if (guide == CpCameraGuide.selfie) {
      canvas.drawOval(hole, stroke);
      return;
    }
    // Thin outline + strong corner guides.
    canvas.drawRRect(
      RRect.fromRectAndRadius(hole, const Radius.circular(CpRadius.lg)),
      Paint()
        ..color = frameColor.withValues(alpha: 0.5)
        ..style = PaintingStyle.stroke
        ..strokeWidth = CpSpace.s0_5,
    );
    const arm = CpSpace.s8;
    for (final (corner, dx, dy) in [
      (hole.topLeft, 1.0, 1.0),
      (hole.topRight, -1.0, 1.0),
      (hole.bottomLeft, 1.0, -1.0),
      (hole.bottomRight, -1.0, -1.0),
    ]) {
      canvas
        ..drawLine(corner, corner.translate(arm * dx, 0), stroke)
        ..drawLine(corner, corner.translate(0, arm * dy), stroke);
    }
  }

  @override
  bool shouldRepaint(_GuidePainter old) => old.frameColor != frameColor || old.hole != hole || old.guide != guide;
}

class _HintChip extends StatelessWidget {
  const new({required this.text, required this.ok});

  final String text;
  final bool ok;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Semantics(
      liveRegion: true,
      child: DecoratedBox(
        decoration: BoxDecoration(color: ok ? c.success : CpPalette.ink900, borderRadius: BorderRadius.circular(CpRadius.full)),
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4, vertical: CpSpace.s2),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(ok ? PhosphorIconsFill.checkCircle : PhosphorIconsRegular.info, size: CpSize.iconMd, color: CpPalette.ink0),
              const SizedBox(width: CpSpace.s2),
              Flexible(
                child: Text(text, style: CpText.of(CpType.label).copyWith(color: CpPalette.ink0)),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Shutter extends StatelessWidget {
  const new({required this.label, required this.busy, required this.onPressed});

  final String label;
  final bool busy;
  final VoidCallback? onPressed;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    const size = CpSpace.s20;
    return Semantics(
      button: true,
      enabled: onPressed != null,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: CpPalette.ink0,
        shape: CircleBorder(
          side: BorderSide(color: c.primary, width: CpSpace.s1),
        ),
        child: InkWell(
          customBorder: const CircleBorder(),
          onTap: onPressed,
          child: SizedBox.square(
            dimension: size,
            child: Center(
              child: busy
                  ? CircularProgressIndicator(color: c.primary)
                  : Icon(PhosphorIconsFill.camera, size: CpSize.iconLg, color: onPressed == null ? CpPalette.ink300 : c.primary),
            ),
          ),
        ),
      ),
    );
  }
}
