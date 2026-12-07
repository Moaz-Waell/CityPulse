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
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/core/utils/logger.dart';
import 'package:citypulse_mobile/features/civic_report/data/civic_intake_api.dart';
import 'package:citypulse_mobile/features/civic_report/domain/civic_models.dart';
import 'package:citypulse_mobile/features/civic_report/domain/report_draft.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/controllers/report_flow_controller.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/widgets/nearby_match_sheet.dart';
import 'package:citypulse_mobile/features/civic_report/presentation/widgets/report_pin_map.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// R3 + R4: the fixed centre pin (starts at the GPS fix; a mocked fix is
/// rejected, R-11), "Use my location", optional landmark (≤ 200), and the
/// 30 m nearby check when the step opens and 600 ms after the map stops.
/// A failed nearby check never blocks the flow.
class ReportLocationStep extends ConsumerStatefulWidget {
  const new({super.key});

  @override
  ConsumerState<ReportLocationStep> createState() => _ReportLocationStepState();
}

class _ReportLocationStepState extends ConsumerState<ReportLocationStep> {
  late final ReportPinLogic _pin;
  late final TextEditingController _landmark;
  int _nearbySeq = 0;
  bool _sheetOpen = false;

  /// Settled pins are checked only once the start position is known (the GPS
  /// fix, or no fix): a check at the Cairo default could offer a ticket the
  /// citizen is nowhere near, and dismissing it would hide it later.
  bool _positioned = false;

