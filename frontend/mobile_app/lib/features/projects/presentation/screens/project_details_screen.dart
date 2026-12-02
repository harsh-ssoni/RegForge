import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/features/projects/presentation/widgets/analysis_summary_card.dart';
import 'package:mobile_app/features/projects/presentation/widgets/stale_documentation_banner.dart';
import 'package:mobile_app/features/projects/providers/project_details_provider.dart';
import 'package:mobile_app/features/projects/providers/projects_provider.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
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
              : state.error != null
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
                        if (state.docStatus != null && state.docStatus!.isStale) ...[
                          const SizedBox(height: 16),
                          StaleDocumentationBanner(
                            status: state.docStatus!,
                            onUpdateDocumentation: () => context.go('/documentations'),
                          ),
                        ],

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
                                onPressed: () async {
                                  final success = await ref
                                      .read(projectDetailsProvider(projectId).notifier)
                                      .triggerAnalysis();
                                  if (context.mounted) {
                                    ScaffoldMessenger.of(context).showSnackBar(
                                      SnackBar(
                                        content: Text(
                                          success
                                              ? 'Repository analysis started!'
                                              : 'Failed to start analysis.',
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
