import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/commit_dialog.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/generation_progress_card.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/markdown_editor_sheet.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/markdown_viewer.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/version_history_sheet.dart';
import 'package:mobile_app/features/documentations/providers/documentation_workspace_provider.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';

class DocumentationWorkspaceScreen extends ConsumerWidget {
  final int projectId;
  final int versionId;

  const DocumentationWorkspaceScreen({
    super.key,
    required this.projectId,
    required this.versionId,
  });

  void _openEditorSheet(BuildContext context, WidgetRef ref, DocumentationWorkspaceState state) {
    showModalBottomSheet<bool>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      backgroundColor: Colors.transparent,
      builder: (context) => MarkdownEditorSheet(
        initialContent: state.editedContent,
        isSaving: state.isSaving,
        onSave: (content) async {
          ref.read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier)
              .updateDraftContent(content);
          return await ref
              .read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier)
              .saveDraft();
        },
      ),
    );
  }

  void _openCommitDialog(BuildContext context, WidgetRef ref, DocumentationWorkspaceState state) {
    showDialog<bool>(
      context: context,
      builder: (context) => CommitDialog(
        versionNumber: state.version?.versionNumber ?? 1,
        isCommitting: state.isCommitting,
        onCommit: ({
          required String filePath,
          required String commitMessage,
          required String branch,
        }) async {
          final notifier = ref.read(
            documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier,
          );
          final ok = await notifier.commitToGitHub(
            filePath: filePath,
            commitMessage: commitMessage,
            branch: branch,
          );
          final after = ref.read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)));
          if (ok) return after.commitResult;
          // Surface the server's reason in the dialog instead of a generic error.
          throw _CommitError(after.error ?? 'Commit could not be processed.');
        },
      ),
    );
  }

  void _openHistorySheet(BuildContext context, DocumentationWorkspaceState state) {
    showModalBottomSheet(
      context: context,
      isScrollControlled: true,
      backgroundColor: Colors.transparent,
      builder: (context) => VersionHistorySheet(
        versions: state.allVersions,
        currentVersionId: versionId,
        documentationId: state.version?.documentationId ?? 0,
        projectId: projectId,
      ),
    );
  }

  Future<void> _confirmRegenerate(BuildContext context, WidgetRef ref, DocumentationWorkspaceState state) async {
    final confirmed = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: const Text('Regenerate Documentation with AI?', style: AppTypography.h4),
        content: const Text(
          'This creates a new documentation version from the same analysed commit using Ollama and the hybrid graph + vector context. The current version and any edits to it are kept in history. You will be notified when it is ready.',
          style: AppTypography.bodySmall,
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: const Text('Cancel'),
          ),
          ElevatedButton(
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.error,
              foregroundColor: Colors.white,
            ),
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Regenerate AI'),
          ),
        ],
      ),
    );

    if (confirmed == true && state.version?.analysisId != null) {
      final notifier = ref.read(
        documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier,
      );
      await notifier.regenerateAI(state.version!.analysisId!);
    }
  }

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
    final state = ref.watch(
      documentationWorkspaceProvider((projectId: projectId, versionId: versionId)),
    );

    final version = state.version;
    final content = state.editedContent;
    final words = TextUtils.countWords(content);
    final lines = TextUtils.countLines(content);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              version != null ? 'Documentation (v${version.versionNumber})' : 'Documentation Workspace',
              style: AppTypography.h4,
            ),
            Text(
              'Commit: ${TextUtils.shortSha(version?.sourceCommitSha)}',
              style: AppTypography.caption,
            ),
          ],
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.history_rounded, color: AppColors.primaryPurple),
            tooltip: 'Version History',
            onPressed: () => _openHistorySheet(context, state),
          ),
          IconButton(
            icon: const Icon(Icons.copy_rounded, color: AppColors.textSecondary),
            tooltip: 'Copy Markdown',
            onPressed: () => _copyToClipboard(context, content),
          ),
        ],
      ),
      body: SafeArea(
        child: state.isLoading
            ? const LoadingIndicator(message: 'Loading workspace...')
            : state.error != null && version == null
                ? ErrorView(
                    message: state.error!,
                    onRetry: () => ref
                        .read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier)
                        .load(),
                  )
                : RefreshIndicator(
                    color: AppColors.primaryPurple,
                    onRefresh: () => ref
                        .read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier)
                        .load(),
                    child: ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
                      // Errors from actions (save/commit/regenerate) keep the document visible.
                      if (state.error != null) ...[
                        _InlineMessage(
                          icon: Icons.error_outline_rounded,
                          color: AppColors.error,
                          background: AppColors.errorBg,
                          text: state.error!,
                        ),
                        const SizedBox(height: 16),
                      ],

                      if (version != null && version.isFailed) ...[
                        _InlineMessage(
                          icon: Icons.report_gmailerrorred_rounded,
                          color: AppColors.error,
                          background: AppColors.errorBg,
                          text: '${version.failureReason ?? 'Documentation generation failed.'} '
                              'Check that Ollama, Qdrant and Neo4j are running (Profile > System Health), then retry.',
                        ),
                        const SizedBox(height: 12),
                        AppButton(
                          label: 'Retry generation',
                          icon: const Icon(Icons.refresh_rounded, size: 18, color: Colors.white),
                          width: double.infinity,
                          onPressed: version.analysisId == null
                              ? null
                              : () => _confirmRegenerate(context, ref, state),
                        ),
                        const SizedBox(height: 16),
                      ],

                      // Active Generation Progress Card
                      if (state.isInProgress) ...[
                        GenerationProgressCard(
                          elapsedSeconds: state.elapsedSeconds,
                          stage: state.progressStage,
                          status: version?.status ?? 'queued',
                        ),
                        const SizedBox(height: 16),
                      ],

                      // Metadata & Stats Header
                      Container(
                        padding: const EdgeInsets.all(14),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(12),
                          border: Border.all(color: AppColors.border),
                        ),
                        child: Row(
                          children: [
                            StatusBadge(status: version?.status ?? 'ready', showDot: true),
                            const SizedBox(width: 12),
                            Text('$words words', style: AppTypography.caption),
                            const Text(' • ', style: AppTypography.caption),
                            Text('$lines lines', style: AppTypography.caption),
                            const Spacer(),
                            if (version?.modelName != null)
                              Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(
                                  color: AppColors.surfaceSubtle,
                                  borderRadius: BorderRadius.circular(4),
                                ),
                                child: Text(
                                  version!.modelName!,
                                  style: AppTypography.code.copyWith(fontSize: 10, color: AppColors.textSecondary),
                                ),
                              ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 16),

                      // Document Markdown Content
                      MarkdownViewer(markdown: content),
                      const SizedBox(height: 24),

                      // Actions Block (only meaningful for a finished document)
                      if (state.isReady)
                      Container(
                        padding: const EdgeInsets.all(16),
                        decoration: BoxDecoration(
                          color: Colors.white,
                          borderRadius: BorderRadius.circular(14),
                          border: Border.all(color: AppColors.border),
                          boxShadow: const [
                            BoxShadow(
                              color: AppColors.shadow,
                              blurRadius: 10,
                              offset: Offset(0, 3),
                            ),
                          ],
                        ),
                        child: Column(
                          children: [
                            AppButton(
                              label: 'Approve & Commit Changes',
                              variant: AppButtonVariant.primary,
                              width: double.infinity,
                              icon: const Icon(Icons.cloud_upload_rounded, color: Colors.white, size: 18),
                              onPressed: () => _openCommitDialog(context, ref, state),
                            ),
                            const SizedBox(height: 10),
                            Row(
                              children: [
                                Expanded(
                                  child: AppButton(
                                    label: 'Edit Content',
                                    variant: AppButtonVariant.outline,
                                    icon: const Icon(Icons.edit_note_rounded, size: 18),
                                    onPressed: () => _openEditorSheet(context, ref, state),
                                  ),
                                ),
                                const SizedBox(width: 10),
                                Expanded(
                                  child: AppButton(
                                    label: 'Revise with AI',
                                    variant: AppButtonVariant.danger,
                                    icon: const Icon(Icons.auto_awesome, size: 16, color: AppColors.error),
                                    onPressed: () => _confirmRegenerate(context, ref, state),
                                  ),
                                ),
                              ],
                            ),
                          ],
                        ),
                      ),
                      const SizedBox(height: 32),
                    ],
                  ),
                  ),
      ),
    );
  }
}

class _InlineMessage extends StatelessWidget {
  final IconData icon;
  final Color color;
  final Color background;
  final String text;

  const _InlineMessage({
    required this.icon,
    required this.color,
    required this.background,
    required this.text,
  });

  @override
  Widget build(BuildContext context) => Container(
        padding: const EdgeInsets.all(12),
        decoration: BoxDecoration(color: background, borderRadius: BorderRadius.circular(10)),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Icon(icon, color: color, size: 20),
            const SizedBox(width: 10),
            Expanded(child: Text(text, style: AppTypography.bodySmall.copyWith(color: AppColors.textPrimary))),
          ],
        ),
      );
}

class _CommitError implements Exception {
  final String message;
  const _CommitError(this.message);

  @override
  String toString() => message;
}
