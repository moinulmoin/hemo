import 'dart:convert';
import 'dart:io' show Platform;

import 'package:material_ui/material_ui.dart';

import 'dataset.dart';

void main() {
  WidgetsFlutterBinding.ensureInitialized();
  final data = MessagesData.parse(messagesDatasetJson);
  runApp(MessagesApp(data: data));
}

Color _hex(String value) => Color(0xFF000000 | int.parse(value.substring(1), radix: 16));

class Palette {
  final Color bg;
  final Color rail;
  final Color surface;
  final Color line;
  final Color incoming;
  final Color outgoing;
  final Color ink;
  final Color muted;
  final Color accent;
  final Color selected;
  final Color outgoingMeta;
  final Color white;

  const Palette({
    required this.bg,
    required this.rail,
    required this.surface,
    required this.line,
    required this.incoming,
    required this.outgoing,
    required this.ink,
    required this.muted,
    required this.accent,
    required this.selected,
    required this.outgoingMeta,
    required this.white,
  });

  factory Palette.fromJson(Map<String, dynamic> json) => Palette(
        bg: _hex(json['bg'] as String),
        rail: _hex(json['rail'] as String),
        surface: _hex(json['surface'] as String),
        line: _hex(json['line'] as String),
        incoming: _hex(json['incoming'] as String),
        outgoing: _hex(json['outgoing'] as String),
        ink: _hex(json['ink'] as String),
        muted: _hex(json['muted'] as String),
        accent: _hex(json['accent'] as String),
        selected: _hex(json['selected'] as String),
        outgoingMeta: _hex(json['outgoingMeta'] as String),
        white: _hex(json['white'] as String),
      );
}

class Rules {
  final int shortStepMinutes;
  final int longStepMinutes;
  final int longThreshold;
  final int previewGraphemes;
  final int fromMeModulo;
  final List<String> groupAuthors;

  const Rules({
    required this.shortStepMinutes,
    required this.longStepMinutes,
    required this.longThreshold,
    required this.previewGraphemes,
    required this.fromMeModulo,
    required this.groupAuthors,
  });

  factory Rules.fromJson(Map<String, dynamic> json) => Rules(
        shortStepMinutes: json['shortStepMinutes'] as int,
        longStepMinutes: json['longStepMinutes'] as int,
        longThreshold: json['longThreshold'] as int,
        previewGraphemes: json['previewGraphemes'] as int,
        fromMeModulo: json['fromMeModulo'] as int,
        groupAuthors: (json['groupAuthors'] as List).cast<String>(),
      );
}

String _pad2(int n) => n < 10 ? '0$n' : '$n';

String previewOf(String text, int maxGraphemes) {
  final chars = text.characters;
  if (chars.length <= maxGraphemes) return text;
  return '${chars.take(maxGraphemes)}…';
}

String msgTime(int i, int total, int endH, int endM, Rules rules) {
  final endMin = endH * 60 + endM;
  final step = total > rules.longThreshold ? rules.longStepMinutes : rules.shortStepMinutes;
  final back = (total - 1 - i) * step;
  final mins = (endMin + 1440 - (back % 1440)) % 1440;
  return '${_pad2(mins ~/ 60)}:${_pad2(mins % 60)}';
}

class SentMessage {
  final int id;
  final String time;
  final String body;

  const SentMessage(this.id, this.time, this.body);
}

class Chat {
  final int id;
  final String name;
  final String initials;
  final Color accent;
  int unread;
  String time;
  final int baseCount;
  final int endH;
  final int endM;
  final String? direct;
  final List<String>? script;
  String preview;
  int nextMin;
  final List<SentMessage> sent = [];

  Chat({
    required this.id,
    required this.name,
    required this.initials,
    required this.accent,
    required this.unread,
    required this.time,
    required this.baseCount,
    required this.endH,
    required this.endM,
    required this.direct,
    required this.script,
    required this.preview,
  }) : nextMin = endH * 60 + endM;

  int get total => baseCount + sent.length;
}

class MessageData {
  final int id;
  final bool fromMe;
  final String author;
  final String time;
  final String body;

  const MessageData(this.id, this.fromMe, this.author, this.time, this.body);
}

class MessagesData {
  final Palette palette;
  final Rules rules;
  final List<String> engineering;
  final List<Chat> chats;

  const MessagesData({
    required this.palette,
    required this.rules,
    required this.engineering,
    required this.chats,
  });

