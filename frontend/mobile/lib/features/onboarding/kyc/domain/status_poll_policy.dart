import 'package:meta/meta.dart';

/// `GET /kyc/status` cadence on the status screen (P2-05 R6): every
/// [fastInterval] for the first [fastPhase], then every [slowInterval].
@immutable
class StatusPollPolicy {
  const new({
    this.fastInterval = const Duration(seconds: 3),
    this.fastPhase = const Duration(seconds: 30),
    this.slowInterval = const Duration(seconds: 10),
  });

  final Duration fastInterval;
  final Duration fastPhase;
  final Duration slowInterval;

  /// Delay before the next poll, [elapsed] after the screen started polling.
  Duration nextDelay(Duration elapsed) => elapsed < fastPhase ? fastInterval : slowInterval;
}
