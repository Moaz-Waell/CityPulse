import 'dart:async';

import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// The map under the report pin. Tests override it (no platform view).
final reportPinMapBuilderProvider = Provider<PinMapBuilder>(
  (ref) =>
      (context, initial, onReady, onIdle) =>
          _MapLibreReportMap(styleUrl: Env.mapStyleUrl, initial: initial, onReady: onReady, onIdle: onIdle),
);

/// Where the fixed centre pin points and when it settles (P3-03 R3–R4).
///
/// - [onCameraIdle] updates [center] at once and calls `onSettled` after
///   [debounce] (600 ms) without another move: one nearby check per drag;
/// - [recenter] before the map exists waits for [attach] (like
///   `AddressPinLogic`).
class ReportPinLogic extends ChangeNotifier {
  new({required PinLatLng initial, required this.onSettled, this.debounce = const Duration(milliseconds: 600)}) : _center = initial;

  final void Function(PinLatLng point) onSettled;
  final Duration debounce;

  PinMapController? _map;
  PinLatLng? _pending;
  Timer? _timer;
  bool _disposed = false;
  PinLatLng _center;

  PinLatLng get center => _center;

  void attach(PinMapController map) {
    _map = map;
    final pending = _pending;
    _pending = null;
    if (pending != null) unawaited(map.moveTo(pending));
  }

  Future<void> recenter(PinLatLng point) async {
    final map = _map;
    if (map == null) {
      _pending = point;
      return;
    }
    await map.moveTo(point);
  }

  void onCameraIdle(PinLatLng point) {
    if (_disposed) return;
    _center = point;
    notifyListeners();
    _timer?.cancel();
    _timer = Timer(debounce, () {
      if (!_disposed) onSettled(point);
    });
  }

  @override
  void dispose() {
    _disposed = true;
    _timer?.cancel();
    super.dispose();
  }
}

/// Fixed centre pin over the map, "Use my location" chip, attribution
/// visible (CLAUDE.md §7.1).
class ReportPinMap extends ConsumerWidget {
  const new({required this.logic, required this.onUseMyLocation, super.key});

  final ReportPinLogic logic;
  final VoidCallback onUseMyLocation;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = CpSemanticColors.of(context);
    final builder = ref.watch(reportPinMapBuilderProvider);
    return Stack(
      children: [
        Positioned.fill(child: builder(context, logic.center, logic.attach, logic.onCameraIdle)),
        IgnorePointer(
          child: Center(
            child: Padding(
              padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s10),
              child: Icon(PhosphorIconsFill.mapPin, key: const Key('report.pin'), size: CpSpace.s10, color: c.primary),
            ),
          ),
        ),
        PositionedDirectional(
          end: CpSpace.s3,
          bottom: CpSpace.s8,
          child: ActionChip(
            key: const Key('report.useMyLocation'),
            avatar: Icon(PhosphorIconsRegular.crosshair, size: CpSize.iconSm, color: c.primary),
            label: Text(AppLocalizations.of(context).reportUseMyLocation),
            onPressed: onUseMyLocation,
          ),
        ),
      ],
    );
  }
}

class _MapLibreReportMap extends StatefulWidget {
  const new({required this.styleUrl, required this.initial, required this.onReady, required this.onIdle});

  final String styleUrl;
  final PinLatLng initial;
  final ValueChanged<PinMapController> onReady;
  final ValueChanged<PinLatLng> onIdle;

  @override
  State<_MapLibreReportMap> createState() => _MapLibreReportMapState();
}

class _MapLibreReportMapState extends State<_MapLibreReportMap> implements PinMapController {
  MapLibreMapController? _controller;

  static const double _zoom = 17;

  @override
  Future<void> moveTo(PinLatLng point) async {
    await _controller?.animateCamera(CameraUpdate.newLatLngZoom(LatLng(point.lat, point.lng), _zoom));
  }

  void _idle() {
    final target = _controller?.cameraPosition?.target;
    widget.onIdle(target == null ? widget.initial : (lat: target.latitude, lng: target.longitude));
  }

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Stack(
      children: [
        MapLibreMap(
          styleString: widget.styleUrl,
          initialCameraPosition: CameraPosition(target: LatLng(widget.initial.lat, widget.initial.lng), zoom: _zoom),
          trackCameraPosition: true,
          compassEnabled: false,
          rotateGesturesEnabled: false,
          tiltGesturesEnabled: false,
          attributionButtonPosition: AttributionButtonPosition.bottomLeft,
          onMapCreated: (controller) {
            _controller = controller;
            widget.onReady(this);
          },
          onStyleLoadedCallback: _idle,
          onCameraIdle: _idle,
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
