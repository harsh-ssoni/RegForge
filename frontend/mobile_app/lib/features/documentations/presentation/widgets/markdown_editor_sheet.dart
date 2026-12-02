import 'package:flutter/material.dart';
import 'package:flutter/services.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/features/documentations/presentation/widgets/markdown_viewer.dart';
import 'package:mobile_app/shared/widgets/app_button.dart';

class MarkdownEditorSheet extends StatefulWidget {
  final String initialContent;
  final bool isSaving;
  final Future<bool> Function(String content) onSave;

  const MarkdownEditorSheet({
    super.key,
    required this.initialContent,
    required this.isSaving,
    required this.onSave,
  });

  @override
  State<MarkdownEditorSheet> createState() => _MarkdownEditorSheetState();
}

class _MarkdownEditorSheetState extends State<MarkdownEditorSheet> with SingleTickerProviderStateMixin {
  late final TextEditingController _controller;
  late final TabController _tabController;
  late String _currentContent;

  @override
  void initState() {
    super.initState();
    _currentContent = widget.initialContent;
    _controller = TextEditingController(text: widget.initialContent);
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _controller.dispose();
    _tabController.dispose();
    super.dispose();
  }

  void _onCopyMarkdown() {
    Clipboard.setData(ClipboardData(text: _controller.text));
    ScaffoldMessenger.of(context).showSnackBar(
      const SnackBar(
        content: Text('Markdown copied to clipboard!'),
        duration: Duration(seconds: 2),
      ),
    );
  }

  Future<void> _handleSave() async {
    final success = await widget.onSave(_controller.text);
    if (mounted && success) {
      Navigator.of(context).pop(true);
    }
  }

  @override
  Widget build(BuildContext context) {
    final words = TextUtils.countWords(_currentContent);
    final lines = TextUtils.countLines(_currentContent);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Edit Documentation', style: AppTypography.h3),
        leading: IconButton(
          icon: const Icon(Icons.close_rounded),
          onPressed: () => Navigator.of(context).pop(false),
        ),
        actions: [
          IconButton(
            icon: const Icon(Icons.copy_rounded, size: 20),
            tooltip: 'Copy Markdown',
            onPressed: _onCopyMarkdown,
          ),
          Padding(
            padding: const EdgeInsets.only(right: 12.0),
            child: AppButton(
              label: 'Save Draft',
              isLoading: widget.isSaving,
              height: 36,
              onPressed: _handleSave,
            ),
          ),
        ],
        bottom: PreferredSize(
          preferredSize: const Size.fromHeight(48),
          child: Container(
            decoration: const BoxDecoration(
              border: Border(bottom: BorderSide(color: AppColors.border, width: 1)),
            ),
            child: TabBar(
              controller: _tabController,
              labelColor: AppColors.primaryPurple,
              unselectedLabelColor: AppColors.textSecondary,
              indicatorColor: AppColors.primaryPurple,
              indicatorWeight: 2.5,
              labelStyle: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w600),
              unselectedLabelStyle: AppTypography.labelMedium,
              tabs: const [
                Tab(text: 'Edit Markdown'),
                Tab(text: 'Live Preview'),
              ],
            ),
          ),
        ),
      ),
      body: Column(
        children: [
          // Statistics strip
          Container(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            decoration: const BoxDecoration(
              color: Colors.white,
              border: Border(bottom: BorderSide(color: AppColors.border, width: 1)),
            ),
            child: Row(
              children: [
                _buildStatBadge('$words words'),
                const SizedBox(width: 8),
                _buildStatBadge('$lines lines'),
                const Spacer(),
                Text(
                  'Markdown Format',
                  style: AppTypography.caption.copyWith(color: AppColors.textMuted),
                ),
              ],
            ),
          ),

          // Tab content
          Expanded(
            child: TabBarView(
              controller: _tabController,
              children: [
                // Edit Tab
                Padding(
                  padding: const EdgeInsets.all(16.0),
                  child: Container(
                    padding: const EdgeInsets.all(12),
                    decoration: BoxDecoration(
                      color: Colors.white,
                      borderRadius: BorderRadius.circular(12),
                      border: Border.all(color: AppColors.border),
                    ),
                    child: TextField(
                      controller: _controller,
                      maxLines: null,
                      expands: true,
                      onChanged: (val) {
                        setState(() => _currentContent = val);
                      },
                      style: AppTypography.code.copyWith(
                        fontSize: 13,
                        color: AppColors.textPrimary,
                        height: 1.5,
                      ),
                      decoration: const InputDecoration(
                        border: InputBorder.none,
                        hintText: 'Enter Markdown documentation...',
                        contentPadding: EdgeInsets.zero,
                      ),
                    ),
                  ),
                ),

                // Preview Tab
                SingleChildScrollView(
                  padding: const EdgeInsets.all(16.0),
                  child: MarkdownViewer(markdown: _currentContent),
                ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  Widget _buildStatBadge(String label) {
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
      decoration: BoxDecoration(
        color: AppColors.surfaceSubtle,
        borderRadius: BorderRadius.circular(6),
        border: Border.all(color: AppColors.border),
      ),
      child: Text(
        label,
        style: AppTypography.caption.copyWith(
          fontWeight: FontWeight.w600,
          color: AppColors.textSecondary,
          fontSize: 11,
        ),
      ),
    );
  }
}

