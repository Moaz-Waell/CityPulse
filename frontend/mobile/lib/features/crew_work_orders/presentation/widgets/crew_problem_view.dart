import 'dart:async';

import 'package:citypulse_mobile/core/design_system/components/cp_error_state.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:citypulse_mobile/core/network/problem.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/presentation/crew_messages.dart';
import 'package:material_ui/material_ui.dart';

/// `CpErrorState` for a crew read. "Try again" only when `retryable`; on a
/// `503` / `429` it stays disabled while "Wait N s" counts down (§18:
/// `max(back-off step, Retry-After)`, capped at 30 s).
class CrewProblemView extends StatefulWidget {
  const new({required this.problem, required this.onRetry, super.key});

  final Problem problem;
  final VoidCallback onRetry;

  @override
  State<CrewProblemView> createState() => _CrewProblemViewState();
}

class _CrewProblemViewState extends State<CrewProblemView> {
  Timer? _timer;
  int _left = 0;

  @override
  void initState() {
    super.initState();
    _start();
  }

  @override
  void didUpdateWidget(CrewProblemView old) {
    super.didUpdateWidget(old);
    if (!identical(old.problem, widget.problem)) _start();
  }

  void _start() {
    _timer?.cancel();
    final p = widget.problem;
    _left = p.status == 503 || p.status == 429 ? waitBeforeRetry(0, p).inSeconds : 0;
    if (_left <= 0) return;
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      if (!mounted) return;
      setState(() => _left--);
      if (_left <= 0) t.cancel();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final p = widget.problem;
    final retryable = p.retryable || isWaitable(p);
    return CpErrorState(
      key: const Key('crew.error'),
      title: CrewMessages.problem(l10n, p),
      help: _left > 0 ? l10n.crewWaitSeconds(_left) : null,
      retryable: retryable && _left <= 0,
      onRetry: widget.onRetry,
    );
  }
}
