import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/markdown_viewer.dart';
import 'package:mobile_app/features/documentations/providers/documentation_catalog_provider.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';

final historicalVersionProvider = FutureProvider.family<
    DocumentationVersionModel, ({int documentationId, int versionId})>((ref, params) async {
  final api = ref.watch(documentationApiServiceProvider);
  return await api.getHistoricalVersion(params.documentationId, params.versionId);
});

class HistoricalVersionScreen extends ConsumerWidget {
  final int documentationId;
  final int versionId;

  const HistoricalVersionScreen({
    super.key,
    required this.documentationId,
    required this.versionId,
  });

  void _copyToClipboard(BuildContext context, String content) {
    Clipboard.setData(ClipboardData(text: content));
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Markdown copied to clipboard!'),
        duration: Duration(seconds: 2),
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final versionAsync = ref.watch(
      historicalVersionProvider((documentationId: documentationId, versionId: versionId)),
    );

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text('Historical Snapshot v$versionId'),
        actions: [
          versionAsync.whenOrNull(
                data: (v) => IconButton(
                  icon: const Icon(Icons.copy_rounded, color: AppColors.textSecondary),
                  tooltip: 'Copy Markdown',
                  onPressed: () => _copyToClipboard(context, v.content ?? ''),
                ),
              ) ??
              const SizedBox.shrink(),
        ],
      ),
      body: SafeArea(
        child: versionAsync.when(
          loading: () => const LoadingIndicator(message: 'Loading historical snapshot...'),
          error: (err, _) => ErrorView(
            message: 'Failed to load historical version $versionId: $err',
            onRetry: () => ref.refresh(
              historicalVersionProvider((documentationId: documentationId, versionId: versionId)),
            ),
          ),
          data: (version) {
            final content = version.content ?? version.aiGeneratedContent ?? '';

            return ListView(
              padding: const EdgeInsets.all(16),
              children: [
                // Read-only indicator banner
                Container(
                  padding: const EdgeInsets.all(14),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceSubtle,
                    borderRadius: BorderRadius.circular(12),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    children: [
                      const Icon(Icons.lock_outline_rounded, color: AppColors.textSecondary, size: 20),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              'Read-Only Historical Snapshot (v${version.versionNumber})',
                              style: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w700),
                            ),
                            const SizedBox(height: 2),
                            Text(
                              'Generated on ${DateFormatter.formatFull(version.createdAt)} for commit ${TextUtils.shortSha(version.sourceCommitSha)}.',
                              style: AppTypography.caption,
                            ),
                          ],
                        ),
                      ),
                      StatusBadge(status: version.status, showDot: false),
                    ],
                  ),
                ),
                const SizedBox(height: 16),

                // Markdown Content
                MarkdownViewer(markdown: content),
                const SizedBox(height: 32),
              ],
            );
          },
        ),
      ),
    );
  }
}
