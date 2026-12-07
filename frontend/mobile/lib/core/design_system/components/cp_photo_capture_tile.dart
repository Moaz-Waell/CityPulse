import 'dart:math' as math;
import 'dart:typed_data';

import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpPhotoCaptureTile`: one slot of the 1–3 civic report
/// photos. Empty = dashed `borderStrong` + camera icon (tap → [onTap]);
/// filled = thumbnail + remove button ([onRemove]). The completion-photo
/// variant ([cameraOnly]) adds "In-app camera only" and the capture GPS
/// accuracy ([gpsAccuracyM]) under the slot.
///
/// ```dart
/// CpPhotoCaptureTile(image: bytes, index: 0, onRemove: () => remove(0));
/// CpPhotoCaptureTile(index: 1, onTap: openCamera);                 // empty slot
/// CpPhotoCaptureTile(index: 0, onTap: shoot, cameraOnly: true, gpsAccuracyM: 8); // P5-03
/// ```
class CpPhotoCaptureTile extends StatelessWidget {
  const new({
    required this.index,
    super.key,
    this.image,
    this.onTap,
    this.onRemove,
    this.cameraOnly = false,
    this.gpsAccuracyM,
    this.dimension = defaultSize,
  });

  /// 0-based slot number ("Photo 1" for screen readers).
  final int index;

  /// Compressed JPEG bytes; `null` = empty slot.
  final Uint8List? image;
  final VoidCallback? onTap;
  final VoidCallback? onRemove;

  /// Completion / dispute variant: camera only, no gallery.
  final bool cameraOnly;

  /// Horizontal accuracy of the capture fix (completion variant).
  final double? gpsAccuracyM;

  /// Square side; screens with three in a row pass `(width - 2 gaps) / 3`.
  final double dimension;

  static const double defaultSize = CpSpace.s20 + CpSpace.s8; // 112 dp

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final bytes = image;
    final Widget slot;
    if (bytes == null) {
      slot = Semantics(
        button: true,
        label: l10n.reportPhotoAdd(index + 1),
        excludeSemantics: true,
        child: InkWell(
          key: Key('photoTile.empty.$index'),
          onTap: onTap,
          borderRadius: BorderRadius.circular(CpRadius.md),
          child: CustomPaint(
            painter: _DashedBorderPainter(color: c.borderStrong, radius: CpRadius.md),
            child: SizedBox.square(
              dimension: dimension,
              child: Icon(PhosphorIconsRegular.camera, size: CpSize.iconLg, color: c.textMuted),
            ),
          ),
        ),
      );
    } else {
      slot = SizedBox.square(
        dimension: dimension,
        child: Stack(
          fit: StackFit.expand,
          children: [
            Semantics(
              image: true,
              label: l10n.reportPhotoLabel(index + 1),
              child: ClipRRect(
                borderRadius: BorderRadius.circular(CpRadius.md),
                child: Image.memory(
                  bytes,
                  key: Key('photoTile.image.$index'),
                  fit: BoxFit.cover,
                  gaplessPlayback: true,
                  errorBuilder: (context, error, stack) => ColoredBox(color: c.surfaceSunken),
                ),
              ),
            ),
            if (onRemove != null)
              PositionedDirectional(
                top: CpSpace.s0,
                end: CpSpace.s0,
                child: IconButton(
                  key: Key('photoTile.remove.$index'),
                  tooltip: l10n.reportPhotoRemove(index + 1),
                  onPressed: onRemove,
                  style: IconButton.styleFrom(backgroundColor: c.surface.withValues(alpha: 0.85)),
                  icon: Icon(PhosphorIconsRegular.x, size: CpSize.iconSm, color: c.text),
                ),
              ),
          ],
        ),
      );
    }
    if (!cameraOnly) return slot;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        slot,
        const SizedBox(height: CpSpace.s1),
        Text(l10n.reportPhotoCameraOnly, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
        if (gpsAccuracyM != null)
          Text(l10n.reportPhotoGpsAccuracy(gpsAccuracyM!.round()), style: CpText.mono().copyWith(color: c.textMuted)),
      ],
    );
  }
}

class _DashedBorderPainter extends CustomPainter {
  const new({required this.color, required this.radius});

  final Color color;
  final double radius;

  static const double _dash = CpSpace.s1 + CpSpace.s0_5; // 6
  static const double _gap = CpSpace.s1;
  static const double _stroke = 1.5;

  @override
  void paint(Canvas canvas, Size size) {
    final paint = Paint()
      ..color = color
      ..style = PaintingStyle.stroke
      ..strokeWidth = _stroke;
    final rrect = RRect.fromRectAndRadius((Offset.zero & size).deflate(_stroke / 2), Radius.circular(radius));
    for (final metric in (Path()..addRRect(rrect)).computeMetrics()) {
      var d = 0.0;
      while (d < metric.length) {
        canvas.drawPath(metric.extractPath(d, math.min(d + _dash, metric.length)), paint);
        d += _dash + _gap;
      }
    }
  }

  @override
  bool shouldRepaint(_DashedBorderPainter oldDelegate) => oldDelegate.color != color || oldDelegate.radius != radius;
}
