import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/features/documentations/providers/documentation_catalog_provider.dart';
import 'package:mobile_app/features/projects/providers/projects_provider.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';
import 'package:mobile_app/models/project/analysis_model.dart';
import 'package:mobile_app/models/project/project_model.dart';
import 'package:mobile_app/services/api/documentation_api_service.dart';
import 'package:mobile_app/services/api/project_api_service.dart';

class ProjectDetailsState {
  final ProjectModel? project;
  final ProjectAnalysisModel? latestAnalysis;
  final DocumentationStatusModel? docStatus;
  final bool isLoading;
  final bool isAnalyzing;
  final bool isGenerating;
  final String? error;

  const ProjectDetailsState({
    this.project,
    this.latestAnalysis,
    this.docStatus,
    this.isLoading = false,
    this.isAnalyzing = false,
    this.isGenerating = false,
    this.error,
  });

  /// Documentation can be generated from a completed analysis only
  /// (enforced by the backend with HTTP 409 as well).
  bool get canGenerate =>
      latestAnalysis != null && latestAnalysis!.isCompleted && !(docStatus?.isGenerating ?? false);

  String? get generateBlockedReason {
    if (latestAnalysis == null) return 'Run an analysis first.';
    if (!latestAnalysis!.isCompleted) return 'Wait for the analysis to complete.';
    if (docStatus?.isGenerating ?? false) return 'A generation is already running.';
    return null;
  }

  ProjectDetailsState copyWith({
    ProjectModel? project,
    ProjectAnalysisModel? latestAnalysis,
    DocumentationStatusModel? docStatus,
    bool? isLoading,
    bool? isAnalyzing,
    bool? isGenerating,
    String? error,
  }) {
    return ProjectDetailsState(
      project: project ?? this.project,
      latestAnalysis: latestAnalysis ?? this.latestAnalysis,
      docStatus: docStatus ?? this.docStatus,
      isLoading: isLoading ?? this.isLoading,
      isAnalyzing: isAnalyzing ?? this.isAnalyzing,
      isGenerating: isGenerating ?? this.isGenerating,
      error: error,
    );
  }
}

class ProjectDetailsNotifier extends StateNotifier<ProjectDetailsState> {
  final int _projectId;
  final ProjectApiService _apiService;
  final DocumentationApiService _docsApi;
  final Ref _ref;

  ProjectDetailsNotifier(this._projectId, this._apiService, this._docsApi, this._ref)
      : super(const ProjectDetailsState()) {
    load();
  }

  Future<ProjectModel?> _resolveProject({bool refresh = false}) async {
    ProjectModel? find() {
      for (final p in _ref.read(projectsProvider).projects) {
        if (p.id == _projectId) return p;
      }
      return null;
    }

    // Cached list may be empty (cold start from a notification) or stale
    // (current_analysis_id changes after an analysis).
    var project = refresh ? null : find();
    if (project == null) {
      await _ref.read(projectsProvider.notifier).load();
      project = find();
    }
    return project;
  }

  Future<void> load({bool refreshProject = false}) async {
    state = state.copyWith(isLoading: state.project == null, error: null);
    try {
      final project = await _resolveProject(refresh: refreshProject);
      if (project == null) {
        state = state.copyWith(isLoading: false, error: 'Project not found or you no longer have access to it.');
        return;
      }

      ProjectAnalysisModel? analysis;
      if (project.currentAnalysisId != null) {
        analysis = await _apiService.getAnalysis(_projectId, project.currentAnalysisId!);
      }

      final status = await _apiService.getDocumentationStatus(_projectId);

      state = ProjectDetailsState(
        project: project,
        latestAnalysis: analysis,
        docStatus: status,
      );
    } catch (e) {
      state = state.copyWith(isLoading: false, error: 'Failed to load project details: $e');
    }
  }

  Future<bool> triggerAnalysis() async {
    if (state.isAnalyzing) return false; // already running
    state = state.copyWith(isAnalyzing: true, error: null);
    try {
      await _apiService.triggerAnalysis(_projectId);
      await load(refreshProject: true);
      return true;
    } catch (e) {
      state = state.copyWith(isAnalyzing: false, error: 'Analysis failed: $e');
      return false;
    } finally {
      if (mounted && state.isAnalyzing) state = state.copyWith(isAnalyzing: false);
    }
  }

  /// Queues generation on the backend's Celery worker. Returns the new
  /// version so the caller can open its workspace (which polls status).
  Future<DocumentationGenerationResponse?> generateDocumentation() async {
    final analysis = state.latestAnalysis;
    if (analysis == null || !analysis.isCompleted || state.isGenerating) return null;
    state = state.copyWith(isGenerating: true, error: null);
    try {
      final response = await _docsApi.generateDocumentation(_projectId, analysis.id);
      state = state.copyWith(isGenerating: false);
      // Refresh in the background so the status card shows "queued".
      load();
      return response;
    } catch (e) {
      // The request may have succeeded server-side even if the reply was
      // slow (timeout), or a generation may already be running (409). Either
      // way, open the running version instead of reporting a failure.
      try {
        final status = await _apiService.getDocumentationStatus(_projectId);
        if (status.isGenerating && status.latestVersionId != null) {
          state = state.copyWith(isGenerating: false, docStatus: status);
          return DocumentationGenerationResponse(
            documentationId: status.documentationId ?? 0,
            versionId: status.latestVersionId!,
            jobId: 0,
            status: status.status,
          );
        }
      } catch (_) {}
      state = state.copyWith(isGenerating: false, error: 'Could not start documentation generation: $e');
      return null;
    }
  }
}

final projectDetailsProvider =
    StateNotifierProvider.family<ProjectDetailsNotifier, ProjectDetailsState, int>(
  (ref, projectId) {
    return ProjectDetailsNotifier(
      projectId,
      ref.watch(projectApiServiceProvider),
      ref.watch(documentationApiServiceProvider),
      ref,
    );
  },
);
