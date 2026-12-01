import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:uuid/uuid.dart';

import '../core/storage.dart';
import '../models/friend_models.dart';
import '../models/message_models.dart';
import '../models/user_models.dart';
import '../services/api_client.dart';
import '../services/notification/platform_notifier.dart';
import '../services/ws_service.dart';

/// 应用全局状态中心：统一管理认证、好友、好友请求、实时聊天、云端同步与分级强提醒。
class AppProvider extends ChangeNotifier {
  final AppStorage storage;
  final ApiClient api;
  final WsService ws;
  final PlatformNotifier notifier;

  bool initialized = false;
  bool loading = false;
  UserProfile? currentUser;
  String deviceId = '';
  AiClientStatus aiStatus = AiClientStatus.empty();
  List<FriendItem> friends = [];
  FriendRequestList friendRequests = FriendRequestList.empty();

  // 按好友 ID 存储本地内存消息缓存（按时间从旧到新排序）
  final Map<int, List<ChatMessage>> _messagesByFriend = {};
  final Map<int, bool> _hasMoreByFriend = {};
  int? _activeFriendId;

  // 当收到 urgent 紧急提醒时弹出全屏提醒页的回调
  void Function(AlertEvent alert)? onShowUrgentScreen;
  // 当收到普通高优提醒或点击通知时跳转会话的回调
  void Function(int senderId)? onOpenFriendChat;

  final List<StreamSubscription<dynamic>> _subs = [];

  AppProvider({
    required this.storage,
    required this.api,
    required this.ws,
    required this.notifier,
  });

  bool get isLoggedIn => currentUser != null;
  bool get wsConnected => ws.isConnected;
  String get serverUrl => storage.serverUrl;

  List<ChatMessage> messagesFor(int friendId) =>
      List.unmodifiable(_messagesByFriend[friendId] ?? const []);

  bool hasMoreHistory(int friendId) => _hasMoreByFriend[friendId] ?? true;

  /// 启动初始化：恢复服务器地址与登录凭证，自动拉取数据并建立低功耗长连接。
  Future<void> init() async {
    deviceId = await storage.getOrCreateDeviceId();
    api.configure(baseUrl: storage.serverUrl, token: storage.token);

    await notifier.initialize(
      onNotificationTap: (senderId) => onOpenFriendChat?.call(senderId),
    );
    _bindWsStreams();

    if (storage.token != null && storage.token!.isNotEmpty) {
      try {
        currentUser = await api.getMe();
        await _onAuthenticated();
      } catch (_) {
        await storage.clearSession();
        api.clearToken();
        currentUser = null;
      }
    }
    initialized = true;
    notifyListeners();
  }

  Future<void> login({
    required String serverUrl,
    required String username,
    required String password,
  }) async {
    loading = true;
    notifyListeners();
    try {
      api.configure(baseUrl: serverUrl);
      await storage.setServerUrl(api.baseUrl);

      final result = await api.login(
        username: username.trim(),
        password: password,
        deviceId: deviceId,
        deviceName: kIsWeb ? 'Safari / Web 浏览器' : 'Flutter 移动客户端',
        platform: kIsWeb ? 'web_pwa' : 'android',
      );
      await storage.setToken(result.token);
      api.configure(token: result.token);
      currentUser = result.user;
      await _onAuthenticated();
    } finally {
      loading = false;
      notifyListeners();
    }
  }

  Future<void> registerAndLogin({
    required String serverUrl,
    required String username,
    required String password,
    required String inviteCode,
    String? nickname,
  }) async {
    loading = true;
    notifyListeners();
    try {
      api.configure(baseUrl: serverUrl);
      await storage.setServerUrl(api.baseUrl);
      await api.register(
        username: username.trim(),
        password: password,
        inviteCode: inviteCode.trim(),
        nickname: nickname,
      );
    } finally {
      loading = false;
      notifyListeners();
    }
    await login(serverUrl: serverUrl, username: username, password: password);
  }

  Future<void> logout() async {
    ws.disconnect();
    await notifier.syncBackgroundGuard(shouldRun: false);
    await storage.clearSession();
    api.clearToken();
    currentUser = null;
    aiStatus = AiClientStatus.empty();
    friends = [];
    friendRequests = FriendRequestList.empty();
    _messagesByFriend.clear();
    _hasMoreByFriend.clear();
    _activeFriendId = null;
    notifyListeners();
  }

