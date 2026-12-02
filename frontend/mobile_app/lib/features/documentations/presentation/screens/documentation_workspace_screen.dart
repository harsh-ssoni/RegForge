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
          if (ok) {
            return ref.read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId))).commitResult;
          }
          return null;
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
          'This will trigger a new AI documentation version via Ollama using the latest commit and hybrid context. Existing manual edits in this version will not be overwritten.',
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
            : state.error != null
                ? ErrorView(
                    message: state.error!,
                    onRetry: () => ref
                        .read(documentationWorkspaceProvider((projectId: projectId, versionId: versionId)).notifier)
                        .load(),
                  )
                : ListView(
                    padding: const EdgeInsets.all(16),
                    children: [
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

                      // Actions Block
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
    );
  }
}
