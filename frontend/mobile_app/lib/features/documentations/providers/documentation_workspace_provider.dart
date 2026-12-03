import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/errors/exceptions.dart';
import 'package:mobile_app/features/documentations/providers/documentation_catalog_provider.dart';
import 'package:mobile_app/features/notifications/providers/notifications_provider.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/services/api/documentation_api_service.dart';

class DocumentationWorkspaceState {
  final int projectId;
  final int versionId;
  final DocumentationVersionModel? version;
  final List<DocumentationVersionModel> allVersions;
  final String editedContent;
  final bool isLoading;
  final bool isSaving;
  final bool isCommitting;
  final bool isPolling;
  final int elapsedSeconds;
  final int progressStage; // 1 to 5
  final DocumentationCommitResponse? commitResult;
  final String? error;

  const DocumentationWorkspaceState({
    required this.projectId,
    required this.versionId,
    this.version,
    this.allVersions = const [],
    this.editedContent = '',
    this.isLoading = false,
    this.isSaving = false,
    this.isCommitting = false,
    this.isPolling = false,
    this.elapsedSeconds = 0,
    this.progressStage = 1,
    this.commitResult,
    this.error,
  });

  bool get isReady => version?.isReady ?? false;
  bool get isInProgress => version?.isInProgress ?? false;
  bool get isDirty => (version?.content ?? '') != editedContent;

  DocumentationWorkspaceState copyWith({
    int? projectId,
    int? versionId,
    DocumentationVersionModel? version,
    List<DocumentationVersionModel>? allVersions,
    String? editedContent,
    bool? isLoading,
    bool? isSaving,
    bool? isCommitting,
    bool? isPolling,
    int? elapsedSeconds,
    int? progressStage,
    DocumentationCommitResponse? commitResult,
    String? error,
  }) {
    return DocumentationWorkspaceState(
      projectId: projectId ?? this.projectId,
      versionId: versionId ?? this.versionId,
      version: version ?? this.version,
      allVersions: allVersions ?? this.allVersions,
      editedContent: editedContent ?? this.editedContent,
      isLoading: isLoading ?? this.isLoading,
      isSaving: isSaving ?? this.isSaving,
      isCommitting: isCommitting ?? this.isCommitting,
      isPolling: isPolling ?? this.isPolling,
      elapsedSeconds: elapsedSeconds ?? this.elapsedSeconds,
      progressStage: progressStage ?? this.progressStage,
      commitResult: commitResult ?? this.commitResult,
      error: error,
    );
  }
}

class DocumentationWorkspaceNotifier extends StateNotifier<DocumentationWorkspaceState> {
  final DocumentationApiService _apiService;
  final NotificationsNotifier _notificationsNotifier;

  Timer? _pollingTimer;
  Timer? _secondTimer;

  DocumentationWorkspaceNotifier({
    required int projectId,
    required int versionId,
    required DocumentationApiService apiService,
    required NotificationsNotifier notificationsNotifier,
  })  : _apiService = apiService,
        _notificationsNotifier = notificationsNotifier,
        super(DocumentationWorkspaceState(projectId: projectId, versionId: versionId)) {
    load();
  }

  @override
  void dispose() {
    _stopTimers();
    super.dispose();
  }

  void _stopTimers() {
    _pollingTimer?.cancel();
    _pollingTimer = null;
    _secondTimer?.cancel();
    _secondTimer = null;
  }

