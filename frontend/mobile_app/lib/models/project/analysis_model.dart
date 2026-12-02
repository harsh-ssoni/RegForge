class ProjectAnalysisModel {
  final int id;
  final int projectId;
  final String commitSha;
  final int analysisNumber;
  final int? parentAnalysisId;
  final String status;
  final int filesScanned;
  final int filesParsed;
  final int filesFailed;
  final int unsupportedFiles;
  final int parseErrors;
  final DateTime? startedAt;
  final DateTime? completedAt;

  const ProjectAnalysisModel({
    required this.id,
    required this.projectId,
    required this.commitSha,
    required this.analysisNumber,
    this.parentAnalysisId,
    required this.status,
    this.filesScanned = 0,
    this.filesParsed = 0,
    this.filesFailed = 0,
    this.unsupportedFiles = 0,
    this.parseErrors = 0,
    this.startedAt,
    this.completedAt,
  });

  bool get isCompleted => status.toLowerCase() == 'completed';
  bool get isRunning => status.toLowerCase() == 'running';
  bool get isFailed => status.toLowerCase() == 'failed';

  factory ProjectAnalysisModel.fromJson(Map<String, dynamic> json) {
    DateTime? parseDate(dynamic val) {
      if (val == null) return null;
      return DateTime.tryParse(val.toString());
    }

    return ProjectAnalysisModel(
      id: json['id'] as int? ?? 0,
      projectId: json['project_id'] as int? ?? 0,
      commitSha: json['commit_sha'] as String? ?? '',
      analysisNumber: json['analysis_number'] as int? ?? 1,
      parentAnalysisId: json['parent_analysis_id'] as int?,
      status: json['status'] as String? ?? 'pending',
      filesScanned: json['files_scanned'] as int? ?? 0,
      filesParsed: json['files_parsed'] as int? ?? 0,
      filesFailed: json['files_failed'] as int? ?? 0,
      unsupportedFiles: json['unsupported_files'] as int? ?? 0,
      parseErrors: json['parse_errors'] as int? ?? 0,
      startedAt: parseDate(json['started_at']),
      completedAt: parseDate(json['completed_at']),
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'project_id': projectId,
      'commit_sha': commitSha,
      'analysis_number': analysisNumber,
      'parent_analysis_id': parentAnalysisId,
      'status': status,
      'files_scanned': filesScanned,
      'files_parsed': filesParsed,
      'files_failed': filesFailed,
      'unsupported_files': unsupportedFiles,
      'parse_errors': parseErrors,
      'started_at': startedAt?.toIso8601String(),
      'completed_at': completedAt?.toIso8601String(),
    };
  }
}

