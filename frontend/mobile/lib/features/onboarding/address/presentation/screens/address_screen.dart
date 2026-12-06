import 'dart:async';

import 'package:citypulse_mobile/app/router/routes.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/location/location_permission.dart';
import 'package:citypulse_mobile/core/location/location_service.dart';
import 'package:citypulse_mobile/core/network/problem_mapper.dart';
import 'package:citypulse_mobile/features/onboarding/address/data/address_repository.dart';
import 'package:citypulse_mobile/features/onboarding/address/domain/home_address.dart';
import 'package:citypulse_mobile/features/onboarding/address/presentation/controllers/address_save_controller.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/onboarding/address` (P2-04 R4–R5): the home pin + address form.
///
/// Starts at the device position (a mocked fix is accepted silently: only
/// SOS and crew care, R-11); without one, Cairo centre and a "Use my
/// location" chip. The lookup fills governorate / district / street; after a
/// geocoder failure the auto-filled ones are cleared and must be typed.
class AddressScreen extends ConsumerStatefulWidget {
  const new({super.key, this.mapBuilder});

  /// Tests replace the MapLibre view.
  final PinMapBuilder? mapBuilder;

  @override
  ConsumerState<AddressScreen> createState() => _AddressScreenState();
}

class _AddressScreenState extends ConsumerState<AddressScreen> {
  late final AddressPinLogic _pin;
  final Map<AddressField, TextEditingController> _fields = {for (final f in AddressField.values) f: TextEditingController()};
  bool _offerMyLocation = false;
  PinAddress? _applied;

  /// What the last successful lookup wrote into the geocoded fields.
  final Map<AddressField, String> _autoFilled = {};

  @override
  void initState() {
    super.initState();
    final repository = ref.read(addressRepositoryProvider);
    _pin = AddressPinLogic(
      lookup: (p) async {
        final s = await repository.lookup(p.lat, p.lng);
        return PinAddress(governorate: s.governorate, district: s.district, street: s.street);
      },
    )..addListener(_onPin);
    // After the first frame: the explanation dialog needs the screen.
    WidgetsBinding.instance.addPostFrameCallback((_) => unawaited(_locate(fromChip: false)));
  }

