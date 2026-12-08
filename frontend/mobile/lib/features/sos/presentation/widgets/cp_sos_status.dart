import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/components/cp_status_badge.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/voice_note_flow.dart';
import 'package:citypulse_mobile/features/sos/presentation/controllers/sos_alert_controller.dart';
import 'package:citypulse_mobile/features/sos/presentation/sos_messages.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_branch_tile.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpSosStatus`: badge, timeline, "Help is on the way. Keep
/// this screen open.", tracking indicator, Cancel (RECEIVED/ACKNOWLEDGED) and
/// the 10 s voice note (once). No looping motion (reduced motion by design).
class CpSosStatus extends StatelessWidget {
  const new({
    required this.state,
    required this.onCancel,
    required this.onRecord,
    required this.onRetryVoice,
    required this.onHome,
    super.key,
  });

  final SosAlertState state;
  final VoidCallback onCancel;
  final VoidCallback onRecord;
  final VoidCallback onRetryVoice;
  final VoidCallback onHome;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final status = state.status;
    final finalStatus = status != null && status.isFinal ? status : null;
    final String headline;
    if (finalStatus != null) {
      headline = SosMessages.finalLine(l10n, finalStatus);
    } else if (state.ended) {
      headline = l10n.sosEnded;
    } else {
      headline = l10n.sosStatusHelp;
    }

    return ListView(
      key: const ValueKey('sos-status'),
      padding: const EdgeInsetsDirectional.all(CpSpace.s4),
      children: [
        if (status != null)
          Align(
            alignment: AlignmentDirectional.centerStart,
            child: KeyedSubtree(key: ValueKey('sos-status-badge-${status.wire}'), child: CpStatusBadge(SosMessages.status(status))),
          ),
        const SizedBox(height: CpSpace.s3),
        Text(
          headline,
          key: const ValueKey('sos-status-headline'),
          style: CpText.of(CpType.h2).copyWith(color: c.text),
        ),
        const SizedBox(height: CpSpace.s3),
        _TrackingLine(indicator: state.indicator),
        const SizedBox(height: CpSpace.s6),
        _Timeline(state: state),
        const SizedBox(height: CpSpace.s6),
        if (!state.isFinal) _VoiceNote(state: state, onRecord: onRecord, onRetry: onRetryVoice),
        if (state.canCancel) ...[
          const SizedBox(height: CpSpace.s3),
          SizedBox(
            height: sosActionHeight,
            child: CpButton(
              key: const ValueKey('sos-cancel'),
              label: l10n.sosCancel,
              variant: CpButtonVariant.secondary,
              expand: true,
              loading: state.cancelling,
              onPressed: state.cancelling ? null : onCancel,
            ),
          ),
        ],
        if (state.cancelRefused) ...[
          const SizedBox(height: CpSpace.s2),
          Text(
            l10n.sosCancelFailed,
            key: const ValueKey('sos-cancel-refused'),
            style: CpText.of(CpType.body).copyWith(color: c.textMuted),
          ),
        ],
        if (state.isFinal) ...[
          const SizedBox(height: CpSpace.s3),
          SizedBox(
            height: sosActionHeight,
            child: CpButton(key: const ValueKey('sos-home'), label: l10n.sosBackHome, expand: true, onPressed: onHome),
          ),
        ],
      ],
    );
  }
}

class _TrackingLine extends StatelessWidget {
  const new({required this.indicator});

  final TrackingIndicator indicator;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final (IconData icon, Color color, String label) = switch (indicator) {
      TrackingIndicator.sharing => (PhosphorIcons.mapPin, c.success, l10n.sosTrackingSharing),
      TrackingIndicator.reconnecting => (PhosphorIcons.wifiSlash, c.warning, l10n.sosTrackingReconnecting),
      TrackingIndicator.noGps => (PhosphorIcons.crosshair, c.warning, l10n.sosTrackingNoGps),
      TrackingIndicator.stopped => (PhosphorIcons.mapPin, c.textMuted, l10n.sosTrackingStopped),
    };
    return Semantics(
      liveRegion: true,
      label: label,
      excludeSemantics: true,
      child: Row(
        key: ValueKey('sos-tracking-${indicator.name}'),
        children: [
          Icon(icon, color: color, size: CpSize.iconMd),
          const SizedBox(width: CpSpace.s2),
          Text(label, style: CpText.of(CpType.label).copyWith(color: color)),
        ],
      ),
    );
  }
}

