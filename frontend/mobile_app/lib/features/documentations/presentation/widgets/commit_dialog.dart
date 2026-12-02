import 'package:flutter/material.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';
import 'package:mobile_app/shared/widgets/app_text_field.dart';
import 'package:url_launcher/url_launcher.dart';

class CommitDialog extends StatefulWidget {
  final int versionNumber;
  final bool isCommitting;
  final Future<DocumentationCommitResponse?> Function({
    required String filePath,
    required String commitMessage,
    required String branch,
  }) onCommit;

  const CommitDialog({
    super.key,
    required this.versionNumber,
    required this.isCommitting,
    required this.onCommit,
  });

  @override
  State<CommitDialog> createState() => _CommitDialogState();
}

class _CommitDialogState extends State<CommitDialog> {
  final TextEditingController _filePathController = TextEditingController(text: 'README.md');
  final TextEditingController _branchController = TextEditingController(text: 'main');
  late final TextEditingController _commitMessageController;

  DocumentationCommitResponse? _result;
  String? _errorMessage;
  bool _isLoading = false;

  @override
  void initState() {
    super.initState();
    _commitMessageController = TextEditingController(
      text: 'docs: update repository documentation (v${widget.versionNumber}) via RegForge AI',
    );
  }

  @override
  void dispose() {
    _filePathController.dispose();
    _branchController.dispose();
    _commitMessageController.dispose();
    super.dispose();
  }

  Future<void> _handleCommit() async {
    setState(() {
      _isLoading = true;
      _errorMessage = null;
    });

    try {
      final res = await widget.onCommit(
        filePath: _filePathController.text.trim(),
        commitMessage: _commitMessageController.text.trim(),
        branch: _branchController.text.trim(),
      );

      if (mounted) {
        if (res != null) {
          setState(() {
            _result = res;
            _isLoading = false;
          });
        } else {
          setState(() {
            _errorMessage = 'Commit could not be processed.';
            _isLoading = false;
          });
        }
      }
    } catch (e) {
      if (mounted) {
        setState(() {
          _errorMessage = e.toString();
          _isLoading = false;
        });
      }
    }
  }

  Future<void> _openCommitUrl(String url) async {
    final uri = Uri.parse(url);
    if (await canLaunchUrl(uri)) {
      await launchUrl(uri, mode: LaunchMode.externalApplication);
    }
  }

  @override
  Widget build(BuildContext context) {
    if (_result != null) {
      // Success State
      return AlertDialog(
        backgroundColor: Colors.white,
        shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
        title: Row(
          children: [
            const Icon(Icons.check_circle_rounded, color: AppColors.success, size: 24),
            const SizedBox(width: 8),
            const Text('Committed to GitHub!', style: AppTypography.h4),
          ],
        ),
        content: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'Your documentation was committed directly to your repository via the GitHub Contents API.',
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
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text('Commit: ${_result!.commitSha.substring(0, 7)}', style: AppTypography.code.copyWith(fontSize: 12)),
                  const SizedBox(height: 4),
                  Text('File: ${_result!.filePath}', style: AppTypography.caption),
                  const SizedBox(height: 2),
                  Text('Branch: ${_result!.branch}', style: AppTypography.caption),
                ],
              ),
            ),
          ],
        ),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(true),
            child: const Text('Done'),
          ),
          ElevatedButton.icon(
            style: ElevatedButton.styleFrom(
              backgroundColor: AppColors.primaryPurple,
              foregroundColor: Colors.white,
            ),
            onPressed: () => _openCommitUrl(_result!.htmlUrl),
            icon: const Icon(Icons.open_in_new_rounded, size: 16),
            label: const Text('View on GitHub'),
          ),
        ],
      );
    }

    return AlertDialog(
      backgroundColor: Colors.white,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
      title: Row(
        children: [
          const Icon(Icons.cloud_upload_rounded, color: AppColors.primaryPurple, size: 22),
          const SizedBox(width: 8),
          const Text('Approve & Commit Changes', style: AppTypography.h4),
        ],
      ),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text(
              'This action requires explicit approval. A commit will be pushed directly to your repository using the RegForge GitHub App token.',
              style: AppTypography.bodySmall,
            ),
            const SizedBox(height: 16),
            AppTextField(
              label: 'Destination File',
              controller: _filePathController,
              hintText: 'e.g. README.md or docs/API.md',
            ),
            const SizedBox(height: 12),
            AppTextField(
              label: 'Target Branch',
              controller: _branchController,
              hintText: 'e.g. main or master',
            ),
            const SizedBox(height: 12),
            AppTextField(
              label: 'Commit Message',
              controller: _commitMessageController,
              maxLines: 2,
            ),
            if (_errorMessage != null) ...[
              const SizedBox(height: 12),
              Text(
                _errorMessage!,
                style: AppTypography.caption.copyWith(color: AppColors.error),
              ),
            ],
          ],
        ),
      ),
      actions: [
        TextButton(
          onPressed: _isLoading ? null : () => Navigator.of(context).pop(false),
          child: const Text('Cancel'),
        ),
        AppButton(
          label: 'Approve & Push',
          isLoading: _isLoading,
          height: 38,
          onPressed: _handleCommit,
        ),
      ],
    );
  }
}