  Future<void> refreshAll() async {
    if (!isLoggedIn) return;
    final results = await Future.wait([
      api.listFriends(),
      api.listFriendRequests(),
      api.getAiStatus(),
    ]);
    friends = results[0] as List<FriendItem>;
    friendRequests = results[1] as FriendRequestList;
    aiStatus = results[2] as AiClientStatus;
    await notifier.syncBackgroundGuard(shouldRun: aiStatus.backgroundGuardNeeded);
    notifyListeners();
  }

  Future<void> loadHistory(int friendId, {bool loadOlder = false}) async {
    final current = _messagesByFriend[friendId] ?? [];
    final beforeId = loadOlder && current.isNotEmpty ? current.first.id : null;
    final res = await api.getHistory(friendId: friendId, beforeId: beforeId, limit: 30);

    if (loadOlder) {
      _messagesByFriend[friendId] = _mergeMessages(res.items, current);
    } else {
      _messagesByFriend[friendId] = _mergeMessages(current, res.items);
    }
    _hasMoreByFriend[friendId] = res.hasMore;

    if (res.items.isNotEmpty) {
      await storage.setLastSyncedMessageId(res.items.last.id);
    }
    notifyListeners();
  }

  Future<void> sendTextMessage(int friendId, String text) async {
    final trimmed = text.trim();
    if (trimmed.isEmpty || currentUser == null) return;

    final clientMsgId = const Uuid().v4();
    final sentViaWs = ws.sendChatMessage(
      receiverId: friendId,
      contentText: trimmed,
      clientMsgId: clientMsgId,
    );

    // 若 WS 暂时断开，自动回退 HTTP 接口发送保证消息不丢
    if (!sentViaWs) {
      final msg = await api.sendMessageHttp(
        receiverId: friendId,
        contentText: trimmed,
        clientMsgId: clientMsgId,
      );
      _ingestIncomingMessage(msg);
    }
  }

  Future<void> enterChat(int friendId) async {
    _activeFriendId = friendId;
    ws.reportClientState(appState: 'foreground', activeFriendId: friendId);
    await loadHistory(friendId);
    await markRead(friendId);
  }

  void leaveChat() {
    _activeFriendId = null;
    ws.reportClientState(appState: 'foreground', activeFriendId: null);
  }

  void onAppLifecycleChanged(bool isForeground) {
    if (!isLoggedIn) return;
    ws.reportClientState(
      appState: isForeground ? 'foreground' : 'background',
      activeFriendId: isForeground ? _activeFriendId : null,
    );
  }

  Future<void> markRead(int friendId) async {
    await api.markConversationRead(friendId);
    friends = friends
        .map((f) => f.friendId == friendId ? f.copyWith(unreadCount: 0) : f)
        .toList();
    notifyListeners();
  }

  Future<void> updatePreferences({
    bool? fullscreenEnabled,
    bool? autoReplyEnabled,
    String? autoReplyPersona,
  }) async {
    aiStatus = await api.updateAiPreferences(
      fullscreenEnabled: fullscreenEnabled,
      autoReplyEnabled: autoReplyEnabled,
      autoReplyPersona: autoReplyPersona,
    );
    notifyListeners();
  }

  Future<void> updateNickname(String nickname) async {
    currentUser = await api.updateNickname(nickname);
    notifyListeners();
  }

  Future<void> changePassword(String oldPwd, String newPwd) async {
    final newToken = await api.changePassword(
      oldPassword: oldPwd,
      newPassword: newPwd,
    );
    await storage.setToken(newToken);
    api.configure(token: newToken);
    ws.connect(baseUrl: api.baseUrl, token: newToken, deviceId: deviceId);
  }

  Future<void> logoutOtherDevices() async {
    final newToken = await api.logoutOtherDevices();
    await storage.setToken(newToken);
    api.configure(token: newToken);
    ws.connect(baseUrl: api.baseUrl, token: newToken, deviceId: deviceId);
  }

