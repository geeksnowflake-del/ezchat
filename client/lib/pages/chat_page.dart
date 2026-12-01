import 'package:material_ui/material_ui.dart';
import 'package:provider/provider.dart';

import '../models/friend_models.dart';
import '../models/message_models.dart';
import '../providers/app_provider.dart';

/// 一对一实时文字聊天页面：
/// - 支持向上分页加载更早云端历史记录；
/// - 消息气泡按 msgType 分发渲染，原生兼容未来文件/图片扩展；
/// - 严格遵守隐私规则：仅对有 AI 回复权限的用户或本人展示“AI 自动回复”角标。
class ChatPage extends StatefulWidget {
  final FriendItem friend;

  const ChatPage({super.key, required this.friend});

  @override
  State<ChatPage> createState() => _ChatPageState();
}

class _ChatPageState extends State<ChatPage> {
  final _inputCtrl = TextEditingController();
  final _scrollCtrl = ScrollController();
  bool _loadingOlder = false;
  bool _sending = false;
  late final AppProvider _provider;

  @override
  void initState() {
    super.initState();
    _provider = context.read<AppProvider>();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      await _provider.enterChat(widget.friend.friendId);
      _scrollToBottom();
    });
  }

  @override
  void dispose() {
    _provider.leaveChat();
    _inputCtrl.dispose();
    _scrollCtrl.dispose();
    super.dispose();
  }

  void _scrollToBottom() {
    if (!_scrollCtrl.hasClients) return;
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scrollCtrl.hasClients) {
        _scrollCtrl.animateTo(
          _scrollCtrl.position.maxScrollExtent,
          duration: const Duration(milliseconds: 220),
          curve: Curves.easeOut,
        );
      }
    });
  }

  Future<void> _loadOlder() async {
    if (_loadingOlder) return;
    setState(() => _loadingOlder = true);
    try {
      await _provider.loadHistory(widget.friend.friendId, loadOlder: true);
    } finally {
      if (mounted) setState(() => _loadingOlder = false);
    }
  }

  Future<void> _send() async {
    final text = _inputCtrl.text.trim();
    if (text.isEmpty || _sending) return;
    _inputCtrl.clear();
    setState(() => _sending = true);
    try {
      await _provider.sendTextMessage(widget.friend.friendId, text);
      _scrollToBottom();
    } catch (e) {
      if (mounted) {
        ScaffoldMessenger.of(context)
            .showSnackBar(SnackBar(content: Text('发送失败：$e')));
      }
    } finally {
      if (mounted) setState(() => _sending = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final provider = context.watch<AppProvider>();
    final messages = provider.messagesFor(widget.friend.friendId);
    final hasMore = provider.hasMoreHistory(widget.friend.friendId);
    final myId = provider.currentUser?.id ?? 0;
    final canSeeAiTag = provider.aiStatus.showAiAutoReplyUi;

    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(widget.friend.nickname, style: const TextStyle(fontSize: 16)),
            Text(
              '@${widget.friend.username}',
              style: TextStyle(fontSize: 12, color: Colors.grey[600]),
            ),
          ],
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: ListView.builder(
              controller: _scrollCtrl,
              padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 10),
              itemCount: messages.length + (hasMore ? 1 : 0),
              itemBuilder: (context, index) {
                if (hasMore && index == 0) {
                  return Center(
                    child: TextButton(
                      onPressed: _loadingOlder ? null : _loadOlder,
                      child: Text(_loadingOlder ? '加载中...' : '加载更早的消息'),
                    ),
                  );
                }
                final msg = messages[hasMore ? index - 1 : index];
                final isMine = msg.senderId == myId;
                return _MessageBubble(
                  msg: msg,
                  isMine: isMine,
                  showAiBadge: msg.isAiReply && (isMine || canSeeAiTag),
                );
              },
            ),
          ),
          SafeArea(
            top: false,
            child: Container(
              padding: const EdgeInsets.fromLTRB(12, 8, 8, 8),
              decoration: BoxDecoration(
                color: Theme.of(context).colorScheme.surface,
                border: Border(top: BorderSide(color: Colors.grey.shade300)),
              ),
              child: Row(
                children: [
                  Expanded(
                    child: TextField(
                      controller: _inputCtrl,
                      minLines: 1,
                      maxLines: 4,
                      textInputAction: TextInputAction.send,
                      onSubmitted: (_) => _send(),
                      decoration: InputDecoration(
                        hintText: '输入消息...',
                        contentPadding: const EdgeInsets.symmetric(
                          horizontal: 14,
                          vertical: 10,
                        ),
                        border: OutlineInputBorder(
                          borderRadius: BorderRadius.circular(24),
                        ),
                      ),
                    ),
                  ),
                  const SizedBox(width: 8),
                  IconButton.filled(
                    onPressed: _sending ? null : _send,
                    icon: const Icon(Icons.send_rounded),
                  ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _MessageBubble extends StatelessWidget {
  final ChatMessage msg;
  final bool isMine;
  final bool showAiBadge;

  const _MessageBubble({
    required this.msg,
    required this.isMine,
    required this.showAiBadge,
  });

  String _renderBody() {
    switch (msg.msgType) {
      case 'text':
        return msg.contentText;
      case 'image':
        return msg.contentText.isNotEmpty ? msg.contentText : '[图片]';
      case 'file':
        return msg.contentText.isNotEmpty ? msg.contentText : '[文件]';
      default:
        return '[暂不支持的消息类型，请升级客户端]';
    }
  }

  @override
  Widget build(BuildContext context) {
    final bgColor = isMine
        ? Theme.of(context).colorScheme.primary
        : Colors.grey.shade200;
    final textColor = isMine ? Colors.white : Colors.black87;
    final localTime = msg.createdAt.toLocal();
    final timeStr =
        '${localTime.hour.toString().padLeft(2, '0')}:${localTime.minute.toString().padLeft(2, '0')}';

    return Align(
      alignment: isMine ? Alignment.centerRight : Alignment.centerLeft,
      child: Container(
        margin: const EdgeInsets.symmetric(vertical: 4),
        padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
        constraints: BoxConstraints(
          maxWidth: MediaQuery.of(context).size.width * 0.76,
        ),
        decoration: BoxDecoration(
          color: bgColor,
          borderRadius: BorderRadius.circular(14),
        ),
        child: Column(
          crossAxisAlignment:
              isMine ? CrossAxisAlignment.end : CrossAxisAlignment.start,
          children: [
            if (showAiBadge)
              Padding(
                padding: const EdgeInsets.only(bottom: 4),
                child: Text(
                  'AI 自动回复',
                  style: TextStyle(
                    fontSize: 11,
                    fontWeight: FontWeight.w600,
                    color: isMine ? Colors.white70 : Colors.blueGrey,
                  ),
                ),
              ),
            SelectableText(
              _renderBody(),
              style: TextStyle(color: textColor, fontSize: 15),
            ),
            const SizedBox(height: 4),
            Text(
              timeStr,
              style: TextStyle(
                fontSize: 11,
                color: isMine ? Colors.white70 : Colors.grey[600],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
