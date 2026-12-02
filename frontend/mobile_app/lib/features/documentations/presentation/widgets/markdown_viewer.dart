import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:flutter_markdown/flutter_markdown.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:url_launcher/url_launcher.dart';

class MarkdownViewer extends StatelessWidget {
  final String markdown;

  const MarkdownViewer({
    super.key,
    required this.markdown,
  });

  Future<void> _launchUrl(String? url) async {
    if (url != null && url.isNotEmpty) {
      final uri = Uri.parse(url);
      if (await canLaunchUrl(uri)) {
        await launchUrl(uri, mode: LaunchMode.externalApplication);
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    if (markdown.trim().isEmpty) {
      return Container(
        padding: const EdgeInsets.all(32),
        decoration: BoxDecoration(
          color: Colors.white,
          borderRadius: BorderRadius.circular(14),
          border: Border.all(color: AppColors.border),
        ),
        child: const Center(
          child: Column(
            children: [
              Icon(Icons.notes_rounded, size: 40, color: AppColors.textMuted),
              SizedBox(height: 12),
              Text(
                'No documentation content synthesized yet.',
                style: AppTypography.bodySmall,
              ),
            ],
          ),
        ),
      );
    }

    return Container(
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
      padding: const EdgeInsets.all(20),
      child: MarkdownBody(
        data: markdown,
        selectable: true,
        onTapLink: (text, href, title) => _launchUrl(href),
        styleSheet: MarkdownStyleSheet(
          h1: AppTypography.h1.copyWith(fontSize: 22, color: AppColors.textPrimary),
          h2: AppTypography.h2.copyWith(fontSize: 18, color: AppColors.textPrimary),
          h3: AppTypography.h3.copyWith(fontSize: 16, color: AppColors.textPrimary),
          h4: AppTypography.h4.copyWith(fontSize: 14, color: AppColors.textPrimary),
          p: AppTypography.bodyMedium.copyWith(color: AppColors.textPrimary, height: 1.6),
          code: AppTypography.code.copyWith(
            fontSize: 12,
            backgroundColor: AppColors.surfaceSubtle,
            color: AppColors.primaryPurple,
          ),
          codeblockDecoration: BoxDecoration(
            color: AppColors.codeBackground,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppColors.border),
          ),
          codeblockPadding: const EdgeInsets.all(14),
          blockquote: AppTypography.bodyMedium.copyWith(
            color: AppColors.textSecondary,
            fontStyle: FontStyle.italic,
          ),
          blockquoteDecoration: const BoxDecoration(
            border: Border(
              left: BorderSide(color: AppColors.primaryPurple, width: 3),
            ),
          ),
          blockquotePadding: const EdgeInsets.only(left: 14, top: 4, bottom: 4),
          tableBorder: TableBorder.all(color: AppColors.border, width: 1),
          tableHead: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w700),
          tableBody: AppTypography.bodySmall,
          tableCellsPadding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
          horizontalRuleDecoration: const BoxDecoration(
            border: Border(
              bottom: BorderSide(color: AppColors.border, width: 1),
            ),
          ),
        ),
      ),
    );
  }
}

