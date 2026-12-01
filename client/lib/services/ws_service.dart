import 'dart:async';
import 'dart:convert';

import 'package:web_socket_channel/web_socket_channel.dart';

import '../core/url_helper.dart';
import '../models/message_models.dart';
import '../models/user_models.dart';

/// 低功耗 WebSocket 长连接客户端：
/// - 平时安静休眠，仅每 4 分钟发一次极简 ping 保活，最大程度省电；
/// - 断线后按 3s -> 10s -> 30s -> 60s 指数退避重连，绝不疯狂死磕耗电；
/// - 重连成功后自动触发回调，由上层按 lastSyncedMessageId 增量补齐断网期间的消息。
class WsService {
  static const _heartbeatInterval = Duration(minutes: 4);
  static const _backoffSeconds = [3, 10, 30, 60];

  WebSocketChannel? _channel;
  StreamSubscription<dynamic>? _subscription;
  Timer? _heartbeatTimer;
  Timer? _reconnectTimer;

  String? _baseUrl;
  String? _token;
  String? _deviceId;
  bool _manualClosed = false;
  bool _isConnected = false;
  int _retryAttempt = 0;

  String _appState = 'foreground';
  int? _activeFriendId;

  final _messageController = StreamController<ChatMessage>.broadcast();
  final _ackController = StreamController<ChatMessage>.broadcast();
  final _readController = StreamController<int>.broadcast();
  final _friendRequestController = StreamController<void>.broadcast();
  final _permissionController = StreamController<AiClientStatus>.broadcast();
  final _alertController = StreamController<AlertEvent>.broadcast();
  final _connectionController = StreamController<bool>.broadcast();

  bool get isConnected => _isConnected;
  Stream<ChatMessage> get onMessage => _messageController.stream;
  Stream<ChatMessage> get onMessageAck => _ackController.stream;
  Stream<int> get onReadSynced => _readController.stream;
  Stream<void> get onFriendRequest => _friendRequestController.stream;
  Stream<AiClientStatus> get onPermissionUpdated => _permissionController.stream;
  Stream<AlertEvent> get onAlertTriggered => _alertController.stream;
  Stream<bool> get onConnectionChanged => _connectionController.stream;

  void connect({
    required String baseUrl,
    required String token,
    required String deviceId,
  }) {
    _baseUrl = baseUrl;
    _token = token;
    _deviceId = deviceId;
    _manualClosed = false;
    _retryAttempt = 0;
    _openSocket();
  }

  void disconnect() {
    _manualClosed = true;
    _cleanupSocket();
    _setConnected(false);
  }

  void reportClientState({
    required String appState,
    int? activeFriendId,
  }) {
    _appState = appState;
    _activeFriendId = appState == 'foreground' ? activeFriendId : null;
    if (_isConnected) {
      _sendRaw({
        'type': 'client.state',
        'app_state': _appState,
        'active_friend_id': _activeFriendId,
      });
    }
  }

  bool sendChatMessage({
    required int receiverId,
    required String contentText,
    required String clientMsgId,
  }) {
    if (!_isConnected) return false;
    _sendRaw({
      'type': 'chat.send',
      'receiver_id': receiverId,
      'msg_type': 'text',
      'content_text': contentText,
      'client_msg_id': clientMsgId,
    });
    return true;
  }

  void _openSocket() {
    _cleanupSocket();
    if (_manualClosed || _baseUrl == null || _token == null || _deviceId == null) {
      return;
    }

    final uri = UrlHelper.buildWebSocketUri(
      baseUrl: _baseUrl!,
      token: _token!,
      deviceId: _deviceId!,
    );

    try {
      _channel = WebSocketChannel.connect(uri);
      _subscription = _channel!.stream.listen(
        _handleIncoming,
        onError: (_) => _scheduleReconnect(),
        onDone: _scheduleReconnect,
        cancelOnError: true,
      );
    } catch (_) {
      _scheduleReconnect();
    }
  }

  void _handleIncoming(dynamic raw) {
    if (raw is! String) return;
    Map<String, dynamic> event;
    try {
      event = jsonDecode(raw) as Map<String, dynamic>;
    } catch (_) {
      return;
    }

    final type = event['type'] as String?;
    final data = event['data'];

    switch (type) {
      case 'ws.connected':
        _retryAttempt = 0;
        _setConnected(true);
        _startHeartbeat();
        // 连上瞬间立即同步前后台与当前查看聊天窗状态
        reportClientState(appState: _appState, activeFriendId: _activeFriendId);
        break;
      case 'chat.message':
        if (data is Map<String, dynamic>) {
          _messageController.add(ChatMessage.fromJson(data));
        }
        break;
      case 'chat.ack':
        if (data is Map<String, dynamic>) {
          _ackController.add(ChatMessage.fromJson(data));
        }
        break;
      case 'chat.read':
        if (data is Map<String, dynamic> && data['friend_id'] is int) {
          _readController.add(data['friend_id'] as int);
        }
        break;
      case 'friend.request':
        _friendRequestController.add(null);
        break;
      case 'ai.permission.updated':
        if (data is Map<String, dynamic>) {
          _permissionController.add(AiClientStatus.fromJson(data));
        }
        break;
      case 'alert.trigger':
        if (data is Map<String, dynamic>) {
          _alertController.add(AlertEvent.fromJson(data));
        }
        break;
      default:
        break;
    }
  }

  void _startHeartbeat() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = Timer.periodic(_heartbeatInterval, (_) {
      if (_isConnected) {
        _sendRaw({'type': 'ping'});
      }
    });
  }

  void _scheduleReconnect() {
    _cleanupSocket();
    _setConnected(false);
    if (_manualClosed) return;

    final idx = _retryAttempt < _backoffSeconds.length
        ? _retryAttempt
        : _backoffSeconds.length - 1;
    final delaySeconds = _backoffSeconds[idx];
    _retryAttempt += 1;

    _reconnectTimer = Timer(Duration(seconds: delaySeconds), _openSocket);
  }

  void _sendRaw(Map<String, dynamic> payload) {
    try {
      _channel?.sink.add(jsonEncode(payload));
    } catch (_) {
      // 发送异常时交由 onDone/onError 触发自动重连
    }
  }

  void _cleanupSocket() {
    _heartbeatTimer?.cancel();
    _heartbeatTimer = null;
    _reconnectTimer?.cancel();
    _reconnectTimer = null;
    _subscription?.cancel();
    _subscription = null;
    try {
      _channel?.sink.close();
    } catch (_) {}
    _channel = null;
  }

  void _setConnected(bool value) {
    if (_isConnected != value) {
      _isConnected = value;
      _connectionController.add(value);
    }
  }

  void dispose() {
    disconnect();
    _messageController.close();
    _ackController.close();
    _readController.close();
    _friendRequestController.close();
    _permissionController.close();
    _alertController.close();
    _connectionController.close();
  }
}
