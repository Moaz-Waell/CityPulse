import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:material_ui/material_ui.dart';

/// Cairo city centre — default camera (P0-05 R6).
const LatLng cpCairo = LatLng(30.0444, 31.2357);
const double cpDefaultZoom = 12;

/// MapLibre map with the OpenFreeMap style from `MAP_STYLE_URL` (ADR-012).
///
/// Shows "© OpenStreetMap contributors" as visible text (DESIGN_SYSTEM /
/// CLAUDE.md §7.1) in addition to MapLibre's own attribution button.
class CpMap extends StatelessWidget {
  const new({super.key, this.styleUrl = Env.mapStyleUrl, this.center = cpCairo, this.zoom = cpDefaultZoom, this.onMapCreated});

  final String styleUrl;
  final LatLng center;
  final double zoom;
  final void Function(MapLibreMapController controller)? onMapCreated;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Stack(
      children: [
        MapLibreMap(
          styleString: styleUrl,
          initialCameraPosition: CameraPosition(target: center, zoom: zoom),
          onMapCreated: onMapCreated,
          compassEnabled: false,
          attributionButtonPosition: AttributionButtonPosition.bottomLeft,
        ),
        PositionedDirectional(
          end: CpSpace.s1,
          bottom: CpSpace.s1,
          child: DecoratedBox(
            decoration: BoxDecoration(color: c.surface.withValues(alpha: 0.85), borderRadius: BorderRadius.circular(CpRadius.xs)),
            child: Padding(
              padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s1, vertical: CpSpace.s0_5),
              child: Text(AppLocalizations.of(context).mapAttribution, style: CpText.of(CpType.caption).copyWith(color: c.text)),
            ),
          ),
        ),
      ],
    );
  }
}