  @override
  void dispose() {
    _pin
      ..removeListener(_onPin)
      ..dispose();
    for (final c in _fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  /// A new lookup answer fills the three geocoded fields. A failed lookup
  /// (not found, 503, another error, timeout) clears each of them only if it
  /// still holds the text the last successful lookup wrote, so the old
  /// address never stays next to a new pin. Text the user typed is kept;
  /// Building / Floor / Apartment are never touched.
  void _onPin() {
    final a = _pin.address;
    if (_pin.status == PinLookupStatus.found && a != null && !identical(a, _applied)) {
      _applied = a;
      _fill(AddressField.governorate, a.governorate);
      _fill(AddressField.district, a.district);
      _fill(AddressField.street, a.street);
    } else if (_pin.status == PinLookupStatus.failed && _autoFilled.isNotEmpty) {
      for (final MapEntry(key: field, value: text) in _autoFilled.entries) {
        if (_fields[field]!.text == text) _fields[field]!.clear();
      }
      _autoFilled.clear();
    }
    if (mounted) setState(() {});
  }

  void _fill(AddressField field, String? value) {
    final text = value ?? '';
    _fields[field]!.text = text;
    _autoFilled[field] = text;
  }

  /// P1-05 permission flow: explain → request → (denied forever / GPS off)
  /// offer the settings. On open the settings offer is skipped (the user did
  /// not ask yet); the "Use my location" chip offers it. Without a fix the
  /// map stays on Cairo centre and the chip is shown.
  Future<void> _locate({required bool fromChip}) async {
    final location = ref.read(locationServiceProvider);
    try {
      final access = await location.ensureAccess(
        explain: _explainLocation,
        offerSettings: (reason) async => fromChip && await _offerSettings(reason),
      );
      if (access != LocationAccess.granted) {
        if (mounted) setState(() => _offerMyLocation = true);
        return;
      }
      final point = await location.currentPosition(allowMocked: true);
      if (!mounted) return;
      setState(() => _offerMyLocation = false);
      await _pin.recenter((lat: point.lat, lng: point.lng));
    } on Object {
      if (mounted) setState(() => _offerMyLocation = true);
    }
  }

  Future<bool> _explainLocation() async {
    if (!mounted) return false;
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('address.explainLocation'),
        title: Text(l10n.addressLocationExplainTitle),
        content: Text(l10n.addressLocationExplainBody),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.addressLocationNotNow)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.addressLocationContinue)),
        ],
      ),
    );
    return ok ?? false;
  }

  Future<bool> _offerSettings(LocationAccess reason) async {
    if (!mounted) return false;
    final l10n = AppLocalizations.of(context);
    final open = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('address.locationSettings'),
        title: Text(l10n.addressLocationOffTitle),
        content: Text(reason == LocationAccess.serviceDisabled ? l10n.addressLocationServiceOff : l10n.addressLocationDenied),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.addressLocationNotNow)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.addressLocationOpenSettings)),
        ],
      ),
    );
    return open ?? false;
  }

  Future<void> _save() async {
    FocusScope.of(context).unfocus();
    final l10n = AppLocalizations.of(context);
    String v(AddressField f) => _fields[f]!.text;
    final draft = HomeAddressDraft(
      lat: _pin.center.lat,
      lng: _pin.center.lng,
      governorate: v(AddressField.governorate),
      district: v(AddressField.district),
      street: v(AddressField.street),
      building: v(AddressField.building),
      floor: v(AddressField.floor),
      apartment: v(AddressField.apartment),
    );
    final saved = await ref.read(addressSaveControllerProvider.notifier).save(draft);
    if (!mounted) return;
    if (saved) {
      CpToast.show(context, l10n.addressSaved, tone: CpToastTone.success);
      context.go(Routes.onboarding);
      return;
    }
    final problem = ref.read(addressSaveControllerProvider).problem;
    if (problem != null) CpToast.show(context, ProblemMapper.message(l10n, problem), tone: CpToastTone.error);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final save = ref.watch(addressSaveControllerProvider);

    String label(AddressField f) => switch (f) {
      AddressField.governorate => l10n.addressGovernorate,
      AddressField.district => l10n.addressDistrict,
      AddressField.street => l10n.addressStreet,
      AddressField.building => l10n.addressBuilding,
      AddressField.floor => l10n.addressFloor,
      AddressField.apartment => l10n.addressApartment,
    };
    String? error(AddressField f) => switch (save.issues[f]) {
      AddressFieldIssue.required => l10n.addressRequired,
      AddressFieldIssue.tooLong => l10n.addressTooLong(AddressLimits.maxFor(f)),
      null => null,
    };
    Widget field(AddressField f) => Padding(
      padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
      child: TextField(
        key: Key('address.${f.name}'),
        controller: _fields[f],
        textInputAction: f == AddressField.apartment ? TextInputAction.done : TextInputAction.next,
        keyboardType: f == AddressField.floor || f == AddressField.apartment ? TextInputType.text : TextInputType.streetAddress,
        decoration: InputDecoration(labelText: label(f), errorText: error(f)),
      ),
    );

    return Scaffold(
      appBar: AppBar(title: Text(l10n.addressTitle)),
      body: SafeArea(
        child: Column(
          children: [
            SizedBox(
              height: MediaQuery.sizeOf(context).height * 0.4,
              child: CpAddressPinPicker(
                logic: _pin,
                mapBuilder: widget.mapBuilder,
                onUseMyLocation: _offerMyLocation ? () => unawaited(_locate(fromChip: true)) : null,
              ),
            ),
            Expanded(
              child: ListView(
                padding: const EdgeInsetsDirectional.all(CpSpace.s4),
                children: [
                  Text(l10n.addressIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
                  const SizedBox(height: CpSpace.s4),
                  for (final f in AddressField.values) field(f),
                  const SizedBox(height: CpSpace.s2),
                  CpButton(
                    key: const Key('address.save'),
                    label: l10n.addressSave,
                    icon: PhosphorIconsRegular.houseLine,
                    loading: save.saving,
                    expand: true,
                    onPressed: () => unawaited(_save()),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
