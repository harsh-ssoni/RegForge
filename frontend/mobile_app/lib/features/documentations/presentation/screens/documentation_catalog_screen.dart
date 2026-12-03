import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/core/utils/date_formatter.dart';
import 'package:mobile_app/core/utils/text_utils.dart';
import 'package:mobile_app/features/documentations/providers/documentation_catalog_provider.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/shared/widgets/empty_state_view.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
import 'package:mobile_app/shared/widgets/status_badge.dart';

class DocumentationCatalogScreen extends ConsumerStatefulWidget {
  const DocumentationCatalogScreen({super.key});

  @override
  ConsumerState<DocumentationCatalogScreen> createState() => _DocumentationCatalogScreenState();
}

class _DocumentationCatalogScreenState extends ConsumerState<DocumentationCatalogScreen> {
  final TextEditingController _searchController = TextEditingController();

  @override
  void dispose() {
    _searchController.dispose();
    super.dispose();
  }

  void _openWorkspace(DocumentationCatalogItem item) {
    final latest = item.latestVersion;
    if (latest == null) {
      ScaffoldMessenger.of(context).showSnackBar(
        const SnackBar(content: Text('This project has no documentation versions yet.')),
      );
      return;
    }
    context.push('/documentations/project/${item.projectId}/version/${latest.id}');
  }

