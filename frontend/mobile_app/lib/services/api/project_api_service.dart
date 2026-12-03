import 'package:dio/dio.dart';
import 'package:mobile_app/config/app_constants.dart';
import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/documentation/documentation_status_model.dart';
import 'package:mobile_app/models/project/analysis_model.dart';
import 'package:mobile_app/models/project/project_model.dart';

class ProjectApiService {
  final DioClient _dioClient;

  ProjectApiService(this._dioClient);

  Future<List<ProjectModel>> getProjects() async {
    final response = await _dioClient.get(ApiEndpoints.projects);
    final data = response.data as Map<String, dynamic>;
    final projects = data['projects'] as List<dynamic>? ?? [];
    return projects
        .map((p) => ProjectModel.fromJson(p as Map<String, dynamic>))
        .toList();
  }

  Future<ProjectModel> createProject({
    required String name,
    required int repositoryId,
    String? description,
  }) async {
    final response = await _dioClient.post(
      ApiEndpoints.projects,
      data: {
        'name': name,
        'repository_id': repositoryId,
        'description': description,
      },
    );
    final data = response.data as Map<String, dynamic>;
    return ProjectModel.fromJson(data['project'] as Map<String, dynamic>);
  }

  Future<ProjectAnalysisModel> getAnalysis(int projectId, int analysisId) async {
    final response = await _dioClient.get(ApiEndpoints.projectAnalysis(projectId, analysisId));
    final data = response.data as Map<String, dynamic>;
    return ProjectAnalysisModel.fromJson(data);
  }

  Future<Map<String, dynamic>> triggerAnalysis(int projectId) async {
    // Analysis runs synchronously server-side; allow it time to finish.
    final response = await _dioClient.post(
      ApiEndpoints.projectAnalyze(projectId),
      options: Options(receiveTimeout: AppConstants.analysisTimeout),
    );
    return response.data as Map<String, dynamic>;
  }

  Future<DocumentationStatusModel> getDocumentationStatus(int projectId) async {
    final response = await _dioClient.get(ApiEndpoints.documentationStatus(projectId));
    final data = response.data as Map<String, dynamic>;
    return DocumentationStatusModel.fromJson(data);
  }

  Future<String> getActionToken(int projectId) async {
    final response = await _dioClient.get(ApiEndpoints.projectActionToken(projectId));
    final data = response.data as Map<String, dynamic>;
    return data['token'] as String? ?? '';
  }
}

