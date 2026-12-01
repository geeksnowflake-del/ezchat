import 'package:dio/dio.dart';

import '../core/url_helper.dart';
import '../models/friend_models.dart';
import '../models/message_models.dart';
import '../models/user_models.dart';

/// 统一的接口异常类，始终携带面向用户的清晰中文提示。
class ApiException implements Exception {
  final String message;
  final int? statusCode;

  ApiException(this.message, {this.statusCode});

  @override
  String toString() => message;
}

/// REST API 客户端：封装全部后端接口并自动附加 Bearer Token。
class ApiClient {
  late Dio _dio;
  String _baseUrl = 'http://127.0.0.1:8000';
  String? _token;

  ApiClient() {
    _dio = _buildDio(_baseUrl);
  }

  String get baseUrl => _baseUrl;

  void configure({String? baseUrl, String? token}) {
    if (baseUrl != null) {
      _baseUrl = UrlHelper.normalizeBaseUrl(baseUrl);
      _dio = _buildDio(_baseUrl);
    }
    if (token != null) {
      _token = token.isEmpty ? null : token;
    }
  }

  void clearToken() {
    _token = null;
  }

  Dio _buildDio(String baseUrl) {
    final dio = Dio(
      BaseOptions(
        baseUrl: baseUrl,
        connectTimeout: const Duration(seconds: 12),
        receiveTimeout: const Duration(seconds: 15),
        headers: {'Content-Type': 'application/json'},
      ),
    );
    dio.interceptors.add(
      InterceptorsWrapper(
        onRequest: (options, handler) {
          if (_token != null && _token!.isNotEmpty) {
            options.headers['Authorization'] = 'Bearer $_token';
          }
          handler.next(options);
        },
      ),
    );
    return dio;
  }

  Future<T> _run<T>(Future<Response<dynamic>> Function() request, T Function(dynamic data) parser) async {
    try {
      final resp = await request();
      return parser(resp.data);
    } on DioException catch (e) {
      final status = e.response?.statusCode;
      final data = e.response?.data;
      if (data is Map<String, dynamic> && data['detail'] != null) {
        throw ApiException(data['detail'].toString(), statusCode: status);
      }
      if (e.type == DioExceptionType.connectionTimeout ||
          e.type == DioExceptionType.receiveTimeout) {
        throw ApiException('连接服务器超时，请检查网络或服务器地址', statusCode: status);
      }
      throw ApiException('无法连接到服务器，请确认地址与端口正确', statusCode: status);
    }
  }

  // === 认证与多设备 ===
  Future<UserProfile> register({
    required String username,
    required String password,
    required String inviteCode,
    String? nickname,
  }) {
    return _run(
      () => _dio.post('/api/v1/auth/register', data: {
        'username': username,
        'password': password,
        'invite_code': inviteCode,
        if (nickname != null && nickname.trim().isNotEmpty) 'nickname': nickname.trim(),
      }),
      (d) => UserProfile.fromJson(d as Map<String, dynamic>),
    );
  }

  Future<({String token, UserProfile user})> login({
    required String username,
    required String password,
    required String deviceId,
    required String deviceName,
    required String platform,
  }) {
    return _run(
      () => _dio.post('/api/v1/auth/login', data: {
        'username': username,
        'password': password,
        'device_id': deviceId,
        'device_name': deviceName,
        'platform': platform,
      }),
      (d) {
        final map = d as Map<String, dynamic>;
        return (
          token: map['access_token'] as String,
          user: UserProfile.fromJson(map['user'] as Map<String, dynamic>),
        );
      },
    );
  }

  Future<UserProfile> getMe() => _run(
        () => _dio.get('/api/v1/auth/me'),
        (d) => UserProfile.fromJson(d as Map<String, dynamic>),
      );

  Future<UserProfile> updateNickname(String nickname) => _run(
        () => _dio.patch('/api/v1/auth/me', data: {'nickname': nickname}),
        (d) => UserProfile.fromJson(d as Map<String, dynamic>),
      );

  Future<String> changePassword({
    required String oldPassword,
    required String newPassword,
  }) =>
      _run(
        () => _dio.post('/api/v1/auth/password', data: {
          'old_password': oldPassword,
          'new_password': newPassword,
        }),
        (d) => (d as Map<String, dynamic>)['access_token'] as String,
      );