  factory MessagesData.parse(String source) {
    final root = jsonDecode(source) as Map<String, dynamic>;
    final palette = Palette.fromJson(root['palette'] as Map<String, dynamic>);
    final rules = Rules.fromJson(root['rules'] as Map<String, dynamic>);
    final engineering = (root['engineering'] as List).cast<String>();
    final chats = <Chat>[];
    for (final raw in root['chats'] as List) {
      final json = raw as Map<String, dynamic>;
      final id = json['id'] as int;
      final baseCount = json['count'] as int;
      final end = (json['end'] as List).cast<num>();
      final script = json['script'] == null ? null : (json['script'] as List).cast<String>();
      final fallbackPreview = script == null
          ? previewOf(engineering[(baseCount - 1) % engineering.length], rules.previewGraphemes)
          : previewOf(script[script.length - 1], rules.previewGraphemes);
      chats.add(Chat(
        id: id,
        name: json['name'] as String,
        initials: json['initials'] as String,
        accent: _hex(json['accent'] as String),
        unread: json['unread'] as int,
        time: json['time'] as String,
        baseCount: baseCount,
        endH: end[0].toInt(),
        endM: end[1].toInt(),
        direct: json['direct'] as String?,
        script: script,
        preview: json['preview'] as String? ?? fallbackPreview,
      ));
    }
    return MessagesData(
      palette: palette,
      rules: rules,
      engineering: engineering,
      chats: chats,
    );
  }
}

class _MessagesScrollBehavior extends MaterialScrollBehavior {
  const _MessagesScrollBehavior();

  @override
  Widget buildScrollbar(BuildContext context, Widget child, ScrollableDetails details) => child;

  @override
  Widget buildOverscrollIndicator(BuildContext context, Widget child, ScrollableDetails details) => child;
}

class MessagesApp extends StatelessWidget {
  final MessagesData data;

  const MessagesApp({super.key, required this.data});

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Messages',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        brightness: Brightness.dark,
        scaffoldBackgroundColor: data.palette.bg,
      ),
      scrollBehavior: const _MessagesScrollBehavior(),
      home: MessagesHome(data: data),
    );
  }
}

class MessagesHome extends StatefulWidget {
  final MessagesData data;

  const MessagesHome({super.key, required this.data});

  @override
  State<MessagesHome> createState() => _MessagesHomeState();
}

class _MessagesHomeState extends State<MessagesHome> {
  late final MessagesData data = widget.data;
  late final Palette p = data.palette;
  final TextEditingController _search = TextEditingController();
  final TextEditingController _composer = TextEditingController();
  final ScrollController _scroll = ScrollController(keepScrollOffset: false);
  int _current = 0;
  bool _browsing = false;
  bool _atTop = false;
  int _nextMsgId = 20000;

  @override
  void dispose() {
    _search.dispose();
    _composer.dispose();
    _scroll.dispose();
    super.dispose();
  }

  void _openChat(int index) {
    if (index < 0 || index >= data.chats.length) return;
    setState(() {
      _current = index;
      final chat = data.chats[index];
      chat.unread = 0;
      _browsing = false;
      _atTop = false;
    });
  }

  void _send() {
    final text = _composer.text.trim();
    if (text.isEmpty) return;
    final chat = data.chats[_current];
    final id = ++_nextMsgId;
    chat.nextMin = (chat.nextMin + 3) % 1440;
    final time = '${_pad2(chat.nextMin ~/ 60)}:${_pad2(chat.nextMin % 60)}';
    setState(() {
      chat.sent.add(SentMessage(id, time, text));
      chat.time = time;
      chat.preview = previewOf(text, 42);
      chat.unread = 0;
      _atTop = false;
      _composer.clear();
    });
    WidgetsBinding.instance.addPostFrameCallback((_) {
      if (_scroll.hasClients) _scroll.jumpTo(0);
    });
  }

  void _jumpTop() {
    if (_atTop) {
      if (_scroll.hasClients) _scroll.jumpTo(0);
      return;
    }
    setState(() => _atTop = true);
  }

  void _jumpLatest() {
    if (!_atTop) {
      if (_scroll.hasClients) _scroll.jumpTo(0);
      return;
    }
    setState(() => _atTop = false);
  }

  MessageData _messageAt(Chat chat, int i) {
    final base = chat.baseCount;
    if (i >= base) {
      final sent = chat.sent[i - base];
      return MessageData(sent.id, true, 'You', sent.time, sent.body);
    }
    final rules = data.rules;
    final fromMe = i % rules.fromMeModulo == 0;
    final body = chat.script == null
        ? data.engineering[i % data.engineering.length]
        : chat.script![i % chat.script!.length];
    final author = fromMe
        ? 'You'
        : (chat.direct ?? rules.groupAuthors[(i ~/ 2) % rules.groupAuthors.length]);
    final time = msgTime(i, base, chat.endH, chat.endM, rules);
    return MessageData(i + 1, fromMe, author, time, body);
  }

