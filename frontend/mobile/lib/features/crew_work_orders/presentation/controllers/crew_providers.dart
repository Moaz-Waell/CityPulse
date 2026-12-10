import 'dart:io';
import 'dart:ui' as ui;

import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_flows.dart';
import 'package:citypulse_mobile/features/crew_work_orders/domain/work_order_rules.dart';
import 'package:riverpod_annotation/riverpod_annotation.dart';

part 'crew_providers.g.dart';

/// UTC now (injectable for tests).
@Riverpod(keepAlive: true)
DateTime Function() crewClock(Ref ref) =>
    () => DateTime.now().toUtc();

/// Waits of the §18 rule (injectable for tests).
@Riverpod(keepAlive: true)
Sleep crewSleep(Ref ref) => Future<void>.delayed;

/// R1: the list refreshes this often while visible.
@Riverpod(keepAlive: true)
Duration crewRefreshInterval(Ref ref) => const Duration(seconds: 30);

/// R3: how long the shutter waits for a fresh fix.
@Riverpod(keepAlive: true)
Duration crewFixWait(Ref ref) => freshFixWait;

typedef PhotoSize = ({int width, int height});

/// The captured file: its pixel size (for `ImageCompressor`) and its removal
/// after compression (the original keeps EXIF/GPS).
class CompletionPhotoFiles {
  const new({this.size = _readSize, this.delete = _delete});

  final Future<PhotoSize> Function(String path) size;
  final Future<void> Function(String path) delete;

  static Future<PhotoSize> _readSize(String path) async {
    final buffer = await ui.ImmutableBuffer.fromUint8List(await File(path).readAsBytes());
    final descriptor = await ui.ImageDescriptor.encoded(buffer);
    try {
      return (width: descriptor.width, height: descriptor.height);
    } finally {
      descriptor.dispose();
      buffer.dispose();
    }
  }

  static Future<void> _delete(String path) async {
    try {
      await File(path).delete();
    } on FileSystemException {
      // Already gone.
    }
  }
}

@Riverpod(keepAlive: true)
CompletionPhotoFiles completionPhotoFiles(Ref ref) => const CompletionPhotoFiles();