  @override
  void initState() {
    super.initState();
    final draft = ref.read(reportFlowControllerProvider).draft;
    final start = draft.location;
    _pin = ReportPinLogic(initial: start == null ? cpPinCairo : (lat: start.lat, lng: start.lng), onSettled: _onSettled)
      ..addListener(_onPinMoved);
    _landmark = TextEditingController(text: draft.landmark);
    _positioned = start != null;
    // After the first frame: no provider writes while the tree builds.
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (!mounted) return;
      if (start == null) {
        ref.read(reportFlowControllerProvider.notifier).setLocation(ReportLocation(lat: cpPinCairo.lat, lng: cpPinCairo.lng));
        unawaited(_locateThenCheck());
      } else {
        // Re-entering the step: check the saved pin at once.
        unawaited(_checkNearby(_pin.center));
      }
    });
  }

  /// First entry: find the device, then check where the pin is.
  Future<void> _locateThenCheck() async {
    final moved = await _locate();
    if (!mounted) return;
    _positioned = true;
    // A fix moved the map: its camera idle runs the check. No fix: check now.
    if (!moved) unawaited(_checkNearby(_pin.center));
  }

  @override
  void dispose() {
    _nearbySeq++; // ignore answers still in flight
    _pin
      ..removeListener(_onPinMoved)
      ..dispose();
    _landmark.dispose();
    super.dispose();
  }

  void _onPinMoved() {
    final p = _pin.center;
    ref.read(reportFlowControllerProvider.notifier).setLocation(ReportLocation(lat: p.lat, lng: p.lng));
  }

  void _onSettled(PinLatLng point) {
    if (_positioned) unawaited(_checkNearby(point));
  }

  /// `GET /tickets/nearby`; only the latest answer counts. Errors are logged
  /// (code only) and ignored.
  Future<void> _checkNearby(PinLatLng point) async {
    final category = ref.read(reportFlowControllerProvider).draft.category;
    final location = ReportLocation(lat: point.lat, lng: point.lng);
    if (category == null || !location.insideEgypt) return;
    final seq = ++_nearbySeq;
    NearbyMatch? match;
    try {
      match = await ref.read(civicIntakeRepositoryProvider).nearby(location, category.id);
    } on Problem catch (p) {
      AppLog.info('report: nearby check skipped (${p.code})');
      return;
    } on Object catch (e) {
      AppLog.info('report: nearby check skipped (${e.runtimeType})');
      return;
    }
    if (!mounted || seq != _nearbySeq) return;
    final controller = ref.read(reportFlowControllerProvider.notifier)..setNearby(match);
    if (ref.read(reportFlowControllerProvider).offerNearby) await _offer(controller, match!);
  }

  Future<void> _offer(ReportFlowController controller, NearbyMatch match) async {
    if (_sheetOpen) return;
    _sheetOpen = true;
    final choice = await NearbyMatchSheet.show(context, match);
    _sheetOpen = false;
    if (!mounted) return;
    switch (choice) {
      case NearbyChoice.sos:
        // No answer yet: the draft stays as it is behind the SOS screen.
        unawaited(context.push(Routes.sos));
      case NearbyChoice.upvote:
        controller.chooseUpvote(match);
      case NearbyChoice.different || null:
        // Dismissing the sheet counts as "different problem" for this ticket.
        controller.chooseDifferentProblem(match);
    }
  }

  /// Permission flow → one fix. A mocked fix is rejected with a message
  /// (civic reports, R-11); without a fix the pin stays where it is.
  /// Returns `true` when the map was moved to the fix.
  Future<bool> _locate({bool fromButton = false}) async {
    final l10n = AppLocalizations.of(context);
    final location = ref.read(locationServiceProvider);
    try {
      final access = await location.ensureAccess(
        explain: _explainLocation,
        offerSettings: (reason) async => fromButton && await _offerSettings(reason),
      );
      if (access != LocationAccess.granted) return false;
      final point = await location.currentPosition();
      if (!mounted) return false;
      await _pin.recenter((lat: point.lat, lng: point.lng));
      return true;
    } on MockLocationException {
      if (mounted) CpToast.show(context, l10n.reportMockLocation, tone: CpToastTone.warning);
    } on Object {
      if (mounted && fromButton) CpToast.show(context, l10n.reportLocationUnavailable, tone: CpToastTone.warning);
    }
    return false;
  }

  Future<bool> _explainLocation() async {
    if (!mounted) return false;
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('report.explainLocation'),
        title: Text(l10n.reportLocationExplainTitle),
        content: Text(l10n.reportLocationExplainBody),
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
        title: Text(l10n.addressLocationOffTitle),
        content: Text(reason == LocationAccess.serviceDisabled ? l10n.reportLocationServiceOff : l10n.reportLocationDenied),
        actions: [
          TextButton(onPressed: () => Navigator.of(context).pop(false), child: Text(l10n.addressLocationNotNow)),
          TextButton(onPressed: () => Navigator.of(context).pop(true), child: Text(l10n.addressLocationOpenSettings)),
        ],
      ),
    );
    return open ?? false;
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final draft = ref.watch(reportFlowControllerProvider.select((s) => s.draft));
    final outside = draft.location != null && !draft.location!.insideEgypt;
    final tooLong = draft.landmarkTooLong;

    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Expanded(
          child: ReportPinMap(logic: _pin, onUseMyLocation: () => unawaited(_locate(fromButton: true))),
        ),
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s3, CpSpace.s4, CpSpace.s0),
          child: Text(l10n.reportLocationIntro, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
        ),
        if (outside)
          Padding(
            padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s2, CpSpace.s4, CpSpace.s0),
            child: Row(
              children: [
                Icon(PhosphorIconsRegular.warningCircle, size: CpSize.iconMd, color: c.warning),
                const SizedBox(width: CpSpace.s2),
                Expanded(
                  child: Text(
                    l10n.reportOutsideEgypt,
                    key: const Key('report.outsideEgypt'),
                    style: CpText.of(CpType.body).copyWith(color: c.text),
                  ),
                ),
              ],
            ),
          ),
        Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s3, CpSpace.s4, CpSpace.s0),
          child: TextField(
            key: const Key('report.landmark'),
            controller: _landmark,
            maxLength: ReportRules.maxLandmarkLength,
            maxLengthEnforcement: MaxLengthEnforcement.enforced,
            textInputAction: TextInputAction.done,
            decoration: InputDecoration(
              labelText: l10n.reportLandmarkLabel,
              hintText: l10n.reportLandmarkHint,
              errorText: tooLong ? l10n.reportLandmarkTooLong(ReportRules.maxLandmarkLength) : null,
            ),
            onChanged: (v) => ref.read(reportFlowControllerProvider.notifier).setLandmark(v),
          ),
        ),
        Padding(
          padding: const EdgeInsetsDirectional.all(CpSpace.s4),
          child: CpButton(
            key: const Key('location.continue'),
            label: l10n.reportContinue,
            expand: true,
            onPressed: draft.locationOk && !tooLong ? () => ref.read(reportFlowControllerProvider.notifier).goTo(ReportStep.review) : null,
          ),
        ),
      ],
    );
  }
}
