import 'dart:async';

import 'package:citypulse_mobile/app/app_settings.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_address_pin_picker.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_branch_tag.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_empty_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_guided_camera_overlay.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_map_pin.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_panic_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_priority_chip.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_sos_bar.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_toast.dart';
import 'package:citypulse_mobile/core/design_system/cp_status_colors.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// `/dev/kit` (debug builds only): every `Cp*` widget, light/dark and
/// Arabic toggles, and the OpenFreeMap map of Cairo.
class DevKitScreen extends ConsumerWidget {
  const new({super.key, this.showMap = true});

  /// Widget tests have no platform view for MapLibre.
  final bool showMap;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final dark = Theme.of(context).brightness == Brightness.dark;
    final arabic = Localizations.localeOf(context).languageCode == 'ar';

    return DefaultTabController(
      length: 3,
      child: Scaffold(
        appBar: AppBar(
          title: Text(l10n.devKitTitle),
          bottom: TabBar(
            tabs: [
              Tab(text: l10n.devKitButtons),
              Tab(text: l10n.devKitMap),
              Tab(text: l10n.addressTitle),
            ],
          ),
        ),
        body: TabBarView(
          physics: const NeverScrollableScrollPhysics(),
          children: [
            ListView(
              padding: const EdgeInsetsDirectional.all(CpSpace.s4),
              children: [
                SwitchListTile(
                  contentPadding: EdgeInsetsDirectional.zero,
                  title: Text(l10n.devKitDarkMode),
                  value: dark,
                  onChanged: (v) => ref.read(appThemeModeProvider.notifier).set(v ? ThemeMode.dark : ThemeMode.light),
                ),
                SwitchListTile(
                  contentPadding: EdgeInsetsDirectional.zero,
                  title: Text(l10n.devKitArabic),
                  value: arabic,
                  onChanged: (v) => ref.read(appLocaleProvider.notifier).set(Locale(v ? 'ar' : 'en')),
                ),
                _Section(l10n.devKitButtons),
                _ButtonsDemo(l10n: l10n),
                _Section(l10n.devKitBadges),
                for (final kind in CpStatusKind.values) ...[
                  Wrap(
                    spacing: CpSpace.s2,
                    runSpacing: CpSpace.s2,
                    children: [for (final s in CpStatus.values.where((s) => s.kind == kind)) CpStatusBadge(s)],
                  ),
                  const SizedBox(height: CpSpace.s3),
                ],
                _Section(l10n.devKitChips),
                Wrap(
                  spacing: CpSpace.s2,
                  runSpacing: CpSpace.s2,
                  children: [for (final p in CpPriority.values) CpPriorityChip(p), for (final b in CpBranchKind.values) CpBranchTag(b)],
                ),
                _Section(l10n.devKitPins),
                const Wrap(
                  spacing: CpSpace.s2,
                  children: [
                    CpMapPin.civic(group: CpPinGroup.open),
                    CpMapPin.civic(group: CpPinGroup.inWork),
                    CpMapPin.civic(group: CpPinGroup.fixed),
                    CpMapPin.civic(group: CpPinGroup.disputed),
                    CpMapPin.civic(group: CpPinGroup.closed),
                    CpMapPin.civic(group: CpPinGroup.open, selected: true),
                    CpMapPin.emergency(branch: CpBranchKind.ambulance, received: true),
                    CpMapPin.emergency(branch: CpBranchKind.police),
                    CpMapPin.emergency(branch: CpBranchKind.fire, signalLost: true),
                  ],
                ),
                _Section(l10n.devKitSos),
                CpSosBar(onPressed: () {}),
                const SizedBox(height: CpSpace.s4),
                Center(child: CpPanicButton(onTriggered: () {})),
                _Section(l10n.devKitEmpty),
                CpEmptyState(
                  icon: PhosphorIconsRegular.mapPinLine,
                  title: l10n.emptyTicketsTitle,
                  help: l10n.emptyTicketsHelp,
                  actionLabel: l10n.emptyTicketsAction,
                  onAction: () {},
                ),
                _Section(l10n.kycDevKitOverlay),
                for (final guide in CpCameraGuide.values) ...[
                  SizedBox(
                    height: CpSpace.s20 * 5,
                    child: CpGuidedCameraOverlay(
                      guide: guide,
                      preview: const SizedBox.expand(),
                      instruction: guide == CpCameraGuide.idCard ? l10n.kycStepFront : l10n.kycStepSelfie,
                      hint: guide == CpCameraGuide.idCard ? l10n.kycHintReady : l10n.kycHintBlink,
                      aligned: guide == CpCameraGuide.idCard,
                      shutterLabel: l10n.kycShutter,
                      onShutter: () {},
                    ),
                  ),
                  const SizedBox(height: CpSpace.s3),
                ],
                _Section(l10n.devKitError),
                CpErrorState(title: l10n.errorOffline, help: l10n.errorServiceUnavailable, retryable: true, onRetry: () {}),
                _Section(l10n.devKitToast),
                Wrap(
                  spacing: CpSpace.s2,
                  runSpacing: CpSpace.s2,
                  children: [
                    for (final tone in CpToastTone.values)
                      CpButton(
                        label: tone.name,
                        variant: CpButtonVariant.secondary,
                        onPressed: () => CpToast.show(context, l10n.errorInvalidCredentials, tone: tone),
                      ),
                  ],
                ),
              ],
            ),
            if (showMap) const CpMap() else const SizedBox.shrink(),
            if (showMap) const _PinPickerDemo() else const SizedBox.shrink(),
          ],
        ),
      ),
    );
  }
}

