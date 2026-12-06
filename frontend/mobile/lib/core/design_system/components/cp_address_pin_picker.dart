import 'dart:async';

import 'package:citypulse_mobile/app/env/env.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:maplibre_gl/maplibre_gl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// A map position, platform-free.
typedef PinLatLng = ({double lat, double lng});

/// Cairo city centre, used when the device location is unavailable.
const PinLatLng cpPinCairo = (lat: 30.0444, lng: 31.2357);

/// Reverse-geocoded parts of an address (any may be `null`).
@immutable
class PinAddress {
  const new({this.governorate, this.district, this.street});

  final String? governorate;
  final String? district;
  final String? street;

  bool get isEmpty => [governorate, district, street].every((v) => v == null || v.trim().isEmpty);

  /// "Talaat Harb, Downtown, Cairo": street, district, governorate.
  String get label => [street, district, governorate].whereType<String>().where((v) => v.trim().isNotEmpty).join(', ');

  @override
  bool operator ==(Object other) =>
      other is PinAddress && other.governorate == governorate && other.district == district && other.street == street;

  @override
  int get hashCode => Object.hash(governorate, district, street);

  /// No address text in logs.
  @override
  String toString() => 'PinAddress(empty: $isEmpty)';
}

/// Reverse lookup (e.g. `GET /api/identity/address/lookup`). Throw on any
/// failure (503 `GEOCODING_UNAVAILABLE`, offline, …): the picker switches to
/// manual entry.
typedef PinAddressLookup = Future<PinAddress> Function(PinLatLng point);

/// The map behind the picker, so the picker logic is testable without a
/// platform view. Implemented with MapLibre by [CpAddressPinPicker] itself.
abstract interface class PinMapController {
  /// Moves the camera so the fixed pin sits on [point]. The map reports
  /// camera idle afterwards.
  Future<void> moveTo(PinLatLng point);
}

/// What the address chip shows.
enum PinLookupStatus {
  /// Nothing looked up yet.
  idle,

  /// Waiting for the debounce or the answer.
  loading,

  /// [AddressPinLogic.address] holds the answer.
  found,

  /// Lookup failed or timed out: manual entry.
  failed,
}

/// Logic of [CpAddressPinPicker] (DESIGN_SYSTEM §6, P2-04 R4):
///
/// - [onCameraIdle] → wait [debounce] (600 ms) → one lookup; moves during
///   the wait restart it, so a drag of many small moves makes **one** call;
/// - only the latest request's answer is used (older answers are ignored);
/// - a failure or [timeout] → [PinLookupStatus.failed] and [manual] = true
///   (the form then requires typed fields). A later success clears [manual].
class AddressPinLogic extends ChangeNotifier {
  new({
    required this._lookup,
    PinLatLng initial = cpPinCairo,
    this.debounce = const Duration(milliseconds: 600),
    this.timeout = const Duration(seconds: 6),
  }) : _center = initial;

  final PinAddressLookup _lookup;
  final Duration debounce;
  final Duration timeout;

  PinMapController? _map;
  PinLatLng? _pending;
  Timer? _timer;
  int _seq = 0;
  bool _disposed = false;

  PinLatLng _center;
  PinLookupStatus _status = PinLookupStatus.idle;
  PinAddress? _address;
  bool _manual = false;

  /// Where the fixed pin points (the home location to save).
  PinLatLng get center => _center;
  PinLookupStatus get status => _status;

  /// The latest successful lookup.
  PinAddress? get address => _address;

  /// The last lookup failed: governorate / district / street must be typed.
  bool get manual => _manual;

  /// Called by the map widget once its controller exists. A [recenter] that
  /// came earlier (e.g. the GPS fix arrived before the map) is applied now,
  /// so [center] always matches the pin the user sees.
  void attach(PinMapController map) {
    _map = map;
    final pending = _pending;
    _pending = null;
    if (pending != null) unawaited(map.moveTo(pending));
  }

  /// Moves the map so the pin sits on [point] (e.g. the GPS fix, "Use my
  /// location"); the map's camera idle then updates [center] and triggers
  /// the lookup. Before the map exists, the move waits for [attach].
  Future<void> recenter(PinLatLng point) async {
    final map = _map;
    if (map == null) {
      _pending = point;
      return;
    }
    await map.moveTo(point);
  }

  /// The camera stopped with its centre at [point].
  void onCameraIdle(PinLatLng point) {
    if (_disposed) return;
    _center = point;
    _timer?.cancel();
    _seq++; // an answer still in flight is now stale
    _status = PinLookupStatus.loading;
    notifyListeners();
    _timer = Timer(debounce, () => unawaited(_run(_seq, point)));
  }

  Future<void> _run(int id, PinLatLng point) async {
    PinAddress? result;
    try {
      result = await _lookup(point).timeout(timeout);
    } on Object {
      result = null;
    }
    if (_disposed || id != _seq) return; // stale: a newer move won
    if (result == null) {
      _status = PinLookupStatus.failed;
      _manual = true;
    } else {
      _status = PinLookupStatus.found;
      _address = result;
      _manual = false;
    }
    notifyListeners();
  }

  @override
  void dispose() {
    _disposed = true;
    _timer?.cancel();
    super.dispose();
  }
}