  bool _chatMatches(Chat chat, String rawQuery) {
    final q = rawQuery.trim();
    if (q.isEmpty) return true;
    if (q.length > 1 && q.startsWith('#')) {
      final digits = q.substring(1);
      var allDigits = true;
      for (var k = 0; k < digits.length; k++) {
        final unit = digits.codeUnitAt(k);
        if (unit < 0x30 || unit > 0x39) {
          allDigits = false;
          break;
        }
      }
      if (allDigits) {
        final n = int.tryParse(digits);
        if (n != null && n >= 1 && n <= chat.total) return true;
      }
    }
    final lower = q.toLowerCase();
    if (chat.name.toLowerCase().contains(lower)) return true;
    if (chat.preview.toLowerCase().contains(lower)) return true;
    final script = chat.script;
    if (script != null) {
      for (final line in script) {
        if (line.toLowerCase().contains(lower)) return true;
      }
    } else {
      for (final line in data.engineering) {
        if (line.toLowerCase().contains(lower)) return true;
      }
    }
    for (final sent in chat.sent) {
      if (sent.body.toLowerCase().contains(lower)) return true;
    }
    return false;
  }

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      backgroundColor: p.bg,
      body: LayoutBuilder(
        builder: (context, constraints) {
          final wide = constraints.maxWidth >= 600;
          final Widget content;
          if (wide) {
            content = Row(
              children: [
                SizedBox(width: 300, child: _buildSidebar(wide: true)),
                Container(width: 1, color: p.line),
                Expanded(child: _buildThread(wide: true)),
              ],
            );
          } else if (_browsing) {
            content = _buildSidebar(wide: false);
          } else {
            content = _buildThread(wide: false);
          }
          return PopScope(
            canPop: wide || (_browsing && _search.text.isEmpty),
            onPopInvokedWithResult: (didPop, _) {
              if (didPop) return;
              if (!wide && !_browsing) {
                setState(() => _browsing = true);
              } else if (!wide && _browsing && _search.text.isNotEmpty) {
                _search.clear();
                setState(() {});
              }
            },
            child: content,
          );
        },
      ),
    );
  }

  Widget _buildSidebar({required bool wide}) {
    final query = _search.text;
    final matches = <int>[];
    for (var i = 0; i < data.chats.length; i++) {
      if (_chatMatches(data.chats[i], query)) matches.add(i);
    }
    final topPad = Platform.isMacOS ? 30.0 : 14.0;
    return Container(
      color: p.rail,
      padding: EdgeInsets.only(top: topPad, left: 12, right: 12, bottom: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          SizedBox(
            height: 34,
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.center,
              children: [
                Expanded(
                  child: Text(
                    'Messages',
                    maxLines: 1,
                    overflow: TextOverflow.ellipsis,
                    style: TextStyle(color: p.ink, fontSize: 24, fontWeight: FontWeight.w700),
                  ),
                ),
                Text(
                  '${data.chats.length}',
                  style: TextStyle(color: p.muted, fontSize: 12, fontWeight: FontWeight.w500),
                ),
              ],
            ),
          ),
          const SizedBox(height: 10),
          Container(
            height: 38,
            alignment: Alignment.centerLeft,
            padding: const EdgeInsets.symmetric(horizontal: 12),
            decoration: BoxDecoration(
              color: p.surface,
              borderRadius: BorderRadius.circular(10),
              border: Border.all(color: p.line, width: 1),
            ),
            child: SizedBox(
              width: double.infinity,
              child: TextField(
                controller: _search,
                onChanged: (_) => setState(() {}),
                style: TextStyle(color: p.ink, fontSize: 14),
                cursorColor: p.accent,
                cursorWidth: 1.5,
                decoration: InputDecoration(
                  isCollapsed: true,
                  border: InputBorder.none,
                  hintText: 'Search chats',
                  hintStyle: TextStyle(color: p.muted, fontSize: 14),
                  contentPadding: EdgeInsets.zero,
                ),
              ),
            ),
          ),
          const SizedBox(height: 10),
          Expanded(
            child: matches.isEmpty
                ? Padding(
                    padding: const EdgeInsets.all(16),
                    child: Align(
                      alignment: Alignment.topLeft,
                      child: Text(
                        'No matching chats',
                        style: TextStyle(color: p.muted, fontSize: 14),
                      ),
                    ),
                  )
                : ListView.builder(
                    padding: EdgeInsets.zero,
                    physics: const ClampingScrollPhysics(),
                    itemCount: matches.length,
                    itemBuilder: (context, index) {
                      final i = matches[index];
                      return Padding(
                        padding: EdgeInsets.only(bottom: index == matches.length - 1 ? 0 : 5),
                        child: _buildChatRow(data.chats[i], i, selected: wide && i == _current),
                      );
                    },
                  ),
          ),
        ],
      ),
    );
  }

  Widget _buildChatRow(Chat chat, int index, {required bool selected}) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: () => _openChat(index),
      child: Container(
        height: 54,
        padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 8),
        decoration: BoxDecoration(
          color: selected ? p.selected : Colors.transparent,
          borderRadius: BorderRadius.circular(10),
        ),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.center,
          children: [
            Container(
              width: 38,
              height: 38,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: chat.accent, shape: BoxShape.circle),
              child: Text(
                chat.initials,
                style: TextStyle(color: p.white, fontSize: 13, fontWeight: FontWeight.w700, height: 1.0),
              ),
            ),
            const SizedBox(width: 10),
            Expanded(
              child: Column(
                mainAxisAlignment: MainAxisAlignment.center,
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(
                          chat.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: p.ink, fontSize: 14, fontWeight: FontWeight.w600),
                        ),
                      ),
                      const SizedBox(width: 6),
                      Text(chat.time, style: TextStyle(color: p.muted, fontSize: 11)),
                    ],
                  ),
                  const SizedBox(height: 2),
                  SizedBox(
                    height: 18,
                    child: Row(
                      crossAxisAlignment: CrossAxisAlignment.center,
                      children: [
                        Expanded(
                          child: Text(
                            chat.preview,
                            maxLines: 1,
                            overflow: TextOverflow.ellipsis,
                            style: TextStyle(color: p.muted, fontSize: 12),
                          ),
                        ),
                        if (chat.unread > 0) ...[
                          const SizedBox(width: 6),
                          Container(
                            width: 18,
                            height: 18,
                            alignment: Alignment.center,
                            decoration: BoxDecoration(color: p.accent, shape: BoxShape.circle),
                            child: Text(
                              '${chat.unread}',
                              style: TextStyle(color: p.white, fontSize: 11, fontWeight: FontWeight.w700, height: 1.0),
                            ),
                          ),
                        ],
                      ],
                    ),
                  ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildThread({required bool wide}) {
    final chat = data.chats[_current];
    final headerHeight = wide ? 64.0 : 82.0;
    final topPad = wide ? 12.0 : 30.0;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Container(
          height: headerHeight,
          color: p.rail,
          padding: EdgeInsets.only(top: topPad, left: 16, right: 16, bottom: 12),
          child: Stack(
            children: [
              Row(
                crossAxisAlignment: CrossAxisAlignment.center,
                children: [
                  if (!wide) ...[
                    GestureDetector(
                      behavior: HitTestBehavior.opaque,
                      onTap: () => setState(() => _browsing = true),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
                        child: Text(
                          '‹ Chats',
                          style: TextStyle(color: p.accent, fontSize: 14, fontWeight: FontWeight.w600),
                        ),
                      ),
                    ),
                    const SizedBox(width: 10),
                  ],
                  Container(
                    width: 34,
                    height: 34,
                    alignment: Alignment.center,
                    decoration: BoxDecoration(color: chat.accent, shape: BoxShape.circle),
                    child: Text(
                      chat.initials,
                      style: TextStyle(color: p.white, fontSize: 12, fontWeight: FontWeight.w700, height: 1.0),
                    ),
                  ),
                  const SizedBox(width: 10),
                  Expanded(
                    child: Column(
                      mainAxisAlignment: MainAxisAlignment.center,
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(
                          chat.name,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: p.ink, fontSize: 16, fontWeight: FontWeight.w600, height: 22 / 16),
                        ),
                        Text(
                          chat.total == 1 ? '1 message' : '${chat.total} messages',
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(color: p.muted, fontSize: 12, height: 17 / 12),
                        ),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  _jumpButton('Top', 46, _jumpTop),
                  const SizedBox(width: 10),
                  _jumpButton('Latest', 58, _jumpLatest),
                ],
              ),
              Positioned(
                right: 58 + 10 + 46,
                top: 0,
                bottom: 0,
                width: 48,
                child: GestureDetector(
                  behavior: HitTestBehavior.opaque,
                  onTap: _jumpTop,
                  child: const SizedBox.expand(),
                ),
              ),
            ],
          ),
        ),
        Container(height: 1, color: p.line),
        Expanded(
          child: Container(
            color: p.bg,
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: ListView.builder(
              key: ValueKey('timeline-${chat.id}-${_atTop ? 'top' : 'bottom'}'),
              controller: _scroll,
              reverse: !_atTop,
              padding: EdgeInsets.zero,
              physics: const ClampingScrollPhysics(),
              itemCount: chat.total,
              itemBuilder: (context, index) {
                final i = _atTop ? index : chat.total - 1 - index;
                return _buildMessageRow(chat, i);
              },
            ),
          ),
        ),
        Container(height: 1, color: p.line),
        _buildComposer(chat),
      ],
    );
  }

  Widget _jumpButton(String label, double width, VoidCallback onTap) {
    return GestureDetector(
      behavior: HitTestBehavior.opaque,
      onTap: onTap,
      child: Container(
        width: width,
        height: 30,
        alignment: Alignment.center,
        decoration: BoxDecoration(color: p.surface, borderRadius: BorderRadius.circular(8)),
        child: Text(
          label,
          style: TextStyle(color: p.muted, fontSize: 12, fontWeight: FontWeight.w500, height: 1.0),
        ),
      ),
    );
  }

  Widget _buildMessageRow(Chat chat, int i) {
    final m = _messageAt(chat, i);
    final bubbleColor = m.fromMe ? p.outgoing : p.incoming;
    return Semantics(
      key: ValueKey('msg-${m.id}'),
      container: true,
      label: '${m.author}: ${m.body}',
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 4),
        child: Row(
          mainAxisAlignment: m.fromMe ? MainAxisAlignment.end : MainAxisAlignment.start,
          children: [
            Flexible(
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 480),
                child: Container(
                  padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 9),
                  decoration: BoxDecoration(
                    color: bubbleColor,
                    borderRadius: BorderRadius.circular(16),
                  ),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Row(
                        mainAxisSize: MainAxisSize.min,
                        crossAxisAlignment: CrossAxisAlignment.center,
                        children: [
                          if (!m.fromMe) ...[
                            Text(
                              m.author,
                              style: TextStyle(
                                color: p.accent,
                                fontSize: 11,
                                fontWeight: FontWeight.w600,
                                height: 14 / 11,
                              ),
                            ),
                            const SizedBox(width: 10),
                          ],
                          Text(
                            m.time,
                            style: TextStyle(
                              color: m.fromMe ? p.outgoingMeta.withValues(alpha: 0.85) : p.muted,
                              fontSize: 10,
                              height: 14 / 10,
                            ),
                          ),
                        ],
                      ),
                      const SizedBox(height: 3),
                      Text(
                        m.body,
                        style: TextStyle(
                          color: m.fromMe ? p.white : p.ink,
                          fontSize: 14,
                          height: 20 / 14,
                        ),
                      ),
                    ],
                  ),
                ),
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _buildComposer(Chat chat) {
    return Container(
      height: 60,
      color: p.rail,
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.center,
        children: [
          Expanded(
            child: Container(
              height: 40,
              alignment: Alignment.centerLeft,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              decoration: BoxDecoration(
                color: p.surface,
                borderRadius: BorderRadius.circular(20),
                border: Border.all(color: p.line, width: 1),
              ),
              child: SizedBox(
                width: double.infinity,
                child: TextField(
                  controller: _composer,
                  onSubmitted: (_) => _send(),
                  onEditingComplete: () {},
                  onTapOutside: (_) {},
                  textInputAction: TextInputAction.send,
                  style: TextStyle(color: p.ink, fontSize: 14),
                  cursorColor: p.accent,
                  cursorWidth: 1.5,
                  decoration: InputDecoration(
                    isCollapsed: true,
                    border: InputBorder.none,
                    hintText: 'Message ${chat.name}',
                    hintStyle: TextStyle(color: p.muted, fontSize: 14),
                    contentPadding: EdgeInsets.zero,
                  ),
                ),
              ),
            ),
          ),
          const SizedBox(width: 10),
          GestureDetector(
            behavior: HitTestBehavior.opaque,
            onTap: _send,
            child: Container(
              width: 72,
              height: 40,
              alignment: Alignment.center,
              decoration: BoxDecoration(color: p.accent, borderRadius: BorderRadius.circular(20)),
              child: Text(
                'Send',
                style: TextStyle(color: p.white, fontSize: 14, fontWeight: FontWeight.w600, height: 1.0),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
