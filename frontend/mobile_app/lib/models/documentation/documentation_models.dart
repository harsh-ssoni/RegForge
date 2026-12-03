class DocumentationVersionModel {
  final int id;
  final int documentationId;
  final int? analysisId;
  final int versionNumber;
  final String sourceCommitSha;
  final String? content;
  final String? aiGeneratedContent;
  final String status;
  final String? modelName;
  final String? failureReason;
  final DateTime createdAt;
  final DateTime updatedAt;

  /// Current worker step while generating: snapshot | indexing | retrieval |
  /// writing (null when unknown).
  final String? stage;

  const DocumentationVersionModel({
    required this.id,
    required this.documentationId,
    this.analysisId,
    required this.versionNumber,
    required this.sourceCommitSha,
    this.content,
    this.aiGeneratedContent,
    required this.status,
    this.modelName,
    this.failureReason,
    required this.createdAt,
    required this.updatedAt,
    this.stage,
  });

  bool get isQueued => status.toLowerCase() == 'queued';
  bool get isGenerating => status.toLowerCase() == 'generating';
  bool get isReady => status.toLowerCase() == 'ready' || status.toLowerCase() == 'active';
  bool get isFailed => status.toLowerCase() == 'failed';
  bool get isInProgress => isQueued || isGenerating;

  factory DocumentationVersionModel.fromJson(Map<String, dynamic> json) {
    DateTime parseDate(dynamic val) {
      if (val == null) return DateTime.now();
      return DateTime.tryParse(val.toString()) ?? DateTime.now();
    }

    return DocumentationVersionModel(
      id: json['id'] as int? ?? 0,
      documentationId: json['documentation_id'] as int? ?? 0,
      analysisId: json['analysis_id'] as int?,
      versionNumber: json['version_number'] as int? ?? 1,
      sourceCommitSha: json['source_commit_sha'] as String? ?? '',
      content: json['content'] as String?,
      aiGeneratedContent: json['ai_generated_content'] as String?,
      status: json['status'] as String? ?? 'queued',
      modelName: json['model_name'] as String?,
      failureReason: json['failure_reason'] as String?,
      createdAt: parseDate(json['created_at']),
      updatedAt: parseDate(json['updated_at']),
      stage: (json['generation_metadata'] is Map)
          ? (json['generation_metadata'] as Map)['stage']?.toString()
          : null,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'documentation_id': documentationId,
      'analysis_id': analysisId,
      'version_number': versionNumber,
      'source_commit_sha': sourceCommitSha,
      'content': content,
      'ai_generated_content': aiGeneratedContent,
      'status': status,
      'model_name': modelName,
      'failure_reason': failureReason,
      'created_at': createdAt.toIso8601String(),
      'updated_at': updatedAt.toIso8601String(),
    };
  }

  DocumentationVersionModel copyWith({
    int? id,
    int? documentationId,
    int? analysisId,
    int? versionNumber,
    String? sourceCommitSha,
    String? content,
    String? aiGeneratedContent,
    String? status,
    String? modelName,
    String? failureReason,
    DateTime? createdAt,
    DateTime? updatedAt,
  }) {
    return DocumentationVersionModel(
      id: id ?? this.id,
      documentationId: documentationId ?? this.documentationId,
      analysisId: analysisId ?? this.analysisId,
      versionNumber: versionNumber ?? this.versionNumber,
      sourceCommitSha: sourceCommitSha ?? this.sourceCommitSha,
      content: content ?? this.content,
      aiGeneratedContent: aiGeneratedContent ?? this.aiGeneratedContent,
      status: status ?? this.status,
      modelName: modelName ?? this.modelName,
      failureReason: failureReason ?? this.failureReason,
      createdAt: createdAt ?? this.createdAt,
      updatedAt: updatedAt ?? this.updatedAt,
    );
  }
}

