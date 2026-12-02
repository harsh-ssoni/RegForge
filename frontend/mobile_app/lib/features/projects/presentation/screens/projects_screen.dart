import 'package:flutter/material.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:mobile_app/core/theme/app_colors.dart';
import 'package:mobile_app/core/theme/app_typography.dart';
import 'package:mobile_app/features/projects/presentation/widgets/project_card.dart';
import 'package:mobile_app/features/projects/providers/projects_provider.dart';
import 'package:mobile_app/shared/widgets/empty_state_view.dart';
import 'package:mobile_app/shared/widgets/error_view.dart';
import 'package:mobile_app/shared/widgets/loading_indicator.dart';
import 'package:url_launcher/url_launcher.dart';

class ProjectsScreen extends ConsumerStatefulWidget {
  const ProjectsScreen({super.key});

  @override
  ConsumerState<ProjectsScreen> createState() => _ProjectsScreenState();
}

class _ProjectsScreenState extends ConsumerState<ProjectsScreen> with SingleTickerProviderStateMixin {
  late final TabController _tabController;
  final TextEditingController _searchController = TextEditingController();

  @override
  void initState() {
    super.initState();
    _tabController = TabController(length: 2, vsync: this);
  }

  @override
  void dispose() {
    _tabController.dispose();
    _searchController.dispose();
    super.dispose();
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
  Widget build(BuildContext context) {
    final state = ref.watch(projectsProvider);

    return Scaffold(
      backgroundColor: AppColors.background,
      appBar: AppBar(
        title: const Text('Codebases & Repositories'),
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
              tabs: [
                Tab(text: 'Projects (${state.projects.length})'),
                Tab(text: 'GitHub Repos (${state.repositories.length})'),
              ],
            ),
          ),
        ),
      ),
      body: SafeArea(
        child: RefreshIndicator(
          color: AppColors.primaryPurple,
          onRefresh: () => ref.read(projectsProvider.notifier).load(),
          child: state.isLoading
              ? const LoadingIndicator(message: 'Loading connected projects and repositories...')
              : state.error != null
                  ? ErrorView(
                      message: state.error!,
                      onRetry: () => ref.read(projectsProvider.notifier).load(),
                    )
                  : TabBarView(
                      controller: _tabController,
                      children: [
                        // Tab 1: Projects List
                        _buildProjectsTab(state),

                        // Tab 2: Connected GitHub Repositories
                        _buildRepositoriesTab(state),
                      ],
                    ),
        ),
      ),
    );
  }

  Widget _buildProjectsTab(ProjectsState state) {
    final filtered = state.filteredProjects;

    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        // Search Input
        Container(
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(10),
            border: Border.all(color: AppColors.border),
          ),
          child: TextField(
            controller: _searchController,
            onChanged: (val) => ref.read(projectsProvider.notifier).setSearchQuery(val),
            style: AppTypography.bodyMedium,
            decoration: InputDecoration(
              hintText: 'Search projects or repositories...',
              hintStyle: AppTypography.bodySmall,
              prefixIcon: const Icon(Icons.search, size: 20, color: AppColors.textSecondary),
              suffixIcon: _searchController.text.isNotEmpty
                  ? IconButton(
                      icon: const Icon(Icons.clear, size: 18),
                      onPressed: () {
                        _searchController.clear();
                        ref.read(projectsProvider.notifier).setSearchQuery('');
                      },
                    )
                  : null,
              border: InputBorder.none,
              contentPadding: const EdgeInsets.symmetric(vertical: 12),
            ),
          ),
        ),
        const SizedBox(height: 16),

        if (filtered.isEmpty)
          EmptyStateView(
            icon: Icons.folder_open_rounded,
            title: state.searchQuery.isNotEmpty ? 'No matching projects' : 'No projects found',
            description: state.searchQuery.isNotEmpty
                ? 'Try a different search term.'
                : 'Connect your GitHub repository to generate AI documentation and code intelligence.',
          )
        else
          ListView.separated(
            shrinkWrap: true,
            physics: const NeverScrollableScrollPhysics(),
            itemCount: filtered.length,
            separatorBuilder: (context, index) => const SizedBox(height: 12),
            itemBuilder: (context, index) {
              return ProjectCard(project: filtered[index]);
            },
          ),
        const SizedBox(height: 16),
      ],
    );
  }

  Widget _buildRepositoriesTab(ProjectsState state) {
    if (state.repositories.isEmpty) {
      return const EmptyStateView(
        icon: Icons.code_rounded,
        title: 'No repositories connected',
        description: 'Install the RegForge GitHub App on your account to synchronize repositories.',
      );
    }

    return ListView.separated(
      padding: const EdgeInsets.all(16),
      itemCount: state.repositories.length,
      separatorBuilder: (context, index) => const SizedBox(height: 10),
      itemBuilder: (context, index) {
        final repo = state.repositories[index];
        return Container(
          padding: const EdgeInsets.all(14),
          decoration: BoxDecoration(
            color: Colors.white,
            borderRadius: BorderRadius.circular(12),
            border: Border.all(color: AppColors.border),
          ),
          child: Row(
            children: [
              Container(
                width: 36,
                height: 36,
                decoration: BoxDecoration(
                  color: AppColors.lightPurpleBg,
                  borderRadius: BorderRadius.circular(8),
                ),
                child: const Icon(Icons.code_rounded, color: AppColors.primaryPurple, size: 20),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(repo.fullName, style: AppTypography.labelMedium.copyWith(fontWeight: FontWeight.w600)),
                    const SizedBox(height: 2),
                    Text(
                      'Branch: ${repo.defaultBranch ?? "main"} • ${repo.isPrivate ? "Private" : "Public"}',
                      style: AppTypography.caption,
                    ),
                  ],
                ),
              ),
              if (repo.htmlUrl != null)
                IconButton(
                  icon: const Icon(Icons.open_in_new_rounded, size: 18, color: AppColors.textSecondary),
                  onPressed: () => _openRepoUrl(repo.htmlUrl),
                ),
            ],
          ),
        );
      },
    );
  }
}
