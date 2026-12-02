import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';

class StaleDocumentationBanner extends StatelessWidget {
  final DocumentationStatusModel status;
  final VoidCallback onUpdateDocumentation;

  const StaleDocumentationBanner({
    super.key,
    required this.status,
    required this.onUpdateDocumentation,
  });

  @override
  Widget build(BuildContext context) {
    if (!status.isStale) return const SizedBox.shrink();

    return Container(
      padding: const EdgeInsets.all(14),
      decoration: BoxDecoration(
        color: AppColors.warningBg,
        borderRadius: BorderRadius.circular(12),
        border: Border.all(color: AppColors.warningBorder),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              const Icon(Icons.warning_amber_rounded, color: AppColors.warning, size: 20),
              const SizedBox(width: 8),
              Text(
                'Documentation Stale',
                style: AppTypography.labelMedium.copyWith(
                  fontWeight: FontWeight.w700,
                  color: AppColors.warning,
                ),
              ),
              const Spacer(),
              if (status.divergenceCommitsCount > 0)
                Container(
                  padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                  decoration: BoxDecoration(
                    color: Colors.white,
                    borderRadius: BorderRadius.circular(8),
                    border: Border.all(color: AppColors.warningBorder),
                  ),
                  child: Text(
                    '+${status.divergenceCommitsCount} commits',
                    style: AppTypography.caption.copyWith(
                      fontWeight: FontWeight.w600,
                      color: AppColors.warning,
                      fontSize: 10,
                    ),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'New codebase commits have landed on main since active version v${status.activeVersionNumber ?? 1} (commit ${TextUtils.shortSha(status.docCommitSha)}).',
            style: AppTypography.bodySmall.copyWith(fontSize: 12),
          ),
          const SizedBox(height: 12),
          SizedBox(
            width: double.infinity,
            child: ElevatedButton.icon(
              style: ElevatedButton.styleFrom(
                backgroundColor: AppColors.warning,
                foregroundColor: Colors.white,
                padding: const EdgeInsets.symmetric(vertical: 8),
              ),
              onPressed: onUpdateDocumentation,
              icon: const Icon(Icons.sync_rounded, size: 16),
              label: Text(
                'Update Stale Document (v${(status.activeVersionNumber ?? 0) + 1})',
                style: AppTypography.labelMedium.copyWith(color: Colors.white),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