/// Builds the map under the fixed pin. Call [onReady] with a controller and
/// [onIdle] with the camera centre every time the camera stops.
typedef PinMapBuilder = Widget Function(
  BuildContext context,
  PinLatLng initial,
  ValueChanged<PinMapController> onReady,
  ValueChanged<PinLatLng> onIdle,
);

/// DESIGN_SYSTEM §6 `CpAddressPinPicker`: Uber-style home pin. The map moves
/// under a **fixed centre pin**; the address chip updates when the camera
/// stops (debounced, [AddressPinLogic]); after a geocoder failure it says
/// "Couldn't find the address — type it in". The typed fields live in the
/// screen under the picker.
///
/// ```dart
/// final logic = AddressPinLogic(lookup: (p) => repository.lookup(p), initial: start);
/// CpAddressPinPicker(logic: logic, onUseMyLocation: locate);
/// ```
class CpAddressPinPicker extends StatelessWidget {
  const new({required this.logic, super.key, this.onUseMyLocation, this.mapBuilder, this.styleUrl = Env.mapStyleUrl});

  final AddressPinLogic logic;

  /// Shows the "Use my location" chip when set (location was unavailable).
  final VoidCallback? onUseMyLocation;

  /// Defaults to MapLibre with `MAP_STYLE_URL`; tests pass a fake.
  final PinMapBuilder? mapBuilder;
  final String styleUrl;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final builder = mapBuilder ?? _mapLibreBuilder(styleUrl);
    return Stack(
      children: [
        Positioned.fill(child: builder(context, logic.center, logic.attach, logic.onCameraIdle)),
        // Fixed centre pin: its tip sits on the map centre.
        IgnorePointer(
          child: Center(
            child: Padding(
              padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s10),
              child: Icon(PhosphorIconsFill.mapPin, key: const Key('pin.centre'), size: CpSpace.s10, color: c.primary),
            ),
          ),
        ),
        PositionedDirectional(
          top: CpSpace.s3,
          start: CpSpace.s3,
          end: CpSpace.s3,
          child: ListenableBuilder(
            listenable: logic,
            builder: (context, _) => _AddressChip(logic: logic),
          ),
        ),
        if (onUseMyLocation != null)
          PositionedDirectional(
            end: CpSpace.s3,
            bottom: CpSpace.s8,
            child: ActionChip(
              key: const Key('pin.useMyLocation'),
              avatar: Icon(PhosphorIconsRegular.crosshair, size: CpSize.iconSm, color: c.primary),
              label: Text(AppLocalizations.of(context).addressUseMyLocation),
              onPressed: onUseMyLocation,
            ),
          ),
      ],
    );
  }

  static PinMapBuilder _mapLibreBuilder(String styleUrl) =>
      (context, initial, onReady, onIdle) => _MapLibrePinMap(styleUrl: styleUrl, initial: initial, onReady: onReady, onIdle: onIdle);
}

class _AddressChip extends StatelessWidget {
  const new({required this.logic});

  final AddressPinLogic logic;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final address = logic.address;
    final (IconData icon, Color color, String text) = switch (logic.status) {
      PinLookupStatus.failed => (PhosphorIconsRegular.warningCircle, c.warning, l10n.addressNotFound),
      PinLookupStatus.found when address != null && !address.isEmpty => (PhosphorIconsRegular.mapPinLine, c.primary, address.label),
      PinLookupStatus.found => (PhosphorIconsRegular.warningCircle, c.warning, l10n.addressNotFound),
      PinLookupStatus.idle || PinLookupStatus.loading => (PhosphorIconsRegular.magnifyingGlass, c.textMuted, l10n.addressLooking),
    };
    return Semantics(
      liveRegion: true,
      child: Material(
        color: c.surfaceRaised,
        elevation: 2,
        borderRadius: BorderRadius.circular(CpRadius.full),
        child: Padding(
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s4, vertical: CpSpace.s2),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: CpSize.iconMd, color: color),
              const SizedBox(width: CpSpace.s2),
              Flexible(
                child: Text(
                  text,
                  key: const Key('pin.chip'),
                  maxLines: 2,
                  overflow: TextOverflow.ellipsis,
                  style: CpText.of(CpType.body).copyWith(color: c.text),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// MapLibre implementation: OpenFreeMap style, camera tracking on, idle →
/// centre, visible OSM attribution (CLAUDE.md §7.1).
class _MapLibrePinMap extends StatefulWidget {
  const new({required this.styleUrl, required this.initial, required this.onReady, required this.onIdle});

  final String styleUrl;
  final PinLatLng initial;
  final ValueChanged<PinMapController> onReady;
  final ValueChanged<PinLatLng> onIdle;

  @override
  State<_MapLibrePinMap> createState() => _MapLibrePinMapState();
}

class _MapLibrePinMapState extends State<_MapLibrePinMap> implements PinMapController {
  MapLibreMapController? _controller;

  static const double _zoom = 16;

  @override
  Future<void> moveTo(PinLatLng point) async {
    await _controller?.animateCamera(CameraUpdate.newLatLngZoom(LatLng(point.lat, point.lng), _zoom));
  }

  /// Reports where the camera really is (it may already have moved away
  /// from [_MapLibrePinMap.initial], e.g. to the GPS fix).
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
