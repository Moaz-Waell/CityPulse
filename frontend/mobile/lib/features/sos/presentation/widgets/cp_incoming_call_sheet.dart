import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_button.dart';
import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/features/sos/domain/call_session.dart';
import 'package:citypulse_mobile/features/sos/presentation/widgets/cp_branch_tile.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// DESIGN_SYSTEM §6 `CpIncomingCallSheet`: "Dispatcher calling", Answer
/// (success, filled, 64 dp) / Decline (danger outline); in call: elapsed
/// timer (tabular), Mute, Speaker, Hang up. Sits over the status screen.
class CpIncomingCallSheet extends StatelessWidget {
  const new({
    required this.call,
    required this.onAnswer,
    required this.onDecline,
    required this.onHangUp,
    required this.onMute,
    required this.onSpeaker,
    super.key,
  });

  final CallSnapshot call;
  final VoidCallback onAnswer;
  final VoidCallback onDecline;
  final VoidCallback onHangUp;
  final VoidCallback onMute;
  final VoidCallback onSpeaker;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final ringing = call.phase == CallPhase.ringing;
    return Material(
      key: const ValueKey('call-sheet'),
      color: c.surfaceRaised,
      elevation: 8,
      shape: const RoundedRectangleBorder(borderRadius: BorderRadiusDirectional.vertical(top: Radius.circular(CpRadius.lg))),
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsetsDirectional.fromSTEB(CpSpace.s4, CpSpace.s6, CpSpace.s4, CpSpace.s4),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              Row(
                children: [
                  Icon(PhosphorIcons.phoneIncoming, color: c.text, size: CpSize.iconLg),
                  const SizedBox(width: CpSpace.s3),
                  Expanded(
                    child: Semantics(
                      liveRegion: true,
                      child: Text(l10n.callDispatcherCalling, style: CpText.of(CpType.h2).copyWith(color: c.text)),
                    ),
                  ),
                  if (!ringing) _Elapsed(call: call),
                ],
              ),
              const SizedBox(height: CpSpace.s6),
              if (ringing)
                Row(
                  children: [
                    Expanded(
                      child: SizedBox(
                        height: sosActionHeight,
                        child: CpButton(
                          key: const ValueKey('call-decline'),
                          label: l10n.callDecline,
                          icon: PhosphorIcons.phoneX,
                          variant: CpButtonVariant.danger,
                          expand: true,
                          onPressed: onDecline,
                        ),
                      ),
                    ),
                    const SizedBox(width: CpSpace.s3),
                    Expanded(
                      child: _AnswerButton(label: l10n.callAnswer, onPressed: onAnswer),
                    ),
                  ],
                )
              else ...[
                Row(
                  children: [
                    Expanded(
                      child: _Toggle(
                        key: const ValueKey('call-mute'),
                        label: call.muted ? l10n.callUnmute : l10n.callMute,
                        icon: call.muted ? PhosphorIcons.microphoneSlash : PhosphorIcons.microphone,
                        on: call.muted,
                        onPressed: onMute,
                      ),
                    ),
                    const SizedBox(width: CpSpace.s3),
                    Expanded(
                      child: _Toggle(
                        key: const ValueKey('call-speaker'),
                        label: l10n.callSpeaker,
                        icon: PhosphorIcons.speakerHigh,
                        on: call.speaker,
                        onPressed: onSpeaker,
                      ),
                    ),
                  ],
                ),
                const SizedBox(height: CpSpace.s3),
                SizedBox(
                  height: sosActionHeight,
                  child: CpButton(
                    key: const ValueKey('call-hangup'),
                    label: l10n.callHangUp,
                    icon: PhosphorIcons.phoneDisconnect,
                    variant: CpButtonVariant.danger,
                    filled: true,
                    expand: true,
                    onPressed: onHangUp,
                  ),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }
}

class _AnswerButton extends StatelessWidget {
  const new({required this.label, required this.onPressed});

  final String label;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final shape = RoundedRectangleBorder(borderRadius: BorderRadius.circular(CpRadius.md));
    return Semantics(
      button: true,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: c.success,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          key: const ValueKey('call-answer'),
          onTap: onPressed,
          customBorder: shape,
          child: SizedBox(
            height: sosActionHeight,
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(PhosphorIconsFill.phone, color: c.textInverse, size: CpSize.iconLg),
                const SizedBox(width: CpSpace.s2),
                Text(label, style: CpText.of(CpType.h3).copyWith(color: c.textInverse)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _Toggle extends StatelessWidget {
  const new({required this.label, required this.icon, required this.on, required this.onPressed, super.key});

  final String label;
  final IconData icon;
  final bool on;
  final VoidCallback onPressed;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final shape = RoundedRectangleBorder(
      borderRadius: BorderRadius.circular(CpRadius.md),
      side: BorderSide(color: on ? c.text : c.borderStrong),
    );
    return Semantics(
      button: true,
      toggled: on,
      label: label,
      excludeSemantics: true,
      child: Material(
        color: on ? c.surfaceSunken : c.surfaceRaised,
        shape: shape,
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          onTap: onPressed,
          customBorder: shape,
          child: SizedBox(
            height: sosActionHeight,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                Icon(icon, color: c.text, size: CpSize.iconLg),
                Text(label, style: CpText.of(CpType.label).copyWith(color: c.text)),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// "Connecting…" or the in-call timer (mm:ss, tabular, ticks each second).
class _Elapsed extends StatefulWidget {
  const new({required this.call});

  final CallSnapshot call;

  @override
  State<_Elapsed> createState() => _ElapsedState();
}

class _ElapsedState extends State<_Elapsed> {
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(const Duration(seconds: 1), (_) {
      if (mounted) setState(() {});
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final l10n = AppLocalizations.of(context);
    final since = widget.call.connectedAt;
    final text = since == null ? l10n.callConnecting : format(DateTime.now().difference(since));
    return Text(
      text,
      key: const ValueKey('call-timer'),
      style: CpText.of(CpType.h3).copyWith(color: c.textMuted).tabular,
    );
  }

  static String format(Duration d) {
    final s = d.isNegative ? 0 : d.inSeconds;
    return '${(s ~/ 60).toString().padLeft(2, '0')}:${(s % 60).toString().padLeft(2, '0')}';
  }
}