  @override
  Widget build(BuildContext context) {
    final state = ref.watch(documentationCatalogProvider);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Documentation Catalog'),
        actions: [
          IconButton(
            icon: const Icon(Icons.refresh_rounded, color: AppColors.textSecondary),
            onPressed: () => ref.read(documentationCatalogProvider.notifier).load(),
          ),
        ],
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryPurple,
          onRefresh: () => ref.read(documentationCatalogProvider.notifier).load(),
          child: state.isLoading
              ? const LoadingIndicator(message: 'Loading documentation catalog...')
              : state.error != null
                  ? ErrorView(
                      message: state.error!,
                      onRetry: () => ref.read(documentationCatalogProvider.notifier).load(),
                    )
                  : ListView(
                      padding: const EdgeInsets.all(16),
                      children: [
                        // Search bar
                        Container(
                          decoration: BoxDecoration(
                            color: Colors.white,
                            borderRadius: BorderRadius.circular(10),
                            border: Border.all(color: AppColors.border),
                          ),
                          child: TextField(
                            controller: _searchController,
                            onChanged: (val) => ref
                                .read(documentationCatalogProvider.notifier)
                                .setSearchQuery(val),
                            style: AppTypography.bodyMedium,
                            decoration: InputDecoration(
                              hintText: 'Search documentation or repository...',
                              hintStyle: AppTypography.bodySmall,
                              prefixIcon: const Icon(Icons.search, size: 20, color: AppColors.textSecondary),
                              suffixIcon: _searchController.text.isNotEmpty
                                  ? IconButton(
                                      icon: const Icon(Icons.clear, size: 18),
                                      onPressed: () {
                                        _searchController.clear();
                                        ref
                                            .read(documentationCatalogProvider.notifier)
                                            .setSearchQuery('');
                                      },
                                    )
                                  : null,
                              border: InputBorder.none,
                              contentPadding: const EdgeInsets.symmetric(vertical: 12),
                            ),
                          ),
                        ),
                        const SizedBox(height: 12),

                        // Filter Chips
                        Row(
                          children: [
                            _buildFilterChip('All', 'all', state.statusFilter),
                            const SizedBox(width: 8),
                            _buildFilterChip('Active', 'active', state.statusFilter),
                            const SizedBox(width: 8),
                            _buildFilterChip('Stale', 'stale', state.statusFilter),
                          ],
                        ),
                        const SizedBox(height: 16),

                        if (state.filteredItems.isEmpty)
                          EmptyStateView(
                            icon: Icons.description_outlined,
                            title: state.searchQuery.isNotEmpty
                                ? 'No matching documents'
                                : 'No documentation generated',
                            description: state.searchQuery.isNotEmpty
                                ? 'Try clearing your search query or filter.'
                                : 'Select an analysed project to synthesize your first repository documentation.',
                          )
                        else
                          ListView.separated(
                            shrinkWrap: true,
                            physics: const NeverScrollableScrollPhysics(),
                            itemCount: state.filteredItems.length,
                            separatorBuilder: (context, index) => const SizedBox(height: 12),
                            itemBuilder: (context, index) {
                              final item = state.filteredItems[index];
                              return _buildCatalogCard(item);
                            },
                          ),
                        const SizedBox(height: 24),
                      ],
                    ),
        ),
      ),
    );
  }

  Widget _buildFilterChip(String label, String value, String currentFilter) {
    final isSelected = currentFilter.toLowerCase() == value.toLowerCase();

    return ChoiceChip(
      label: Text(label),
      selected: isSelected,
      onSelected: (_) =>
          ref.read(documentationCatalogProvider.notifier).setStatusFilter(value),
      selectedColor: AppColors.lightPurpleBg,
      backgroundColor: Colors.white,
      labelStyle: AppTypography.labelSmall.copyWith(
        color: isSelected ? AppColors.primaryPurple : AppColors.textSecondary,
        fontWeight: isSelected ? FontWeight.w700 : FontWeight.w500,
      ),
      side: BorderSide(
        color: isSelected ? AppColors.primaryPurple : AppColors.border,
      ),
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(8)),
    );
  }

  Widget _buildCatalogCard(DocumentationCatalogItem item) {
    final latest = item.latestVersion;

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
      child: Material(
        color: Colors.transparent,
        child: InkWell(
          onTap: () => _openWorkspace(item),
          borderRadius: BorderRadius.circular(14),
          child: Padding(
            padding: const EdgeInsets.all(16.0),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Expanded(
                      child: Row(
                        children: [
                          Container(
                            width: 32,
                            height: 32,
                            decoration: BoxDecoration(
                              color: AppColors.lightPurpleBg,
                              borderRadius: BorderRadius.circular(8),
                            ),
                            child: const Icon(
                              Icons.description_outlined,
                              color: AppColors.primaryPurple,
                              size: 18,
                            ),
                          ),
                          const SizedBox(width: 10),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(
                                  item.title,
                                  style: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w700),
                                  maxLines: 1,
                                  overflow: TextOverflow.ellipsis,
                                ),
                                Text(
                                  item.projectName,
                                  style: AppTypography.caption.copyWith(color: AppColors.textSecondary),
                                ),
                              ],
                            ),
                          ),
                        ],
                      ),
                    ),
                    StatusBadge(status: item.status, showDot: true),
                  ],
                ),
                const SizedBox(height: 12),
                Row(
                  children: [
                    const Icon(Icons.code_rounded, size: 14, color: AppColors.textMuted),
                    const SizedBox(width: 4),
                    Text(
                      item.repositoryName,
                      style: AppTypography.caption.copyWith(fontWeight: FontWeight.w600),
                    ),
                  ],
                ),
                const SizedBox(height: 12),
                const Divider(height: 1),
                const SizedBox(height: 10),
                Row(
                  mainAxisAlignment: MainAxisAlignment.spaceBetween,
                  children: [
                    Row(
                      children: [
                        if (latest != null) ...[
                          Text(
                            'v${latest.versionNumber}',
                            style: AppTypography.code.copyWith(
                              fontSize: 12,
                              fontWeight: FontWeight.w700,
                              color: AppColors.primaryPurple,
                            ),
                          ),
                          const SizedBox(width: 8),
                          Text(
                            'Commit: ${TextUtils.shortSha(latest.sourceCommitSha)}',
                            style: AppTypography.caption,
                          ),
                        ] else
                          const Text('No versions yet', style: AppTypography.caption),
                      ],
                    ),
                    if (latest != null)
                      Text(
                        DateFormatter.formatRelative(latest.createdAt),
                        style: AppTypography.caption,
                      ),
                  ],
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
