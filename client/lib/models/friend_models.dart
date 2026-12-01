// 好友搜索、好友请求与好友列表数据模型。

class UserSearchItem {
  final int id;
  final String username;
  final String nickname;
  final bool isFriend;
  final bool hasPendingOutgoing;
  final bool hasPendingIncoming;

  const UserSearchItem({
    required this.id,
    required this.username,
    required this.nickname,
    required this.isFriend,
    required this.hasPendingOutgoing,
    required this.hasPendingIncoming,
  });

  factory UserSearchItem.fromJson(Map<String, dynamic> json) {
    return UserSearchItem(
      id: json['id'] as int,
      username: json['username'] as String,
      nickname: json['nickname'] as String,
      isFriend: json['is_friend'] as bool? ?? false,
      hasPendingOutgoing: json['has_pending_outgoing'] as bool? ?? false,
      hasPendingIncoming: json['has_pending_incoming'] as bool? ?? false,
    );
  }
}

class FriendRequestItem {
  final int id;
  final int fromUserId;
  final String fromUsername;
  final String fromNickname;
  final int toUserId;
  final String toUsername;
  final String toNickname;
  final String message;
  final String status;
  final DateTime createdAt;

  const FriendRequestItem({
    required this.id,
    required this.fromUserId,
    required this.fromUsername,
    required this.fromNickname,
    required this.toUserId,
    required this.toUsername,
    required this.toNickname,
    required this.message,
    required this.status,
    required this.createdAt,
  });

  factory FriendRequestItem.fromJson(Map<String, dynamic> json) {
    return FriendRequestItem(
      id: json['id'] as int,
      fromUserId: json['from_user_id'] as int,
      fromUsername: json['from_username'] as String,
      fromNickname: json['from_nickname'] as String,
      toUserId: json['to_user_id'] as int,
      toUsername: json['to_username'] as String,
      toNickname: json['to_nickname'] as String,
      message: json['message'] as String? ?? '',
      status: json['status'] as String? ?? 'pending',
      createdAt: DateTime.parse(json['created_at'] as String),
    );
  }
}

class FriendRequestList {
  final int pendingIncomingCount;
  final List<FriendRequestItem> incoming;
  final List<FriendRequestItem> outgoing;

  const FriendRequestList({
    required this.pendingIncomingCount,
    required this.incoming,
    required this.outgoing,
  });

  factory FriendRequestList.empty() => const FriendRequestList(
        pendingIncomingCount: 0,
        incoming: [],
        outgoing: [],
      );

  factory FriendRequestList.fromJson(Map<String, dynamic> json) {
    return FriendRequestList(
      pendingIncomingCount: json['pending_incoming_count'] as int? ?? 0,
      incoming: (json['incoming'] as List<dynamic>? ?? [])
          .map((e) => FriendRequestItem.fromJson(e as Map<String, dynamic>))
          .toList(),
      outgoing: (json['outgoing'] as List<dynamic>? ?? [])
          .map((e) => FriendRequestItem.fromJson(e as Map<String, dynamic>))
          .toList(),
    );
  }
}

class FriendItem {
  final int friendId;
  final String username;
  final String nickname;
  final DateTime becameFriendsAt;
  final int unreadCount;
  final String? lastMessagePreview;
  final DateTime? lastMessageAt;

  const FriendItem({
    required this.friendId,
    required this.username,
    required this.nickname,
    required this.becameFriendsAt,
    required this.unreadCount,
    this.lastMessagePreview,
    this.lastMessageAt,
  });

  factory FriendItem.fromJson(Map<String, dynamic> json) {
    return FriendItem(
      friendId: json['friend_id'] as int,
      username: json['username'] as String,
      nickname: json['nickname'] as String,
      becameFriendsAt: DateTime.parse(json['became_friends_at'] as String),
      unreadCount: json['unread_count'] as int? ?? 0,
      lastMessagePreview: json['last_message_preview'] as String?,
      lastMessageAt: json['last_message_at'] != null
          ? DateTime.parse(json['last_message_at'] as String)
          : null,
    );
  }

  FriendItem copyWith({
    int? unreadCount,
    String? lastMessagePreview,
    DateTime? lastMessageAt,
  }) {
    return FriendItem(
      friendId: friendId,
      username: username,
      nickname: nickname,
      becameFriendsAt: becameFriendsAt,
      unreadCount: unreadCount ?? this.unreadCount,
      lastMessagePreview: lastMessagePreview ?? this.lastMessagePreview,
      lastMessageAt: lastMessageAt ?? this.lastMessageAt,
    );
  }
}
