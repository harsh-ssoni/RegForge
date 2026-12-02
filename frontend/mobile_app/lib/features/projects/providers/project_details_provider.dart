import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/features/projects/providers/projects_provider.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';
import 'package:mobile_app/models/project/analysis_model.dart';
import 'package:mobile_app/models/project/project_model.dart';
import 'package:mobile_app/services/api/project_api_service.dart';

class ProjectDetailsState {
  final ProjectModel? project;
  final ProjectAnalysisModel? latestAnalysis;
  final DocumentationStatusModel? docStatus;
  final bool isLoading;
  final bool isAnalyzing;
  final String? error;

  const ProjectDetailsState({
    this.project,
    this.latestAnalysis,
    this.docStatus,
    this.isLoading = false,
    this.isAnalyzing = false,
    this.error,
  });

  ProjectDetailsState copyWith({
    ProjectModel? project,
    ProjectAnalysisModel? latestAnalysis,
    DocumentationStatusModel? docStatus,
    bool? isLoading,
    bool? isAnalyzing,
    String? error,
  }) {
    return ProjectDetailsState(
      project: project ?? this.project,
      latestAnalysis: latestAnalysis ?? this.latestAnalysis,
      docStatus: docStatus ?? this.docStatus,
      isLoading: isLoading ?? this.isLoading,
      isAnalyzing: isAnalyzing ?? this.isAnalyzing,
      error: error,
    );
  }
}

class ProjectDetailsNotifier extends StateNotifier<ProjectDetailsState> {
  final int _projectId;
  final ProjectApiService _apiService;
  final Ref _ref;

  ProjectDetailsNotifier(this._projectId, this._apiService, this._ref)
      : super(const ProjectDetailsState()) {
    load();
  }

  Future<void> load() async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      // Find project from projects list or fetch
      final projectsState = _ref.read(projectsProvider);
      ProjectModel? currentProject;
      try {
        currentProject = projectsState.projects.firstWhere((p) => p.id == _projectId);
      } catch (_) {
        // Project not in cache yet
      }

      ProjectAnalysisModel? analysis;
      if (currentProject?.currentAnalysisId != null) {
        analysis = await _apiService.getAnalysis(_projectId, currentProject!.currentAnalysisId!);
      }

      DocumentationStatusModel? status;
      try {
        status = await _apiService.getDocumentationStatus(_projectId);
      } catch (_) {
        // May not have docs yet
      }

      state = state.copyWith(
        project: currentProject,
        latestAnalysis: analysis,
        docStatus: status,
        isLoading: false,
      );
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to load project details: $e',
      );
    }
  }

  Future<bool> triggerAnalysis() async {
    state = state.copyWith(isAnalyzing: true, error: null);
    try {
      await _apiService.triggerAnalysis(_projectId);
      await load();
      return true;
    } catch (e) {
      state = state.copyWith(
        isAnalyzing: false,
        error: 'Analysis trigger failed: $e',
      );
      return false;
    }
  }
}

final projectDetailsProvider =
    StateNotifierProvider.family<ProjectDetailsNotifier, ProjectDetailsState, int>(
  (ref, projectId) {
    final apiService = ref.watch(projectApiServiceProvider);
    return ProjectDetailsNotifier(projectId, apiService, ref);
  },
);