  Future<List<DeviceItem>> listDevices() => _run(
        () => _dio.get('/api/v1/auth/devices'),
        (d) => (d as List<dynamic>)
            .map((e) => DeviceItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Future<String> logoutOtherDevices() => _run(
        () => _dio.post('/api/v1/auth/logout-others'),
        (d) => (d as Map<String, dynamic>)['access_token'] as String,
      );

  // === 好友管理 ===
  Future<List<UserSearchItem>> searchUsers(String keyword) => _run(
        () => _dio.get('/api/v1/friends/search', queryParameters: {'username': keyword}),
        (d) => (d as List<dynamic>)
            .map((e) => UserSearchItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Future<void> sendFriendRequest({
    required String targetUsername,
    String message = '',
  }) =>
      _run(
        () => _dio.post('/api/v1/friends/requests', data: {
          'target_username': targetUsername,
          'message': message,
        }),
        (_) {},
      );

  Future<FriendRequestList> listFriendRequests() => _run(
        () => _dio.get('/api/v1/friends/requests'),
        (d) => FriendRequestList.fromJson(d as Map<String, dynamic>),
      );

  Future<void> acceptFriendRequest(int requestId) => _run(
        () => _dio.post('/api/v1/friends/requests/$requestId/accept'),
        (_) {},
      );

  Future<void> rejectFriendRequest(int requestId) => _run(
        () => _dio.post('/api/v1/friends/requests/$requestId/reject'),
        (_) {},
      );

  Future<List<FriendItem>> listFriends() => _run(
        () => _dio.get('/api/v1/friends'),
        (d) => (d as List<dynamic>)
            .map((e) => FriendItem.fromJson(e as Map<String, dynamic>))
            .toList(),
      );

  Future<void> deleteFriend(int friendId) => _run(
        () => _dio.delete('/api/v1/friends/$friendId'),
        (_) {},
      );

  // === 聊天与云端增量同步 ===
  Future<ChatMessage> sendMessageHttp({
    required int receiverId,
    required String contentText,
    String? clientMsgId,
  }) =>
      _run(
        () => _dio.post('/api/v1/messages', data: {
          'receiver_id': receiverId,
          'msg_type': 'text',
          'content_text': contentText,
          'client_msg_id': ?clientMsgId,
        }),
        (d) => ChatMessage.fromJson(d as Map<String, dynamic>),
      );

  Future<({List<ChatMessage> items, bool hasMore})> getHistory({
    required int friendId,
    int? beforeId,
    int limit = 30,
  }) =>
      _run(
        () => _dio.get('/api/v1/messages/$friendId', queryParameters: {
          'before_id': ?beforeId,
          'limit': limit,
        }),
        (d) {
          final map = d as Map<String, dynamic>;
          return (
            items: (map['items'] as List<dynamic>)
                .map((e) => ChatMessage.fromJson(e as Map<String, dynamic>))
                .toList(),
            hasMore: map['has_more'] as bool? ?? false,
          );
        },
      );

  Future<({List<ChatMessage> items, int latestId, bool hasMore})> syncMessages({
    required int afterId,
    int limit = 200,
  }) =>
      _run(
        () => _dio.get('/api/v1/messages/sync', queryParameters: {
          'after_id': afterId,
          'limit': limit,
        }),
        (d) {
          final map = d as Map<String, dynamic>;
          return (
            items: (map['items'] as List<dynamic>)
                .map((e) => ChatMessage.fromJson(e as Map<String, dynamic>))
                .toList(),
            latestId: map['latest_id'] as int? ?? afterId,
            hasMore: map['has_more'] as bool? ?? false,
          );
        },
      );

  Future<void> markConversationRead(int friendId) => _run(
        () => _dio.post('/api/v1/messages/$friendId/read'),
        (_) {},
      );

  // === 用户提醒与（已授权时的）AI 自动回复设置 ===
  Future<AiClientStatus> getAiStatus() => _run(
        () => _dio.get('/api/v1/ai/status'),
        (d) => AiClientStatus.fromJson(d as Map<String, dynamic>),
      );

  Future<AiClientStatus> updateAiPreferences({
    bool? fullscreenEnabled,
    bool? autoReplyEnabled,
    String? autoReplyPersona,
  }) =>
      _run(
        () => _dio.patch('/api/v1/ai/preferences', data: {
          'fullscreen_enabled': ?fullscreenEnabled,
          'auto_reply_enabled': ?autoReplyEnabled,
          'auto_reply_persona': ?autoReplyPersona,
        }),
        (d) => AiClientStatus.fromJson(d as Map<String, dynamic>),
      );

  // === Safari / 浏览器 Web Push 订阅 ===
  Future<String> getWebPushVapidPublicKey() => _run(
        () => _dio.get('/api/v1/push/web/vapid-public-key'),
        (d) => (d as Map<String, dynamic>)['public_key'] as String,
      );

  Future<void> subscribeWebPush({
    required String endpoint,
    required String p256dh,
    required String auth,
  }) =>
      _run(
        () => _dio.post('/api/v1/push/web/subscribe', data: {
          'endpoint': endpoint,
          'p256dh': p256dh,
          'auth': auth,
        }),
        (_) {},
      );

  Future<String> sendTestWebPush({int delaySeconds = 3}) => _run(
        () => _dio.post('/api/v1/push/web/test', data: {
          'delay_seconds': delaySeconds,
        }),
        (d) => (d as Map<String, dynamic>)['message'] as String? ?? '已发出测试通知',
      );
}
