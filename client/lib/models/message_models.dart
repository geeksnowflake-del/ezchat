// 聊天消息（预留未来文件/图片扩展位）与高优分级提醒事件模型。

class ChatMessage {
  final int id;
  final String conversationKey;
  final int senderId;
  final int receiverId;
  // 消息类型：当前支持 text，未来平滑扩展 image / file / audio / video
  final String msgType;
  final String contentText;
  final Map<String, dynamic> payload;
  final bool isAiReply;
  final bool isRead;
  final DateTime createdAt;
  final String? clientMsgId;
  final bool isPending;
  final bool isFailed;

  const ChatMessage({
    required this.id,
    required this.conversationKey,
    required this.senderId,
    required this.receiverId,
    required this.msgType,
    required this.contentText,
    required this.payload,
    required this.isAiReply,
    required this.isRead,
    required this.createdAt,
    this.clientMsgId,
    this.isPending = false,
    this.isFailed = false,
  });

  factory ChatMessage.fromJson(Map<String, dynamic> json) {
    return ChatMessage(
      id: json['id'] as int,
      conversationKey: json['conversation_key'] as String? ?? '',
      senderId: json['sender_id'] as int,
      receiverId: json['receiver_id'] as int,
      msgType: json['msg_type'] as String? ?? 'text',
      contentText: json['content_text'] as String? ?? '',
      payload: (json['payload'] as Map<String, dynamic>?) ?? const {},
      isAiReply: json['is_ai_reply'] as bool? ?? false,
      isRead: json['is_read'] as bool? ?? false,
      createdAt: DateTime.parse(json['created_at'] as String),
      clientMsgId: json['client_msg_id'] as String?,
    );
  }
}

class AlertEvent {
  final int senderId;
  final String senderName;
  final String level; // "important" | "urgent"
  final String originalLevel;
  final String reason;
  final String preview;
  final int messageId;

  const AlertEvent({
    required this.senderId,
    required this.senderName,
    required this.level,
    required this.originalLevel,
    required this.reason,
    required this.preview,
    required this.messageId,
  });

  bool get isUrgent => level == 'urgent';

  factory AlertEvent.fromJson(Map<String, dynamic> json) {
    return AlertEvent(
      senderId: json['sender_id'] as int? ?? 0,
      senderName: json['sender_name'] as String? ?? '好友',
      level: json['level'] as String? ?? 'important',
      originalLevel: json['original_level'] as String? ?? 'important',
      reason: json['reason'] as String? ?? '',
      preview: json['preview'] as String? ?? '',
      messageId: json['message_id'] as int? ?? 0,
    );
  }
}
