import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:mobile_app/models/overview/telemetry_model.dart';
import 'package:mobile_app/providers/app_providers.dart';
import 'package:mobile_app/services/api/overview_api_service.dart';

final overviewApiServiceProvider = Provider<OverviewApiService>((ref) {
  final dioClient = ref.watch(dioClientProvider);
  return OverviewApiService(dioClient);
});

class DashboardNotifier extends StateNotifier<AsyncValue<OverviewTelemetryModel>> {
  final OverviewApiService _apiService;

  DashboardNotifier(this._apiService) : super(const AsyncValue.loading()) {
    loadTelemetry();
  }

  Future<void> loadTelemetry() async {
    state = const AsyncValue.loading();
    try {
      final telemetry = await _apiService.getTelemetry();
      state = AsyncValue.data(telemetry);
    } catch (e, st) {
      state = AsyncValue.error(e, st);
    }
  }

  Future<void> refresh() async {
    try {
      final telemetry = await _apiService.getTelemetry();
      state = AsyncValue.data(telemetry);
    } catch (e, st) {
      // Keep existing data on pull-to-refresh failure if available
      if (state.hasValue) {
        // preserve old data
      } else {
        state = AsyncValue.error(e, st);
      }
    }
  }
}

final dashboardProvider =
    StateNotifierProvider<DashboardNotifier, AsyncValue<OverviewTelemetryModel>>((ref) {
  final apiService = ref.watch(overviewApiServiceProvider);
  return DashboardNotifier(apiService);
});

