import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/features/projects/presentation/widgets/analysis_summary_card.dart';
import 'package:mobile_app/features/projects/presentation/widgets/stale_documentation_banner.dart';
import 'package:mobile_app/features/projects/providers/project_details_provider.dart';
import 'package:mobile_app/features/projects/providers/projects_provider.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';
import 'package:url_launcher/url_launcher.dart';

class ProjectDetailsScreen extends ConsumerWidget {
  final int projectId;

  const ProjectDetailsScreen({
    super.key,
    required this.projectId,
  });

  Future<void> _showActionTokenDialog(BuildContext context, WidgetRef ref) async {
    try {
      final token = await ref.read(projectApiServiceProvider).getActionToken(projectId);

      if (context.mounted) {
        showDialog(
          context: context,
          builder: (context) => AlertDialog(
            backgroundColor: Colors.white,
            shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
            title: Row(
              children: [
                const Icon(Icons.circle_notifications_rounded, color: AppColors.primaryPurple, size: 24),
                const SizedBox(width: 8),
                const Text('GitHub Actions Token', style: AppTypography.h4),
              ],
            ),
            content: Column(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                const Text(
                  'Use this HMAC token in your repository secret REGFORGE_PROJECT_TOKEN to enable CI PR checks and automatic documentation sync.',
                  style: AppTypography.bodySmall,
                ),
                const SizedBox(height: 14),
                Container(
                  padding: const EdgeInsets.all(12),
                  decoration: BoxDecoration(
                    color: AppColors.surfaceSubtle,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.border),
                  ),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          token,
                          style: AppTypography.code.copyWith(fontSize: 11, color: AppColors.primaryPurple),
                          maxLines: 2,
                          overflow: TextOverflow.ellipsis,
                        ),
                      ),
                      IconButton(
                        icon: const Icon(Icons.copy_rounded, size: 18, color: AppColors.primaryPurple),
                        onPressed: () {
                          Clipboard.setData(ClipboardData(text: token));
                          ScaffoldMessenger.of(context).showSnackBar(
                            const SnackBar(
                              content: Text('Action token copied to clipboard!'),
                              duration: Duration(seconds: 2),
                            ),
                          );
                        },
                      ),
                    ],
                  ),
                ),
              ],
            ),
            actions: [
              TextButton(
                onPressed: () => Navigator.of(context).pop(),
                child: const Text('Close'),
              ),
            ],
          ),
        );
      }
    } catch (e) {
      if (context.mounted) {
        ScaffoldMessenger.of(context).showSnackBar(
          SnackBar(content: Text('Failed to fetch action token: $e')),
        );
      }
    }
  }

  Future<void> _openRepoUrl(String? url) async {
    if (url != null && url.isNotEmpty) {
      final uri = Uri.parse(url);
      if (await canLaunchUrl(uri)) {
        await launchUrl(uri, mode: LaunchMode.externalApplication);
      }
    }
  }

  Future<void> _generate(BuildContext context, WidgetRef ref) async {
    if (ref.read(projectDetailsProvider(projectId)).isGenerating) return;
    final notifier = ref.read(projectDetailsProvider(projectId).notifier);
    final response = await notifier.generateDocumentation();
    if (!context.mounted) return;
    if (response != null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(
          content: Text('Generation queued. You will get a notification when it is ready.'),
        ),
      );
      context.push('/documentations/project/$projectId/version/${response.versionId}');
    } else {
      final error = ref.read(projectDetailsProvider(projectId)).error;
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(error ?? 'Could not start documentation generation.')),
      );
    }
  }

  /// Stale docs: analyze the newest commit, then generate from it.
  Future<void> _analyzeAndRegenerate(BuildContext context, WidgetRef ref) async {
    final current = ref.read(projectDetailsProvider(projectId));
    if (current.isAnalyzing || current.isGenerating) return; // ignore repeat taps
    final notifier = ref.read(projectDetailsProvider(projectId).notifier);
    final ok = await notifier.triggerAnalysis();
    if (!context.mounted) return;
    if (!ok) {
      ScaffoldMessenger.of(context).showSnackBar(
        SnackBar(content: Text(ref.read(projectDetailsProvider(projectId)).error ?? 'Analysis failed.')),
      );
      return;
    }
    await _generate(context, ref);
  }

  Widget _buildDocumentationCard(BuildContext context, WidgetRef ref, ProjectDetailsState state) {
    final doc = state.docStatus;
    final hasDocs = doc?.hasDocumentation ?? false;
    final latestVersionId = doc?.latestVersionId;

    return Container(
      padding: const EdgeInsets.all(16),
      decoration: BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.circular(14),
        border: Border.all(color: AppColors.border),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.description_outlined, size: 18, color: AppColors.primaryPurple),
              const SizedBox(width: 8),
              Expanded(
                child: Text(
                  hasDocs ? 'Documentation v${doc!.versionNumber ?? 1}' : 'No documentation yet',
                  style: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w700),
                ),
              ),
              if (hasDocs) StatusBadge(status: doc!.isStale ? 'stale' : doc.status),
            ],
          ),
          if (hasDocs && doc!.sourceCommitSha != null) ...[
            const SizedBox(height: 6),
            Text('Generated from commit ${TextUtils.shortSha(doc.sourceCommitSha)}', style: AppTypography.caption),
          ],
          if (!hasDocs) ...[
            const SizedBox(height: 6),
            const Text(
              'Generate repository documentation from the latest analysis. It is stored in RegForge and shown here and on the web dashboard.',
              style: AppTypography.bodySmall,
            ),
          ],
          const SizedBox(height: 14),
          if (latestVersionId != null) ...[
            AppButton(
              label: doc!.isGenerating ? 'View generation progress' : 'Open latest documentation',
              icon: const Icon(Icons.menu_book_rounded, size: 18, color: Colors.white),
              width: double.infinity,
              onPressed: () => context.push('/documentations/project/$projectId/version/$latestVersionId'),
            ),
            const SizedBox(height: 10),
          ],
          AppButton(
            label: hasDocs ? 'Regenerate documentation' : 'Generate documentation',
            variant: latestVersionId != null ? AppButtonVariant.secondary : AppButtonVariant.primary,
            icon: Icon(
              Icons.auto_awesome,
              size: 18,
              color: latestVersionId != null ? AppColors.primaryPurple : Colors.white,
            ),
            width: double.infinity,
            isLoading: state.isGenerating,
            onPressed: state.canGenerate ? () => _generate(context, ref) : null,
          ),
          if (state.generateBlockedReason != null) ...[
            const SizedBox(height: 6),
            Text(state.generateBlockedReason!, style: AppTypography.caption),
          ],
        ],
      ),
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final state = ref.watch(projectDetailsProvider(projectId));

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: Text(state.project?.name ?? 'Project #$projectId'),
        actions: [
          IconButton(
            icon: const Icon(Icons.key_rounded, color: AppColors.primaryPurple),
            tooltip: 'GitHub Actions Token',
            onPressed: () => _showActionTokenDialog(context, ref),
          ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryPurple,
          onRefresh: () => ref.read(projectDetailsProvider(projectId).notifier).load(),
          child: state.isLoading
              ? const LoadingIndicator(message: 'Loading project intelligence...')
              : state.error != null && state.project == null
                  ? ErrorView(
                      message: state.error!,
                      onRetry: () => ref.read(projectDetailsProvider(projectId).notifier).load(),
                    )
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        // Project Overview Card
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
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(state.project?.name ?? 'Untitled Project', style: AppTypography.h3),
                              if (state.project?.description != null) ...[
                                const SizedBox(height: 6),
                                Text(state.project!.description!, style: AppTypography.bodySmall),
                              ],
                              const SizedBox(height: 14),
                              const Divider(height: 1),
                              const SizedBox(height: 12),
                              Row(
                                children: [
                                  const Icon(Icons.code_rounded, size: 16, color: AppColors.primaryPurple),
                                  const SizedBox(width: 6),
                                  Expanded(
                                    child: Text(
                                      state.project?.repositoryName ?? 'Repository',
                                      style: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w600),
                                    ),
                                  ),
                                  if (state.project?.repositoryUrl != null)
                                    IconButton(
                                      icon: const Icon(Icons.open_in_new_rounded, size: 16, color: AppColors.textSecondary),
                                      onPressed: () => _openRepoUrl(state.project?.repositoryUrl),
                                    ),
                                ],
                              ),
                              Row(
                                children: [
                                  const Icon(Icons.calendar_today_rounded, size: 14, color: AppColors.textMuted),
                                  const SizedBox(width: 6),
                                  Text(
                                    'Connected ${DateFormatter.formatRelative(state.project?.createdAt)}',
                                    style: AppTypography.caption,
                                  ),
                                ],
                              ),
                            ],
                          ),
                        ),

                        // Stale Documentation Alert Banner
                        // Hidden while a generation is queued/running; it comes back only
                        // when a new commit makes the documentation stale again.
                        if (state.docStatus != null &&
                            state.docStatus!.isStale &&
                            !state.docStatus!.isGenerating) ...[
                          const SizedBox(height: 16),
                          StaleDocumentationBanner(
                            status: state.docStatus!,
                            onUpdateDocumentation: () => _analyzeAndRegenerate(context, ref),
                            isBusy: state.isAnalyzing || state.isGenerating,
                          ),
                        ],

                        const SizedBox(height: 24),
                        const Text('Documentation', style: AppTypography.h4),
                        const SizedBox(height: 10),
                        _buildDocumentationCard(context, ref, state),

                        const SizedBox(height: 24),
                        const Text('Latest Codebase Analysis', style: AppTypography.h4),
                        const SizedBox(height: 10),

                        // Analysis Summary
                        if (state.latestAnalysis != null)
                          AnalysisSummaryCard(analysis: state.latestAnalysis!)
                        else
                          Container(
                            padding: const EdgeInsets.all(20),
                            decoration: BoxDecoration(
                              color: Colors.white,
                              borderRadius: BorderRadius.circular(12),
                              border: Border.all(color: AppColors.border),
                            ),
                            child: Center(
                              child: Column(
                                children: [
                                  const Icon(Icons.analytics_outlined, color: AppColors.textMuted, size: 36),
                                  const SizedBox(height: 8),
                                  Text(
                                    'No analysis recorded for this project.',
                                    style: AppTypography.bodySmall.copyWith(color: AppColors.textMuted),
                                  ),
                                ],
                              ),
                            ),
                          ),

                        const SizedBox(height: 24),

                        // Action Buttons
                        Row(
                          children: [
                            Expanded(
                              child: AppButton(
                                label: 'Run Analysis',
                                icon: const Icon(Icons.play_arrow_rounded, size: 18, color: Colors.white),
                                isLoading: state.isAnalyzing,
                                onPressed: state.isAnalyzing ? null : () async {
                                  final success = await ref
                                      .read(projectDetailsProvider(projectId).notifier)
                                      .triggerAnalysis();
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                        content: Text(
                                          success
                                              ? 'Analysis completed for the latest commit.'
                                              : (ref.read(projectDetailsProvider(projectId)).error ?? 'Analysis failed.'),
                                        ),
                                      ),
                                    );
                                  }
                                },
                              ),
                            ),
                            const SizedBox(width: 12),
                            Expanded(
                              child: AppButton(
                                label: 'Docs Catalog',
                                variant: AppButtonVariant.secondary,
                                icon: const Icon(Icons.description_outlined, size: 18, color: AppColors.primaryPurple),
                                onPressed: () => context.go('/documentations'),
                              ),
                            ),
                          ],
                        ),
                        const SizedBox(height: 24),
                      ],
                    ),
        ),
      ),
    );
  }
}
