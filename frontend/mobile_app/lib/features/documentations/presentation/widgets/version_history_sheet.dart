import 'package:flutter/material.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';

class VersionHistorySheet extends StatelessWidget {
  final List<DocumentationVersionModel> versions;
  final int currentVersionId;
  final int documentationId;

  /// When given, the newest version and any version still being generated
  /// open in the live workspace (progress, commit, edit, regenerate) instead
  /// of the read-only snapshot view.
  final int? projectId;

  const VersionHistorySheet({
    super.key,
    required this.versions,
    required this.currentVersionId,
    required this.documentationId,
    this.projectId,
  });

  @override
  Widget build(BuildContext context) {
    return Container(
      decoration: const BoxDecoration(
        color: Colors.white,
        borderRadius: BorderRadius.vertical(top: Radius.circular(20)),
      ),
      padding: const EdgeInsets.symmetric(vertical: 20, horizontal: 16),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            mainAxisAlignment: MainAxisAlignment.spaceBetween,
            children: [
              Row(
                children: [
                  const Icon(Icons.history_rounded, color: AppColors.primaryPurple, size: 22),
                  const SizedBox(width: 8),
                  Text('Version History (${versions.length})', style: AppTypography.h3),
                ],
              ),
              IconButton(
                icon: const Icon(Icons.close_rounded),
                onPressed: () => Navigator.of(context).pop(),
              ),
            ],
          ),
          const SizedBox(height: 6),
          const Text(
            'Immutable documentation snapshots produced by previous AI generations and commits.',
            style: AppTypography.bodySmall,
          ),
          const SizedBox(height: 16),
          const Divider(height: 1),
          const SizedBox(height: 8),

          Flexible(
            child: ListView.separated(
              shrinkWrap: true,
              itemCount: versions.length,
              separatorBuilder: (context, index) => const Divider(height: 1),
              itemBuilder: (context, index) {
                final v = versions[index];
                final isCurrent = v.id == currentVersionId;

                return ListTile(
                  contentPadding: const EdgeInsets.symmetric(horizontal: 4, vertical: 4),
                  leading: CircleAvatar(
                    backgroundColor: isCurrent ? AppColors.lightPurpleBg : AppColors.surfaceSubtle,
                    child: Text(
                      'v${v.versionNumber}',
                      style: AppTypography.labelMedium.copyWith(
                        color: isCurrent ? AppColors.primaryPurple : AppColors.textSecondary,
                        fontWeight: FontWeight.w700,
                      ),
                    ),
                  ),
                  title: Row(
                    children: [
                      Text('Version ${v.versionNumber}', style: AppTypography.labelMedium),
                      const SizedBox(width: 8),
                      if (isCurrent)
                        Container(
                          padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                          decoration: BoxDecoration(
                            color: AppColors.lightPurpleBg,
                            borderRadius: BorderRadius.circular(4),
                          ),
                          child: Text(
                            'CURRENT',
                            style: AppTypography.labelSmall.copyWith(
                              fontSize: 9,
                              color: AppColors.primaryPurple,
                              fontWeight: FontWeight.w700,
                            ),
                          ),
                        ),
                    ],
                  ),
                  subtitle: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      const SizedBox(height: 2),
                      Text(
                        'Commit: ${TextUtils.shortSha(v.sourceCommitSha)} • ${DateFormatter.formatRelative(v.createdAt)}',
                        style: AppTypography.caption,
                      ),
                    ],
                  ),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      StatusBadge(status: v.status, showDot: false),
                      const SizedBox(width: 4),
                      const Icon(Icons.chevron_right_rounded, color: AppColors.textMuted),
                    ],
                  ),
                  onTap: () {
                    final router = GoRouter.of(context);
                    Navigator.of(context).pop();
                    if (isCurrent) return;
                    final isNewest = versions.every((o) => o.versionNumber <= v.versionNumber);
                    if (projectId != null && (v.isInProgress || isNewest)) {
                      // Replace the current workspace so Back returns to the catalog.
                      router.pushReplacement('/documentations/project/$projectId/version/${v.id}');
                    } else {
                      router.push('/documentations/$documentationId/history/${v.id}');
                    }
                  },
                );
              },
            ),
          ),
        ],
      ),
    );
  }
}