class _Timeline extends StatelessWidget {
  const new({required this.state});

  final SosAlertState state;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final status = state.status;
    final reachedIndex = status == null ? -1 : AlertStatus.timeline.indexOf(status);
    final time = DateFormat.Hm(Localizations.localeOf(context).toLanguageTag());
    final steps = [...AlertStatus.timeline, if (status != null && status.isFinal) status];
    return Column(
      key: const ValueKey('sos-timeline'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final (i, step) in steps.indexed)
          Builder(
            builder: (context) {
              final at = state.stepTimes[step];
              final reached = at != null || (step.isFinal ? step == status : i <= reachedIndex);
              return Padding(
                padding: const EdgeInsetsDirectional.only(bottom: CpSpace.s3),
                child: Row(
                  children: [
                    Icon(
                      reached ? PhosphorIconsFill.checkCircle : PhosphorIcons.circle,
                      color: reached ? c.text : c.borderStrong,
                      size: CpSize.iconMd,
                    ),
                    const SizedBox(width: CpSpace.s3),
                    Expanded(
                      child: Text(
                        SosMessages.step(l10n, step),
                        style: CpText.of(CpType.body).copyWith(color: reached ? c.text : c.textMuted),
                      ),
                    ),
                    if (at != null) Text(time.format(at.toLocal()), style: CpText.of(CpType.caption).copyWith(color: c.textMuted).tabular),
                  ],
                ),
              );
            },
          ),
      ],
    );
  }
}

class _VoiceNote extends StatelessWidget {
  const new({required this.state, required this.onRecord, required this.onRetry});

  final SosAlertState state;
  final VoidCallback onRecord;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final voice = state.voice;
    Widget line(String key, IconData icon, String text, Color color) => Row(
      key: ValueKey(key),
      children: [
        Icon(icon, color: color, size: CpSize.iconMd),
        const SizedBox(width: CpSpace.s2),
        Expanded(
          child: Text(text, style: CpText.of(CpType.body).copyWith(color: color)),
        ),
      ],
    );
    return switch (voice.phase) {
      VoiceNotePhase.idle || VoiceNotePhase.micDenied => Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            height: sosActionHeight,
            child: CpButton(
              key: const ValueKey('sos-voice-record'),
              label: l10n.sosVoiceRecord,
              icon: PhosphorIcons.microphone,
              variant: CpButtonVariant.secondary,
              expand: true,
              onPressed: state.canRecord ? onRecord : null,
            ),
          ),
          if (voice.phase == VoiceNotePhase.micDenied) ...[
            const SizedBox(height: CpSpace.s2),
            Text(l10n.sosVoiceMicOff, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
          ],
        ],
      ),
      VoiceNotePhase.recording => line('sos-voice-recording', PhosphorIcons.record, l10n.sosVoiceRecording(voice.secondsLeft), c.emergency),
      VoiceNotePhase.uploading => line('sos-voice-uploading', PhosphorIcons.uploadSimple, l10n.sosVoiceUploading, c.textMuted),
      VoiceNotePhase.sent => line('sos-voice-sent', PhosphorIcons.checkCircle, l10n.sosVoiceSent, c.success),
      VoiceNotePhase.failed => Row(
        key: const ValueKey('sos-voice-failed'),
        children: [
          Icon(PhosphorIcons.warningCircle, color: c.warning, size: CpSize.iconMd),
          const SizedBox(width: CpSpace.s2),
          Expanded(
            child: Text(l10n.sosVoiceFailed, style: CpText.of(CpType.body).copyWith(color: c.text)),
          ),
          CpButton(key: const ValueKey('sos-voice-retry'), label: l10n.sosTryAgain, variant: CpButtonVariant.ghost, onPressed: onRetry),
        ],
      ),
    };
  }
}