class DocumentationCatalogVersion {
  final int id;
  final int versionNumber;
  final String sourceCommitSha;
  final String status;
  final DateTime createdAt;
  final int wordCount;
  final int lineCount;

  const DocumentationCatalogVersion({
    required this.id,
    required this.versionNumber,
    required this.sourceCommitSha,
    required this.status,
    required this.createdAt,
    this.wordCount = 0,
    this.lineCount = 0,
  });

  factory DocumentationCatalogVersion.fromJson(Map<String, dynamic> json) {
    return DocumentationCatalogVersion(
      id: json['id'] as int? ?? 0,
      versionNumber: json['version_number'] as int? ?? 1,
      sourceCommitSha: json['source_commit_sha'] as String? ?? '',
      status: json['status'] as String? ?? 'ready',
      createdAt: DateTime.tryParse(json['created_at']?.toString() ?? '') ?? DateTime.now(),
      wordCount: json['word_count'] as int? ?? 0,
      lineCount: json['line_count'] as int? ?? 0,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'version_number': versionNumber,
      'source_commit_sha': sourceCommitSha,
      'status': status,
      'created_at': createdAt.toIso8601String(),
      'word_count': wordCount,
      'line_count': lineCount,
    };
  }
}

class DocumentationCatalogItem {
  final int id;
  final int projectId;
  final String projectName;
  final String repositoryName;
  final String title;
  final String status;
  final List<DocumentationCatalogVersion> versions;

  const DocumentationCatalogItem({
    required this.id,
    required this.projectId,
    required this.projectName,
    required this.repositoryName,
    required this.title,
    required this.status,
    required this.versions,
  });

  DocumentationCatalogVersion? get latestVersion => versions.isNotEmpty ? versions.first : null;
  bool get isStale => status.toLowerCase() == 'stale';

  factory DocumentationCatalogItem.fromJson(Map<String, dynamic> json) {
    final rawVersions = json['versions'] as List<dynamic>? ?? [];
    return DocumentationCatalogItem(
      id: json['id'] as int? ?? 0,
      projectId: json['project_id'] as int? ?? 0,
      projectName: json['project_name'] as String? ?? 'Untitled Project',
      repositoryName: json['repository_name'] as String? ?? 'Unknown Repository',
      title: json['title'] as String? ?? 'Repository Documentation',
      status: json['status'] as String? ?? 'active',
      versions: rawVersions
          .map((v) => DocumentationCatalogVersion.fromJson(v as Map<String, dynamic>))
          .toList(),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'project_id': projectId,
      'project_name': projectName,
      'repository_name': repositoryName,
      'title': title,
      'status': status,
      'versions': versions.map((v) => v.toJson()).toList(),
    };
  }
}

class DocumentationGenerationResponse {
  final int documentationId;
  final int versionId;
  final int jobId;
  final String status;

  const DocumentationGenerationResponse({
    required this.documentationId,
    required this.versionId,
    required this.jobId,
    required this.status,
  });

  factory DocumentationGenerationResponse.fromJson(Map<String, dynamic> json) {
    return DocumentationGenerationResponse(
      documentationId: json['documentation_id'] as int? ?? 0,
      versionId: json['version_id'] as int? ?? 0,
      jobId: json['job_id'] as int? ?? 0,
      status: json['status'] as String? ?? 'queued',
    );
  }
}

class DocumentationCommitResponse {
  final String commitSha;
  final String htmlUrl;
  final String filePath;
  final String branch;

  const DocumentationCommitResponse({
    required this.commitSha,
    required this.htmlUrl,
    required this.filePath,
    required this.branch,
  });

  factory DocumentationCommitResponse.fromJson(Map<String, dynamic> json) {
    return DocumentationCommitResponse(
      commitSha: json['commit_sha'] as String? ?? '',
      htmlUrl: json['html_url'] as String? ?? '',
      filePath: json['file_path'] as String? ?? 'README.md',
      branch: json['branch'] as String? ?? 'main',
    );
  }
}

