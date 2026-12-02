import 'package:mobile_app/core/network/api_endpoints.dart';
import 'package:mobile_app/core/network/dio_client.dart';
import 'package:mobile_app/models/overview/telemetry_model.dart';

class OverviewApiService {
  final DioClient _dioClient;

  OverviewApiService(this._dioClient);

  Future<OverviewTelemetryModel> getTelemetry() async {
    final response = await _dioClient.get(ApiEndpoints.overviewTelemetry);
    final data = response.data as Map<String, dynamic>;
    return OverviewTelemetryModel.fromJson(data);
  }
}