  Future<void> load() async {
    if (state.projectId <= 0 || state.versionId <= 0) {
      state = state.copyWith(isLoading: false, error: 'This documentation link is invalid.');
      return;
    }
    state = state.copyWith(isLoading: true, error: null);
    try {
      final results = await Future.wait([
        _apiService.getVersion(state.projectId, state.versionId),
        _apiService.listVersions(state.projectId),
      ]);

      final version = results[0] as DocumentationVersionModel;
      final allVersions = results[1] as List<DocumentationVersionModel>;

      state = state.copyWith(
        version: version,
        allVersions: allVersions,
        editedContent: version.content ?? version.aiGeneratedContent ?? '',
        isLoading: false,
        progressStage: _stageFor(version),
      );

      if (version.isInProgress) {
        _startPolling();
      } else {
        _stopTimers();
      }
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to load documentation version: $e',
      );
    }
  }

  /// Progress shown in the 5-step card, derived only from backend state:
  /// queued -> step 1 (waiting for the worker), generating -> step 3
  /// (snapshot, retrieval and LLM run inside one worker task), done -> 5.
  static int _stageFor(DocumentationVersionModel v) {
    if (v.isQueued) return 1;
    if (v.isGenerating) {
      // Real step reported by the worker (falls back to the middle step).
      switch (v.stage) {
        case 'snapshot':
          return 2;
        case 'indexing':
        case 'retrieval':
          return 3;
        case 'writing':
          return 4;
        default:
          return 3;
      }
    }
    return 5;
  }

  void _startPolling() {
    _stopTimers();

    state = state.copyWith(isPolling: true);

    // Elapsed-time display only; it does not drive the progress stage.
    _secondTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      state = state.copyWith(elapsedSeconds: state.elapsedSeconds + 1);
    });

    _pollingTimer = Timer.periodic(AppConstants.documentationPollingInterval, (timer) async {
      try {
        final version = await _apiService.getVersion(state.projectId, state.versionId);
        if (!mounted) return;

        if (!version.isInProgress) {
          _stopTimers();
          state = state.copyWith(
            version: version,
            editedContent: version.content ?? version.aiGeneratedContent ?? '',
            isPolling: false,
            progressStage: _stageFor(version),
          );
          // The backend records + pushes the ready/failed notification;
          // refresh the feed so the Alerts badge updates immediately.
          _notificationsNotifier.load(silent: true);
          _apiService.listVersions(state.projectId).then((all) {
            if (mounted) state = state.copyWith(allVersions: all);
          }).catchError((_) {});
        } else {
          state = state.copyWith(version: version, progressStage: _stageFor(version));
        }
      } catch (e) {
        // Transient network errors during polling are retried next tick.
      }
    });
  }

  void updateDraftContent(String newContent) {
    state = state.copyWith(editedContent: newContent);
  }

  Future<bool> saveDraft() async {
    if (state.version == null || !state.isDirty) return true;

    state = state.copyWith(isSaving: true, error: null);
    try {
      final updated = await _apiService.saveEdit(
        state.projectId,
        state.versionId,
        state.editedContent,
      );
      state = state.copyWith(
        version: updated,
        editedContent: updated.content ?? state.editedContent,
        isSaving: false,
      );
      return true;
    } catch (e) {
      state = state.copyWith(
        isSaving: false,
        error: 'Failed to save documentation changes: $e',
      );
      return false;
    }
  }

  Future<bool> commitToGitHub({
    String filePath = 'README.md',
    String commitMessage = 'docs: update repository documentation via RegForge AI',
    String? branch,
  }) async {
    state = state.copyWith(isCommitting: true, error: null);
    try {
      final commitResult = await _apiService.commitVersion(
        state.projectId,
        state.versionId,
        filePath: filePath,
        commitMessage: commitMessage,
        branch: branch,
      );

      // Refresh version details after commit
      final updatedVersion = await _apiService.getVersion(state.projectId, state.versionId);

      state = state.copyWith(
        version: updatedVersion,
        commitResult: commitResult,
        isCommitting: false,
      );

      return true;
    } catch (e) {
      state = state.copyWith(
        isCommitting: false,
        error: _appException(e)?.message ?? 'Commit failed: $e',
      );
      return false;
    }
  }

  Future<bool> regenerateAI(int analysisId) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final genResponse = await _apiService.generateDocumentation(state.projectId, analysisId);
      await _switchToVersion(genResponse.versionId);
      return true;
    } catch (e) {
      // 409: a generation for this analysis is already running (e.g. started
      // from another screen or device). Open that one instead of failing.
      if (_appException(e) is ConflictException) {
        try {
          final status = await _apiService.getStatus(state.projectId);
          if (status.latestVersionId != null && status.isGenerating) {
            await _switchToVersion(status.latestVersionId!);
            return true;
          }
        } catch (_) {}
      }
      state = state.copyWith(
        isLoading: false,
        error: 'Could not start regeneration: ${_appException(e)?.message ?? e}',
      );
      return false;
    }
  }

  /// Shows [versionId] in this workspace and polls it while it's in progress.
  Future<void> _switchToVersion(int versionId) async {
    final newVersion = await _apiService.getVersion(state.projectId, versionId);
    final allVersions = await _apiService.listVersions(state.projectId);
    state = state.copyWith(
      versionId: versionId,
      version: newVersion,
      allVersions: allVersions,
      editedContent: newVersion.content ?? newVersion.aiGeneratedContent ?? '',
      isLoading: false,
      elapsedSeconds: 0,
      progressStage: _stageFor(newVersion),
    );
    if (newVersion.isInProgress) _startPolling();
  }

  /// The typed error the Dio interceptor attaches, for clean messages.
  static AppException? _appException(Object e) {
    if (e is AppException) return e;
    if (e is DioException && e.error is AppException) return e.error as AppException;
    return null;
  }
}

final documentationWorkspaceProvider = StateNotifierProvider.family<
    DocumentationWorkspaceNotifier, DocumentationWorkspaceState, ({int projectId, int versionId})>(
  (ref, params) {
    final apiService = ref.watch(documentationApiServiceProvider);
    final notificationsNotifier = ref.watch(notificationsProvider.notifier);

    return DocumentationWorkspaceNotifier(
      projectId: params.projectId,
      versionId: params.versionId,
      apiService: apiService,
      notificationsNotifier: notificationsNotifier,
    );
  },
);
