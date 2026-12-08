import 'package:citypulse_mobile/features/sos/domain/sos_models.dart';
import 'package:citypulse_mobile/features/sos/domain/sos_ports.dart';
import 'package:citypulse_mobile/features/sos/domain/voice_note_flow.dart';
import 'package:flutter_test/flutter_test.dart';

import '../sos_fakes.dart';

void main() {
  late FakeSosRepository repo;
  late FakeRecorder recorder;
  late FakeVoiceUploader uploader;
  late List<VoiceNoteState> states;
  late VoiceNoteFlow flow;

  setUp(() {
    repo = FakeSosRepository();
    recorder = FakeRecorder();
    uploader = FakeVoiceUploader();
    states = [];
    flow = VoiceNoteFlow(repository: repo, recorder: recorder, uploader: uploader, onChange: states.add, sleep: (_) async {});
  });

  test('record 10 s → audio-url → PUT with the issued headers → attach the issued key', () async {
    await flow.record(alertId);
    expect(states.where((s) => s.phase == VoiceNotePhase.recording).map((s) => s.secondsLeft), [10, 9, 8, 7, 6, 5, 4, 3, 2, 1]);
    expect(uploader.puts.single.headers, {'Content-Type': 'audio/mp4'});
    expect(repo.attachedKeys, ['sos/$alertId/audio.m4a']);
    expect(flow.state.phase, VoiceNotePhase.sent);
  });

  test('once per alert: a second record is a no-op', () async {
    await flow.record(alertId);
    await flow.record(alertId);
    expect(recorder.starts, 1);
  });

  test('upload failure → failed; Try again re-sends the same clip without recording', () async {
    uploader.replies.add(const VoiceUploadFailed());
    await flow.record(alertId);
    expect(flow.state.phase, VoiceNotePhase.failed);
    await flow.retry(alertId);
    expect(flow.state.phase, VoiceNotePhase.sent);
    expect(recorder.starts, 1);
    expect(repo.audioUrlCalls, 2);
  });

  test('409 ALERT_FINAL on audio-url → failed (never throws)', () async {
    repo.audioUrlReplies.add(problem(409, SosProblemCodes.alertFinal));
    await flow.record(alertId);
    expect(flow.state.phase, VoiceNotePhase.failed);
  });

  test('storage 403 → a new URL once', () async {
    uploader.replies.add(const VoiceUploadFailed(expired: true));
    await flow.record(alertId);
    expect(repo.audioUrlCalls, 2);
    expect(flow.state.phase, VoiceNotePhase.sent);
  });

  test('mic refused → micDenied, nothing recorded', () async {
    recorder.permission = false;
    await flow.record(alertId);
    expect(flow.state.phase, VoiceNotePhase.micDenied);
    expect(recorder.starts, 0);
  });

  test('interrupt (incoming call) cancels the recording and offers the button again', () async {
    final f = VoiceNoteFlow(
      repository: repo,
      recorder: recorder,
      uploader: uploader,
      onChange: states.add,
      sleep: (_) async {
        if (states.length == 3) await flowInterrupt();
      },
    );
    flowRef = f;
    await f.record(alertId);
    expect(recorder.cancels, 1);
    expect(f.state.phase, VoiceNotePhase.idle);
    expect(repo.audioUrlCalls, 0);
  });
}

VoiceNoteFlow? flowRef;
Future<void> flowInterrupt() => flowRef!.interrupt();