  /// 网页端（特别是 iPhone Safari PWA）点击按钮后一键订阅免费离线锁屏通知。
  Future<void> enableWebPushNotifications() async {
    final vapidPublicKey = await api.getWebPushVapidPublicKey();
    final creds = await notifier.subscribeWebPush(vapidPublicKey);
    await api.subscribeWebPush(
      endpoint: creds.endpoint,
      p256dh: creds.p256dh,
      auth: creds.auth,
    );
    notifyListeners();
  }

  /// 向当前账号绑定的 Safari / 浏览器发送一条延迟测试锁屏通知（默认 3 秒，方便顺手锁屏验收）。
  Future<String> sendTestWebPush({int delaySeconds = 3}) {
    return api.sendTestWebPush(delaySeconds: delaySeconds);
  }

  Future<void> _onAuthenticated() async {
    await refreshAll();
    ws.connect(
      baseUrl: api.baseUrl,
      token: storage.token!,
      deviceId: deviceId,
    );
  }

  void _bindWsStreams() {
    _subs.addAll([
      ws.onConnectionChanged.listen((connected) async {
        notifyListeners();
        if (connected && isLoggedIn) {
          await _syncMissedMessages();
        }
      }),
      ws.onMessage.listen(_ingestIncomingMessage),
      ws.onMessageAck.listen(_ingestIncomingMessage),
      ws.onReadSynced.listen((friendId) {
        friends = friends
            .map((f) => f.friendId == friendId ? f.copyWith(unreadCount: 0) : f)
            .toList();
        notifyListeners();
      }),
      ws.onFriendRequest.listen((_) async {
        friendRequests = await api.listFriendRequests();
        notifyListeners();
      }),
      ws.onPermissionUpdated.listen((updated) async {
        aiStatus = updated;
        await notifier.syncBackgroundGuard(
          shouldRun: updated.backgroundGuardNeeded,
        );
        notifyListeners();
      }),
      ws.onAlertTriggered.listen((alert) async {
        final showedNativeOverlay = await notifier.showAlert(alert);
        if (alert.isUrgent && !showedNativeOverlay) {
          onShowUrgentScreen?.call(alert);
        }
      }),
    ]);
  }

  Future<void> _syncMissedMessages() async {
    try {
      final res = await api.syncMessages(afterId: storage.lastSyncedMessageId);
      for (final msg in res.items) {
        _ingestIncomingMessage(msg, silent: true);
      }
      if (res.latestId > 0) {
        await storage.setLastSyncedMessageId(res.latestId);
      }
      await refreshAll();
    } catch (_) {
      // 网络波动时忽略，下次重连继续按游标补齐
    }
  }

  void _ingestIncomingMessage(ChatMessage msg, {bool silent = false}) {
    final myId = currentUser?.id;
    if (myId == null) return;
    final peerId = msg.senderId == myId ? msg.receiverId : msg.senderId;

    final existing = _messagesByFriend[peerId] ?? [];
    _messagesByFriend[peerId] = _mergeMessages(existing, [msg]);
    storage.setLastSyncedMessageId(msg.id);

    final isViewingPeer = _activeFriendId == peerId;
    friends = friends.map((f) {
      if (f.friendId != peerId) return f;
      final nextUnread = (msg.senderId != myId && !isViewingPeer)
          ? f.unreadCount + 1
          : (isViewingPeer ? 0 : f.unreadCount);
      return f.copyWith(
        unreadCount: nextUnread,
        lastMessagePreview: msg.contentText,
        lastMessageAt: msg.createdAt,
      );
    }).toList();

    if (msg.senderId != myId && isViewingPeer && !silent) {
      api.markConversationRead(peerId).catchError((_) {});
    }
    if (!silent) {
      notifyListeners();
    }
  }

  List<ChatMessage> _mergeMessages(
    List<ChatMessage> a,
    List<ChatMessage> b,
  ) {
    final byId = <int, ChatMessage>{};
    for (final m in a) {
      byId[m.id] = m;
    }
    for (final m in b) {
      byId[m.id] = m;
    }
    final merged = byId.values.toList()..sort((x, y) => x.id.compareTo(y.id));
    return merged;
  }

  @override
  void dispose() {
    for (final sub in _subs) {
      sub.cancel();
    }
    ws.dispose();
    super.dispose();
  }
}
