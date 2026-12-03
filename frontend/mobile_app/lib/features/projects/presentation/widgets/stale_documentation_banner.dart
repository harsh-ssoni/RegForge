import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';

class StaleDocumentationBanner extends StatelessWidget {
  final DocumentationStatusModel status;
  final VoidCallback onUpdateDocumentation;

  /// True while analysis/generation is in progress: the button shows a
  /// spinner and ignores taps (a second tap used to queue a duplicate).
  final bool isBusy;

  const StaleDocumentationBanner({
    super.key,
    required this.status,
    required this.onUpdateDocumentation,
    this.isBusy = false,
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
            ],
          ),
          const SizedBox(height: 8),
          Text(
            'The repository moved to ${TextUtils.shortSha(status.currentCommitSha)} since v${status.versionNumber ?? 1} was generated from ${TextUtils.shortSha(status.sourceCommitSha)}.',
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
              onPressed: isBusy ? null : onUpdateDocumentation,
              icon: const Icon(Icons.sync_rounded, size: 16),
              label: Text(
                'Analyze & Regenerate (v${(status.versionNumber ?? 0) + 1})',
                style: AppTypography.labelMedium.copyWith(color: Colors.white),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

