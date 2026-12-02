import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/api/documentation_api_service.dart';

final documentationApiServiceProvider = Provider<DocumentationApiService>((ref) {
  final dioClient = ref.watch(dioClientProvider);
  return DocumentationApiService(dioClient);
});

class DocumentationCatalogState {
  final List<DocumentationCatalogItem> items;
  final bool isLoading;
  final String? error;
  final String searchQuery;
  final String statusFilter; // 'all', 'active', 'stale'

  const DocumentationCatalogState({
    this.items = const [],
    this.isLoading = false,
    this.error,
    this.searchQuery = '',
    this.statusFilter = 'all',
  });

  List<DocumentationCatalogItem> get filteredItems {
    return items.where((item) {
      final matchesSearch = searchQuery.trim().isEmpty ||
          item.projectName.toLowerCase().contains(searchQuery.toLowerCase()) ||
          item.repositoryName.toLowerCase().contains(searchQuery.toLowerCase()) ||
          item.title.toLowerCase().contains(searchQuery.toLowerCase());

      final matchesStatus = statusFilter == 'all' ||
          item.status.toLowerCase() == statusFilter.toLowerCase();

      return matchesSearch && matchesStatus;
    }).toList();
  }

  DocumentationCatalogState copyWith({
    List<DocumentationCatalogItem>? items,
    bool? isLoading,
    String? error,
    String? searchQuery,
    String? statusFilter,
  }) {
    return DocumentationCatalogState(
      items: items ?? this.items,
      isLoading: isLoading ?? this.isLoading,
      error: error,
      searchQuery: searchQuery ?? this.searchQuery,
      statusFilter: statusFilter ?? this.statusFilter,
    );
  }
}

class DocumentationCatalogNotifier extends StateNotifier<DocumentationCatalogState> {
  final DocumentationApiService _apiService;

  DocumentationCatalogNotifier(this._apiService)
      : super(const DocumentationCatalogState()) {
    load();
  }

  Future<void> load() async {
    state = state.copyWith(isLoading: true, error: null);
    try {
      final items = await _apiService.getCatalog();
      state = state.copyWith(items: items, isLoading: false);
    } catch (e) {
      state = state.copyWith(
        isLoading: false,
        error: 'Failed to load documentation catalog: $e',
      );
    }
  }

  void setSearchQuery(String query) {
    state = state.copyWith(searchQuery: query);
  }

  void setStatusFilter(String filter) {
    state = state.copyWith(statusFilter: filter);
  }

  Future<DocumentationGenerationResponse?> generateDocumentation({
    required int projectId,
    required int analysisId,
  }) async {
    try {
      final response = await _apiService.generateDocumentation(projectId, analysisId);
      await load();
      return response;
    } catch (e) {
      state = state.copyWith(error: 'Failed to queue generation: $e');
      return null;
    }
  }
}

final documentationCatalogProvider =
    StateNotifierProvider<DocumentationCatalogNotifier, DocumentationCatalogState>((ref) {
  final apiService = ref.watch(documentationApiServiceProvider);
  return DocumentationCatalogNotifier(apiService);
});

