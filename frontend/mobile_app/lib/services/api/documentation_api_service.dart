import 'package:dio/dio.dart';
import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/documentation/documentation_models.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';

class DocumentationApiService {
  final DioClient _dioClient;

  DocumentationApiService(this._dioClient);

  Future<List<DocumentationCatalogItem>> getCatalog() async {
    final response = await _dioClient.get(ApiEndpoints.documentationCatalog);
    final data = response.data as Map<String, dynamic>;
    final docs = data['documents'] as List<dynamic>? ?? [];
    return docs
        .map((d) => DocumentationCatalogItem.fromJson(d as Map<String, dynamic>))
        .toList();
  }

  Future<DocumentationGenerationResponse> generateDocumentation(
    int projectId,
    int analysisId,
  ) async {
    // Queueing touches the database several times; on a slow link it can
    // exceed the default 20 s even though it succeeds.
    final response = await _dioClient.post(
      ApiEndpoints.generateDocumentation(projectId, analysisId),
      options: Options(receiveTimeout: const Duration(seconds: 60)),
    );
    final data = response.data as Map<String, dynamic>;
    return DocumentationGenerationResponse.fromJson(data);
  }

  Future<DocumentationStatusModel> getStatus(int projectId) async {
    final response = await _dioClient.get(ApiEndpoints.documentationStatus(projectId));
    final data = response.data as Map<String, dynamic>;
    return DocumentationStatusModel.fromJson(data);
  }

  Future<List<DocumentationVersionModel>> listVersions(int projectId) async {
    final response = await _dioClient.get(ApiEndpoints.projectDocumentationVersions(projectId));
    final list = response.data as List<dynamic>? ?? [];
    return list
        .map((v) => DocumentationVersionModel.fromJson(v as Map<String, dynamic>))
        .toList();
  }

  Future<DocumentationVersionModel> getVersion(int projectId, int versionId) async {
    final response = await _dioClient.get(
      ApiEndpoints.projectDocumentationVersion(projectId, versionId),
    );
    final data = response.data as Map<String, dynamic>;
    return DocumentationVersionModel.fromJson(data);
  }

  Future<DocumentationVersionModel> saveEdit(
    int projectId,
    int versionId,
    String content,
  ) async {
    final response = await _dioClient.put(
      ApiEndpoints.projectDocumentationVersion(projectId, versionId),
      data: {'content': content},
    );
    final data = response.data as Map<String, dynamic>;
    return DocumentationVersionModel.fromJson(data);
  }

  Future<DocumentationCommitResponse> commitVersion(
    int projectId,
    int versionId, {
    String filePath = 'README.md',
    String commitMessage = 'docs: update repository documentation via RegForge AI',
    String? branch,
  }) async {
    final response = await _dioClient.post(
      ApiEndpoints.commitDocumentationVersion(projectId, versionId),
      data: {
        'file_path': filePath,
        'commit_message': commitMessage,
        'branch': branch,
      },
    );
    final data = response.data as Map<String, dynamic>;
    return DocumentationCommitResponse.fromJson(data);
  }

  Future<DocumentationVersionModel> getHistoricalVersion(
    int documentationId,
    int versionId,
  ) async {
    final response = await _dioClient.get(
      ApiEndpoints.catalogHistoricalVersion(documentationId, versionId),
    );
    final data = response.data as Map<String, dynamic>;
    return DocumentationVersionModel.fromJson(data);
  }
}

