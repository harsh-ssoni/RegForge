import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/models/project/project_model.dart';
import 'package:mobile_app/models/repository/repository_model.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/api/github_api_service.dart';
import 'package:mobile_app/services/api/project_api_service.dart';

final projectApiServiceProvider = Provider<ProjectApiService>((ref) {
  final dioClient = ref.watch(dioClientProvider);
  return ProjectApiService(dioClient);
});

final githubApiServiceProvider = Provider<GitHubApiService>((ref) {
  final dioClient = ref.watch(dioClientProvider);
  return GitHubApiService(dioClient);
});

class ProjectsState {
  final List<ProjectModel> projects;
  final List<GitHubRepositoryModel> repositories;
  final bool isLoading;
  final String? error;
  final String searchQuery;

  const ProjectsState({
    this.projects = const [],
    this.repositories = const [],
    this.isLoading = false,
    this.error,
    this.searchQuery = '',
  });

  List<ProjectModel> get filteredProjects {
    if (searchQuery.trim().isEmpty) return projects;
    final query = searchQuery.toLowerCase();
    return projects.where((p) {
      return p.name.toLowerCase().contains(query) ||
          p.repositoryName.toLowerCase().contains(query) ||
          (p.description?.toLowerCase().contains(query) ?? false);
    }).toList();
  }

  ProjectsState copyWith({
    List<ProjectModel>? projects,
    List<GitHubRepositoryModel>? repositories,
    bool? isLoading,
    String? error,
    String? searchQuery,
  }) {
    return ProjectsState(
      projects: projects ?? this.projects,
      repositories: repositories ?? this.repositories,
      isLoading: isLoading ?? this.isLoading,
      error: error,
      searchQuery: searchQuery ?? this.searchQuery,
    );
  }
}

class ProjectsNotifier extends StateNotifier<ProjectsState> {
  final ProjectApiService _projectApi;
  final GitHubApiService _githubApi;

  ProjectsNotifier(this._projectApi, this._githubApi) : super(const ProjectsState()) {
    load();
  }

  Future<void> load() async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final results = await Future.wait([
        _projectApi.getProjects(),
        _githubApi.getRepositories(),
      ]);

      final projects = results[0] as List<ProjectModel>;
      final repositories = results[1] as List<GitHubRepositoryModel>;

      state = state.copyWith(
        projects: projects,
        repositories: repositories,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to load projects: $e',
      );
    }
  }

  void setSearchQuery(String query) {
    state = state.copyWith(searchQuery: query);
  }

  Future<bool> createProject({
    required String name,
    required int repositoryId,
    String? description,
  }) async {
    try {
      final newProject = await _projectApi.createProject(
        name: name,
        repositoryId: repositoryId,
        description: description,
      );
      state = state.copyWith(
        projects: [newProject, ...state.projects],
      );
      return true;
    } catch (e) {
      state = state.copyWith(error: 'Failed to create project: $e');
      return false;
    }
  }
}

final projectsProvider = StateNotifierProvider<ProjectsNotifier, ProjectsState>((ref) {
  final projectApi = ref.watch(projectApiServiceProvider);
  final githubApi = ref.watch(githubApiServiceProvider);
  return ProjectsNotifier(projectApi, githubApi);
});

