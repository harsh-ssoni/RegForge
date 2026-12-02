class UserModel {
  final int id;
  final int githubId;
  final String githubUsername;
  final String? name;
  final String? avatarUrl;
  final String? profileUrl;

  const UserModel({
    required this.id,
    required this.githubId,
    required this.githubUsername,
    this.name,
    this.avatarUrl,
    this.profileUrl,
  });

  String get displayName => (name != null && name!.trim().isNotEmpty) ? name! : githubUsername;

  factory UserModel.fromJson(Map<String, dynamic> json) {
    return UserModel(
      id: json['id'] as int? ?? 0,
      githubId: json['github_id'] as int? ?? 0,
      githubUsername: json['github_username'] as String? ?? '',
      name: json['name'] as String?,
      avatarUrl: json['avatar_url'] as String?,
      profileUrl: json['profile_url'] as String?,
    );
  }

  Map<String, dynamic> toJson() {
    return {
      'id': id,
      'github_id': githubId,
      'github_username': githubUsername,
      'name': name,
      'avatar_url': avatarUrl,
      'profile_url': profileUrl,
    };
  }

  UserModel copyWith({
    int? id,
    int? githubId,
    String? githubUsername,
    String? name,
    String? avatarUrl,
    String? profileUrl,
  }) {
    return UserModel(
      id: id ?? this.id,
      githubId: githubId ?? this.githubId,
      githubUsername: githubUsername ?? this.githubUsername,
      name: name ?? this.name,
      avatarUrl: avatarUrl ?? this.avatarUrl,
      profileUrl: profileUrl ?? this.profileUrl,
    );
  }

  @override
  bool operator ==(Object other) {
    if (identical(this, other)) return true;
    return other is UserModel &&
        other.id == id &&
        other.githubId == githubId &&
        other.githubUsername == githubUsername;
  }

  @override
  int get hashCode => Object.hash(id, githubId, githubUsername);
}