class _Section extends StatelessWidget {
  const new(this.title);

  final String title;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Padding(
      padding: const EdgeInsetsDirectional.only(top: CpSpace.s6, bottom: CpSpace.s3),
      child: Text(title, style: CpText.of(CpType.h2).copyWith(color: c.text)),
    );
  }
}

class _ButtonsDemo extends StatelessWidget {
  const new({required this.l10n});

  final AppLocalizations l10n;

  @override
  Widget build(BuildContext context) {
    return Wrap(
      spacing: CpSpace.s2,
      runSpacing: CpSpace.s2,
      children: [
        CpButton(label: l10n.buttonPrimary, icon: PhosphorIconsRegular.paperPlaneTilt, onPressed: () {}),
        CpButton(label: l10n.buttonSecondary, icon: PhosphorIconsRegular.camera, variant: CpButtonVariant.secondary, onPressed: () {}),
        CpButton(label: l10n.buttonGhost, variant: CpButtonVariant.ghost, onPressed: () {}),
        CpButton(label: l10n.buttonDanger, icon: PhosphorIconsRegular.trash, variant: CpButtonVariant.danger, onPressed: () {}),
        CpButton(label: l10n.buttonEmergency, icon: PhosphorIconsFill.siren, variant: CpButtonVariant.emergency, onPressed: () {}),
        CpButton(label: l10n.buttonPrimary, icon: PhosphorIconsRegular.paperPlaneTilt, loading: true, onPressed: () {}),
        CpButton(label: l10n.devKitDisabled, onPressed: null),
      ],
    );
  }
}

/// `CpAddressPinPicker` on the real map with a canned lookup (no API call):
/// every second idle answers, the others fail, so both chip states show.
class _PinPickerDemo extends StatefulWidget {
  const new();

  @override
  State<_PinPickerDemo> createState() => _PinPickerDemoState();
}

class _PinPickerDemoState extends State<_PinPickerDemo> {
  int _calls = 0;

  late final AddressPinLogic _logic = AddressPinLogic(
    lookup: (point) async {
      await Future<void>.delayed(const Duration(milliseconds: 300));
      final n = _calls++;
      if (n.isOdd) throw StateError('demo: geocoder unavailable');
      return const PinAddress(governorate: 'Cairo', district: 'Downtown', street: 'Talaat Harb');
    },
  );

  @override
  void dispose() {
    _logic.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => CpAddressPinPicker(logic: _logic, onUseMyLocation: () => unawaited(_logic.recenter(cpPinCairo)));
}
