import 'package:flutter_test/flutter_test.dart';
import 'package:mobile_app/models/auth/user_model.dart';

void main() {
  group('UserModel Tests', () {
    test('Serializes to and from JSON correctly', () {
      final json = {
        'id': 42,
        'github_id': 1234567,
        'github_username': 'octocat',
        'name': 'The Octocat',
        'avatar_url': 'https://github.com/images/error/octocat_happy.gif',
        'profile_url': 'https://github.com/octocat',
      };

      final user = UserModel.fromJson(json);

      expect(user.id, 42);
      expect(user.githubId, 1234567);
      expect(user.githubUsername, 'octocat');
      expect(user.name, 'The Octocat');
      expect(user.displayName, 'The Octocat');
      expect(user.avatarUrl, 'https://github.com/images/error/octocat_happy.gif');
      expect(user.profileUrl, 'https://github.com/octocat');

      final serialized = user.toJson();
      expect(serialized['id'], 42);
      expect(serialized['github_username'], 'octocat');
    });

    test('displayName falls back to githubUsername when name is null or empty', () {
      const userWithoutName = UserModel(
        id: 1,
        githubId: 100,
        githubUsername: 'coder123',
        name: null,
      );
      expect(userWithoutName.displayName, 'coder123');

      const userWithEmptyName = UserModel(
        id: 2,
        githubId: 101,
        githubUsername: 'dev456',
        name: '   ',
      );
      expect(userWithEmptyName.displayName, 'dev456');
    });
  });
}

