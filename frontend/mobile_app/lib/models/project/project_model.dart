class ProjectModel {
  final int id;
  final String name;
  final String? description;
  final int repositoryId;
  final String repositoryName;
  final String? repositoryUrl;
  final bool repositoryAccessActive;
  final int? currentAnalysisId;
  final DateTime? createdAt;

  const ProjectModel({
    required this.id,
    required this.name,
    this.description,
    required this.repositoryId,
    required this.repositoryName,
    this.repositoryUrl,
    required this.repositoryAccessActive,
    this.currentAnalysisId,
    this.createdAt,
  });

  factory ProjectModel.fromJson(Map<String, dynamic> json) {
    DateTime? parsedDate;
    if (json['created_at'] != null) {
      parsedDate = DateTime.tryParse(json['created_at'].toString());
    }

    return ProjectModel(
      id: json['id'] as int? ?? 0,
      name: json['name'] as String? ?? 'Untitled Project',
      description: json['description'] as String?,
      repositoryId: json['repository_id'] as int? ?? 0,
      repositoryName: json['repository_name'] as String? ?? 'Unknown Repository',
      repositoryUrl: json['repository_url'] as String?,
      repositoryAccessActive: json['repository_access_active'] as bool? ?? false,
      currentAnalysisId: json['current_analysis_id'] as int?,
      createdAt: parsedDate,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'name': name,
      'description': description,
      'repository_id': repositoryId,
      'repository_name': repositoryName,
      'repository_url': repositoryUrl,
      'repository_access_active': repositoryAccessActive,
      'current_analysis_id': currentAnalysisId,
      'created_at': createdAt?.toIso8601String(),
    };
  }
}

