import 'dart:async';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/features/documentations/providers/documentation_catalog_provider.dart';
import 'package:mobile_app/features/notifications/providers/notifications_provider.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/models/notification/app_notification_model.dart';
import 'package:mobile_app/services/api/documentation_api_service.dart';
import 'package:mobile_app/services/notifications/local_notification_service.dart';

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
  final LocalNotificationService _localNotifications;
  final NotificationsNotifier _notificationsNotifier;

  Timer? _pollingTimer;
  Timer? _secondTimer;

  DocumentationWorkspaceNotifier({
    required int projectId,
    required int versionId,
    required DocumentationApiService apiService,
    required LocalNotificationService localNotifications,
    required NotificationsNotifier notificationsNotifier,
  })  : _apiService = apiService,
        _localNotifications = localNotifications,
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

  void _startPolling() {
    _stopTimers();

    state = state.copyWith(isPolling: true);

    // Elapsed timer (every 1s)
    _secondTimer = Timer.periodic(const Duration(seconds: 1), (timer) {
      final nextElapsed = state.elapsedSeconds + 1;
      int stage = 1;
      if (nextElapsed > 3) stage = 2;
      if (nextElapsed > 8) stage = 3;
      if (nextElapsed > 15) stage = 4;
      state = state.copyWith(elapsedSeconds: nextElapsed, progressStage: stage);
    });

    // API Poll timer (every 4s per AppConstants)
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
            progressStage: 5,
          );

          // Dispatch Local Notification and In-App Alert on Ready
          if (version.isReady) {
            _localNotifications.showDocumentationReadyNotification(
              repositoryName: 'Repository',
              commitSha: version.sourceCommitSha,
              projectId: state.projectId,
              versionId: state.versionId,
            );

            _notificationsNotifier.addNotification(
              AppNotificationModel(
                id: 'doc_ready_${state.versionId}',
                title: 'RegForge Documentation Ready',
                description: 'Documentation (v${version.versionNumber}) generated successfully for commit ${version.sourceCommitSha.substring(0, 7)}.',
                timestamp: DateTime.now(),
                type: NotificationType.documentationReady,
                projectId: state.projectId,
                versionId: state.versionId,
              ),
            );
          }
        } else {
          state = state.copyWith(version: version);
        }
      } catch (e) {
        // Suppress transient network hiccups during polling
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

      // Record in-app notification
      _notificationsNotifier.addNotification(
        AppNotificationModel(
          id: 'commit_${commitResult.commitSha}',
          title: 'Documentation Pushed to GitHub',
          description: 'Committed ${commitResult.filePath} to branch ${commitResult.branch} (commit ${commitResult.commitSha.substring(0, 7)}).',
          timestamp: DateTime.now(),
          type: NotificationType.commitPushed,
          projectId: state.projectId,
          versionId: state.versionId,
        ),
      );

      return true;
    } catch (e) {
      state = state.copyWith(
        isCommitting: false,
        error: 'Commit failed: $e',
      );
      return false;
    }
  }

  Future<bool> regenerateAI(int analysisId) async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final genResponse = await _apiService.generateDocumentation(state.projectId, analysisId);

      // Switch to the new version created by backend
      final newVersion = await _apiService.getVersion(state.projectId, genResponse.versionId);
      final allVersions = await _apiService.listVersions(state.projectId);

      state = state.copyWith(
        versionId: genResponse.versionId,
        version: newVersion,
        allVersions: allVersions,
        editedContent: '',
        isLoading: false,
        elapsedSeconds: 0,
        progressStage: 1,
      );

      _startPolling();
      return true;
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to trigger regeneration: $e',
      );
      return false;
    }
  }
}

final documentationWorkspaceProvider = StateNotifierProvider.family<
    DocumentationWorkspaceNotifier, DocumentationWorkspaceState, ({int projectId, int versionId})>(
  (ref, params) {
    final apiService = ref.watch(documentationApiServiceProvider);
    final localNotifications = ref.watch(localNotificationServiceProvider);
    final notificationsNotifier = ref.watch(notificationsProvider.notifier);

    return DocumentationWorkspaceNotifier(
      projectId: params.projectId,
      versionId: params.versionId,
      apiService: apiService,
      localNotifications: localNotifications,
      notificationsNotifier: notificationsNotifier,
    );
  },
);
