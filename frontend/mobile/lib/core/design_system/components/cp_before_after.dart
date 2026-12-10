import 'package:citypulse_mobile/core/design_system/cp_theme.dart';
import 'package:citypulse_mobile/core/design_system/tokens.g.dart';
import 'package:citypulse_mobile/core/l10n/gen/app_localizations.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:phosphoricons_flutter/phosphoricons_flutter.dart';

/// One pane of [CpBeforeAfter]. [url] is a presigned `GET`: it is shown,
/// never logged or printed.
@immutable
class CpComparePhoto {
  const new({this.url, this.takenAt});

  final String? url;
  final DateTime? takenAt;

  @override
  String toString() => 'CpComparePhoto(<redacted>)';
}

/// DESIGN_SYSTEM §6 `CpBeforeAfter` (mobile: swipe): the citizen's photo
/// ("Before") and the crew's completion photo ("After"), each with its
/// capture time. A missing or broken photo shows "Photo not available" (no
/// broken image) and calls [onImageError] (e.g. to fetch fresh URLs once).
/// A tap opens the photo full size.
class CpBeforeAfter extends StatefulWidget {
  const new({required this.before, required this.after, this.onImageError, super.key});

  final CpComparePhoto before;
  final CpComparePhoto after;
  final VoidCallback? onImageError;

  @override
  State<CpBeforeAfter> createState() => _CpBeforeAfterState();
}

class _CpBeforeAfterState extends State<CpBeforeAfter> {
  final _pages = PageController();
  int _page = 0;

  @override
  void dispose() {
    _pages.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final c = CpSemanticColors.of(context);
    final panes = [(l10n.feedbackBefore, widget.before), (l10n.feedbackAfter, widget.after)];
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        ClipRRect(
          borderRadius: BorderRadius.circular(CpRadius.md),
          child: AspectRatio(
            aspectRatio: 4 / 3,
            child: PageView(
              key: const Key('beforeAfter.pages'),
              controller: _pages,
              onPageChanged: (i) => setState(() => _page = i),
              children: [
                for (final (i, (label, photo)) in panes.indexed)
                  _Pane(key: Key('beforeAfter.${i == 0 ? 'before' : 'after'}'), label: label, photo: photo, onError: widget.onImageError),
              ],
            ),
          ),
        ),
        const SizedBox(height: CpSpace.s2),
        Row(
          children: [
            for (final (i, (label, _)) in panes.indexed) ...[
              if (i > 0) const SizedBox(width: CpSpace.s2),
              _Tab(
                label: label,
                selected: _page == i,
                onTap: () => _pages.animateToPage(i, duration: CpMotion.base, curve: Curves.easeOut),
              ),
            ],
            const SizedBox(width: CpSpace.s3),
            Expanded(
              child: Text(l10n.feedbackCompareHint, style: CpText.of(CpType.caption).copyWith(color: c.textMuted)),
            ),
          ],
        ),
      ],
    );
  }
}

class _Tab extends StatelessWidget {
  const new({required this.label, required this.selected, required this.onTap});

  final String label;
  final bool selected;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return Semantics(
      button: true,
      selected: selected,
      child: InkWell(
        onTap: onTap,
        borderRadius: BorderRadius.circular(CpRadius.full),
        child: Container(
          constraints: const BoxConstraints(minHeight: CpSize.touchTargetMobile),
          alignment: Alignment.center,
          padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s3),
          child: Container(
            padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s3, vertical: CpSpace.s1),
            decoration: BoxDecoration(
              color: selected ? c.primarySubtle : c.surfaceSunken,
              borderRadius: BorderRadius.circular(CpRadius.full),
            ),
            child: Text(label, style: CpText.of(CpType.label).copyWith(color: selected ? c.primary : c.textMuted)),
          ),
        ),
      ),
    );
  }
}

/// "Photo not available" placeholder.
class _Missing extends StatelessWidget {
  const new();

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    return ColoredBox(
      key: const Key('beforeAfter.missing'),
      color: c.surfaceSunken,
      child: Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(PhosphorIconsRegular.imageBroken, size: CpSpace.s10, color: c.textMuted),
            const SizedBox(height: CpSpace.s2),
            Text(AppLocalizations.of(context).feedbackPhotoNotAvailable, style: CpText.of(CpType.body).copyWith(color: c.textMuted)),
          ],
        ),
      ),
    );
  }
}

class _Pane extends StatelessWidget {
  const new({required this.label, required this.photo, this.onError, super.key});

  final String label;
  final CpComparePhoto photo;
  final VoidCallback? onError;

  Widget _image({BoxFit fit = BoxFit.cover}) => photo.url == null
      ? const _Missing()
      : Image.network(
          photo.url!,
          fit: fit,
          errorBuilder: (context, error, stack) {
            onError?.call();
            return const _Missing();
          },
        );

  @override
  Widget build(BuildContext context) {
    final c = CpSemanticColors.of(context);
    final at = photo.takenAt;
    final time = at == null ? null : DateFormat.yMMMd(Localizations.localeOf(context).toLanguageTag()).add_Hm().format(at.toLocal());
    return Semantics(
      image: true,
      label: time == null ? label : '$label, $time',
      child: GestureDetector(
        onTap: photo.url == null ? null : () => _openFull(context),
        child: Stack(
          fit: StackFit.expand,
          children: [
            _image(),
            PositionedDirectional(
              start: 0,
              end: 0,
              bottom: 0,
              child: Container(
                color: c.text.withValues(alpha: 0.6),
                padding: const EdgeInsetsDirectional.symmetric(horizontal: CpSpace.s3, vertical: CpSpace.s2),
                child: Text(
                  time == null ? label : '$label · $time',
                  key: const Key('beforeAfter.caption'),
                  style: CpText.of(CpType.caption).copyWith(color: c.textInverse),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Future<void> _openFull(BuildContext context) => showDialog<void>(
    context: context,
    builder: (context) {
      final c = CpSemanticColors.of(context);
      return Dialog.fullscreen(
        key: const Key('beforeAfter.full'),
        backgroundColor: c.text,
        child: Stack(
          children: [
            Positioned.fill(
              child: InteractiveViewer(child: _image(fit: BoxFit.contain)),
            ),
            PositionedDirectional(
              top: CpSpace.s2,
              end: CpSpace.s2,
              child: SafeArea(
                child: IconButton(
                  tooltip: AppLocalizations.of(context).feedbackPhotoClose,
                  icon: Icon(PhosphorIconsRegular.x, color: c.textInverse),
                  onPressed: () => Navigator.of(context).pop(),
                ),
              ),
            ),
          ],
        ),
      );
    },
  );
}
